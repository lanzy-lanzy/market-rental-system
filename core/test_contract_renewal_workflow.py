from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import transaction
from django.test import TestCase
from django.urls import reverse

from core.forms import BulkAssignStallsForm, RentalContractForm
from core.helpers import evaluate_contract_expirations, record_payment
from core.models import (
    AuditLog, Billing, MarketSection, RentalContract, Stall,
    SystemSetting, Tenant, UserProfile,
)


class ContractRenewalWorkflowTests(TestCase):
    """End-to-end tests for 1-year max validity, expiration rules, settlement
    gating, automatic Pending Settlement -> For Renewal promotion, and renewal."""

    @classmethod
    def setUpTestData(cls):
        SystemSetting.objects.get_or_create(
            municipality_name='Municipality of Dumingag',
            market_name='Dumingag Public Market',
            office_name='Market Administration Office',
            receipt_prefix='DMPM-',
        )
        cls.section, _ = MarketSection.objects.get_or_create(name='Dry Goods Section')
        cls.stall_unpaid = Stall.objects.create(
            stall_number='RN-01', section=cls.section, monthly_rate=Decimal('1500.00'), status='Occupied'
        )
        cls.stall_clean = Stall.objects.create(
            stall_number='RN-02', section=cls.section, monthly_rate=Decimal('1800.00'), status='Occupied'
        )
        cls.stall_vacant = Stall.objects.create(
            stall_number='RN-03', section=cls.section, monthly_rate=Decimal('1200.00'), status='Vacant'
        )
        cls.tenant = Tenant.objects.create(
            tenant_id='TEN-801',
            first_name='Elena',
            last_name='Ramos',
            full_name='Elena Ramos',
            address='Poblacion, Dumingag',
            contact_number='09170000801',
            status='Active',
        )

    def setUp(self):
        self.admin = User.objects.create_user(
            username='renew_admin', password='Admin!Pass123', is_staff=True, is_superuser=True
        )
        UserProfile.objects.create(user=self.admin, role='admin')
        self.client.force_login(self.admin)

    def test_one_year_default_and_exceeding_one_year_rejected_on_model_and_forms(self):
        start = date(2026, 5, 1)
        too_long = RentalContract(
            tenant=self.tenant,
            stall=self.stall_vacant,
            start_date=start,
            end_date=date(2027, 5, 2),
            monthly_rent=Decimal('1200.00'),
            due_day=5,
            status='Active',
        )
        with self.assertRaises(ValidationError) as ctx:
            too_long.clean()
        self.assertIn('end_date', ctx.exception.message_dict)

        form = RentalContractForm(data={
            'tenant': self.tenant.pk,
            'stalls': [str(self.stall_vacant.pk)],
            'start_date': '2026-05-01',
            'end_date': '2028-05-01',
            'due_day': 5,
            'security_deposit': '0',
            'status': 'Active',
            'remarks': '',
        })
        self.assertFalse(form.is_valid())
        self.assertIn('end_date', form.errors)

        bulk = BulkAssignStallsForm(data={
            'tenant': self.tenant.pk,
            'stalls': [str(self.stall_vacant.pk)],
            'start_date': '2026-05-01',
            'end_date': '2027-05-02',
            'due_day': 5,
            'security_deposit': '0',
            'remarks': '',
        })
        self.assertFalse(bulk.is_valid())
        self.assertIn('end_date', bulk.errors)

    def test_expiration_with_unpaid_or_partial_bills_marks_overdue_and_pending_settlement(self):
        today = date.today()
        expired_contract = RentalContract.objects.create(
            tenant=self.tenant,
            stall=self.stall_unpaid,
            start_date=today - timedelta(days=370),
            end_date=today - timedelta(days=5),
            monthly_rent=Decimal('1500.00'),
            due_day=5,
            status='Active',
        )
        unpaid_bill = Billing.objects.create(
            tenant=self.tenant,
            stall=self.stall_unpaid,
            contract=expired_contract,
            billing_month=1,
            billing_year=today.year,
            rental_amount=Decimal('1500.00'),
            total_due=Decimal('1500.00'),
            amount_paid=Decimal('0.00'),
            balance=Decimal('1500.00'),
            due_date=today - timedelta(days=30),
            status='Unpaid',
        )
        partial_bill = Billing.objects.create(
            tenant=self.tenant,
            stall=self.stall_unpaid,
            contract=expired_contract,
            billing_month=2,
            billing_year=today.year,
            rental_amount=Decimal('1500.00'),
            total_due=Decimal('1500.00'),
            amount_paid=Decimal('500.00'),
            balance=Decimal('1000.00'),
            due_date=today - timedelta(days=10),
            status='Partial',
        )

        evaluate_contract_expirations(as_of=today, contract=expired_contract)

        expired_contract.refresh_from_db()
        unpaid_bill.refresh_from_db()
        partial_bill.refresh_from_db()

        self.assertEqual(unpaid_bill.status, 'Overdue')
        self.assertEqual(partial_bill.status, 'Overdue')
        self.assertEqual(expired_contract.status, 'Pending Settlement')
        self.assertFalse(expired_contract.is_eligible_for_renewal())
        self.assertEqual(expired_contract.outstanding_balance, Decimal('2500.00'))

        # Renewal POST must be blocked with the exact required message
        resp = self.client.post(reverse('contract_renew', args=[expired_contract.pk]))
        self.assertEqual(resp.status_code, 400)
        self.assertContains(resp, RentalContract.RENEWAL_BLOCKED_MESSAGE, status_code=400)
        self.assertEqual(
            RentalContract.objects.filter(stall=self.stall_unpaid, status='Active').count(), 0
        )

    def test_settling_overdue_balance_promotes_pending_settlement_to_for_renewal(self):
        today = date.today()
        contract = RentalContract.objects.create(
            tenant=self.tenant,
            stall=self.stall_unpaid,
            start_date=today - timedelta(days=366),
            end_date=today - timedelta(days=1),
            monthly_rent=Decimal('1500.00'),
            due_day=5,
            status='Active',
        )
        bill = Billing.objects.create(
            tenant=self.tenant,
            stall=self.stall_unpaid,
            contract=contract,
            billing_month=today.month,
            billing_year=today.year,
            rental_amount=Decimal('1500.00'),
            total_due=Decimal('1500.00'),
            amount_paid=Decimal('0.00'),
            balance=Decimal('1500.00'),
            due_date=today - timedelta(days=2),
            status='Unpaid',
        )

        evaluate_contract_expirations(as_of=today, contract=contract)
        contract.refresh_from_db()
        self.assertEqual(contract.status, 'Pending Settlement')

        # Settle the overdue billing via record_payment -> auto-promotes to For Renewal
        with transaction.atomic():
            record_payment(
                tenant=self.tenant,
                billing=bill,
                amount=Decimal('1500.00'),
                payment_date=today,
                payment_method='Cash',
                collected_by=self.admin,
            )

        contract.refresh_from_db()
        self.assertEqual(contract.status, 'For Renewal')
        self.assertTrue(contract.is_eligible_for_renewal())
        self.assertEqual(contract.outstanding_balance, Decimal('0.00'))

    def test_expiration_with_zero_balance_transitions_to_for_renewal_and_approves_new_one_year_contract(self):
        today = date.today()
        old_contract = RentalContract.objects.create(
            tenant=self.tenant,
            stall=self.stall_clean,
            start_date=today - timedelta(days=366),
            end_date=today - timedelta(days=1),
            monthly_rent=Decimal('1800.00'),
            due_day=5,
            security_deposit=Decimal('3600.00'),
            status='Active',
        )
        Billing.objects.create(
            tenant=self.tenant,
            stall=self.stall_clean,
            contract=old_contract,
            billing_month=today.month,
            billing_year=today.year,
            rental_amount=Decimal('1800.00'),
            total_due=Decimal('1800.00'),
            amount_paid=Decimal('1800.00'),
            balance=Decimal('0.00'),
            due_date=today - timedelta(days=10),
            status='Paid',
        )

        evaluate_contract_expirations(as_of=today, contract=old_contract)
        old_contract.refresh_from_db()
        self.assertEqual(old_contract.status, 'For Renewal')
        self.assertTrue(old_contract.is_eligible_for_renewal())

        # Approve renewal via POST -> marks old Expired and creates new 1-year Active contract
        resp = self.client.post(reverse('contract_renew', args=[old_contract.pk]))
        self.assertEqual(resp.status_code, 302)

        old_contract.refresh_from_db()
        self.assertEqual(old_contract.status, 'Expired')

        new_contract = RentalContract.objects.filter(
            tenant=self.tenant, stall=self.stall_clean, status='Active'
        ).exclude(pk=old_contract.pk).first()
        self.assertIsNotNone(new_contract)
        self.assertEqual(new_contract.start_date, today)
        self.assertEqual(new_contract.end_date, RentalContract.compute_end_date(today, years=1))
        self.assertEqual(new_contract.monthly_rent, Decimal('1800.00'))
        self.assertEqual(AuditLog.objects.filter(action='RENEW', module='RentalContract').count(), 1)
