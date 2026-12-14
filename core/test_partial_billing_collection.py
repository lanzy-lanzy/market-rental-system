from datetime import date, timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from core.helpers import evaluate_contract_expirations
from core.models import Billing, Payment, UserProfile
from core.test_payment_service import BillingFixtureMixin


class PartialBillingAndCollectionTests(BillingFixtureMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.collector.is_superuser = True
        self.collector.save()
        UserProfile.objects.create(user=self.collector, role='admin')
        self.client.force_login(self.collector)

    def test_partial_billing_generation_with_custom_amount(self):
        resp = self.client.post(reverse('billing_generate'), {
            'tenant': self.tenant.pk,
            'contract': self.contract.pk,
            'billing_month': 2,
            'billing_year': 2026,
            'custom_amount': '65.50',
        })
        self.assertEqual(resp.status_code, 302)
        feb_bill = Billing.objects.get(tenant=self.tenant, billing_month=2, billing_year=2026)
        self.assertEqual(feb_bill.rental_amount, Decimal('65.50'))
        self.assertEqual(feb_bill.total_due, Decimal('65.50'))
        self.assertEqual(feb_bill.balance, Decimal('65.50'))
        self.assertEqual(feb_bill.status, 'Unpaid')

    def test_multiple_partial_collections_against_single_invoice_and_billing_view(self):
        # Use a current/future due date so no overdue penalty blocks partial payments
        self.billing.due_date = date.today() + timedelta(days=15)
        self.billing.penalty_amount = Decimal('0.00')
        self.billing.total_due = Decimal('100.00')
        self.billing.balance = Decimal('100.00')
        self.billing.status = 'Unpaid'
        self.billing.save()

        collect_url = reverse('billing_collect', args=[self.billing.pk])
        today_str = date.today().isoformat()

        # Partial payment 1: 30.00
        resp1 = self.client.post(collect_url, {
            'amount_paid': '30.00',
            'payment_method': 'Cash',
            'payment_date': today_str,
            'remarks': 'First installment',
        })
        self.assertEqual(resp1.status_code, 302)
        self.billing.refresh_from_db()
        self.assertEqual(self.billing.amount_paid, Decimal('30.00'))
        self.assertEqual(self.billing.balance, Decimal('70.00'))
        self.assertEqual(self.billing.status, 'Partial')

        # Partial payment 2: 25.00
        resp2 = self.client.post(collect_url, {
            'amount_paid': '25.00',
            'payment_method': 'GCash',
            'payment_date': today_str,
            'remarks': 'Second installment',
        })
        self.assertEqual(resp2.status_code, 302)
        self.billing.refresh_from_db()
        self.assertEqual(self.billing.amount_paid, Decimal('55.00'))
        self.assertEqual(self.billing.balance, Decimal('45.00'))
        self.assertEqual(self.billing.status, 'Partial')

        # Inspect billing_view: must display all 5 required fields, Partially Paid badge,
        # Record Partial Payment button, and both partial transactions
        view_resp = self.client.get(reverse('billing_view', args=[self.billing.pk]))
        self.assertEqual(view_resp.status_code, 200)
        self.assertContains(view_resp, 'Total Billing Amount')
        self.assertContains(view_resp, 'Amount Collected')
        self.assertContains(view_resp, 'Remaining Balance')
        self.assertContains(view_resp, 'Due Date')
        self.assertContains(view_resp, 'Payment Status')
        self.assertContains(view_resp, 'Partially Paid')
        self.assertContains(view_resp, 'Record Partial Payment')
        self.assertContains(view_resp, 'Collection Transactions History')
        self.assertContains(view_resp, 'First installment')
        self.assertContains(view_resp, 'Second installment')

        # Final partial payment 3: 45.00 settles the invoice
        resp3 = self.client.post(collect_url, {
            'amount_paid': '45.00',
            'payment_method': 'Cash',
            'payment_date': today_str,
            'remarks': 'Final installment',
        })
        self.assertEqual(resp3.status_code, 302)
        self.billing.refresh_from_db()
        self.assertEqual(self.billing.amount_paid, Decimal('100.00'))
        self.assertEqual(self.billing.balance, Decimal('0.00'))
        self.assertEqual(self.billing.status, 'Paid')
        self.assertEqual(Payment.objects.filter(billing=self.billing).count(), 3)

    def test_settling_final_overdue_payment_transitions_pending_settlement_to_for_renewal(self):
        # Expire the contract with an unpaid billing -> Pending Settlement + Overdue
        self.contract.start_date = date.today() - timedelta(days=365)
        self.contract.end_date = date.today() - timedelta(days=1)
        self.contract.status = 'Active'
        self.contract.save()

        self.billing.due_date = date.today() - timedelta(days=10)
        self.billing.penalty_amount = Decimal('0.00')
        self.billing.total_due = Decimal('100.00')
        self.billing.balance = Decimal('100.00')
        self.billing.status = 'Unpaid'
        self.billing.save()

        evaluate_contract_expirations(contract=self.contract)
        self.contract.refresh_from_db()
        self.billing.refresh_from_db()
        self.assertEqual(self.contract.status, 'Pending Settlement')
        self.assertEqual(self.billing.status, 'Overdue')

        # Settle in full via billing_collect -> contract automatically transitions to For Renewal
        resp = self.client.post(reverse('billing_collect', args=[self.billing.pk]), {
            'amount_paid': str(self.billing.balance),
            'payment_method': 'Cash',
            'payment_date': date.today().isoformat(),
            'remarks': 'Full overdue settlement',
        })
        self.assertEqual(resp.status_code, 302)
        self.billing.refresh_from_db()
        self.contract.refresh_from_db()
        self.assertEqual(self.billing.status, 'Paid')
        self.assertEqual(self.billing.balance, Decimal('0.00'))
        self.assertEqual(self.contract.status, 'For Renewal')

    def test_htmx_collect_modal_accepts_multiple_partials_even_with_penalty(self):
        # Penalized overdue bill (100 rent + 20 penalty = 120 due) must still allow partial payments in modal
        self.billing.due_date = date.today() - timedelta(days=20)
        self.billing.penalty_amount = Decimal('20.00')
        self.billing.total_due = Decimal('120.00')
        self.billing.balance = Decimal('120.00')
        self.billing.status = 'Overdue'
        self.billing.save()

        modal_url = reverse('billing_collect', args=[self.billing.pk])
        today_str = date.today().isoformat()

        # GET modal: amount_paid must be editable (not readonly)
        get_resp = self.client.get(modal_url, headers={'hx-request': 'true'})
        self.assertEqual(get_resp.status_code, 200)
        self.assertNotContains(get_resp, 'readonly')
        self.assertNotContains(get_resp, 'Partial payment is not accepted')

        # HTMX POST partial #1: 40.00 -> Partial (balance 80.00)
        post1 = self.client.post(modal_url, {
            'amount_paid': '40.00',
            'payment_method': 'Cash',
            'payment_date': today_str,
            'remarks': 'Modal partial 1',
        }, headers={'hx-request': 'true'})
        self.assertEqual(post1.status_code, 200)
        self.assertIn('location.href =', post1.content.decode())
        self.billing.refresh_from_db()
        self.assertEqual(self.billing.status, 'Partial')
        self.assertEqual(self.billing.amount_paid, Decimal('40.00'))
        self.assertEqual(self.billing.balance, Decimal('80.00'))

        # HTMX POST partial #2: 30.00 -> still Partial (balance 50.00)
        post2 = self.client.post(modal_url, {
            'amount_paid': '30.00',
            'payment_method': 'GCash',
            'payment_date': today_str,
            'remarks': 'Modal partial 2',
        }, headers={'hx-request': 'true'})
        self.assertEqual(post2.status_code, 200)
        self.assertIn('location.href =', post2.content.decode())
        self.billing.refresh_from_db()
        self.assertEqual(self.billing.status, 'Partial')
        self.assertEqual(self.billing.amount_paid, Decimal('70.00'))
        self.assertEqual(self.billing.balance, Decimal('50.00'))

        # HTMX POST final partial #3: 50.00 -> Paid (balance 0.00)
        post3 = self.client.post(modal_url, {
            'amount_paid': '50.00',
            'payment_method': 'Cash',
            'payment_date': today_str,
            'remarks': 'Modal final settlement',
        }, headers={'hx-request': 'true'})
        self.assertEqual(post3.status_code, 200)
        self.assertIn('location.href =', post3.content.decode())
        self.billing.refresh_from_db()
        self.assertEqual(self.billing.status, 'Paid')
        self.assertEqual(self.billing.balance, Decimal('0.00'))
        self.assertEqual(Payment.objects.filter(billing=self.billing).count(), 3)

    def test_htmx_payment_add_modal_accepts_multiple_partials_even_with_penalty(self):
        self.billing.due_date = date.today() - timedelta(days=20)
        self.billing.penalty_amount = Decimal('20.00')
        self.billing.total_due = Decimal('120.00')
        self.billing.balance = Decimal('120.00')
        self.billing.status = 'Overdue'
        self.billing.save()

        modal_url = reverse('payment_add_modal')
        today_str = date.today().isoformat()

        get_resp = self.client.get(modal_url, headers={'hx-request': 'true'})
        self.assertEqual(get_resp.status_code, 200)
        self.assertNotContains(get_resp, 'Partial payment is not accepted')

        def post_partial(amount, remark):
            return self.client.post(modal_url, {
                'tenant': self.tenant.pk,
                'stall': self.stall.pk,
                'billing': self.billing.pk,
                'billing_month': self.billing.billing_month,
                'billing_year': self.billing.billing_year,
                'rental_amount': '100.00',
                'penalty_amount': '20.00',
                'total_amount_due': '120.00',
                'amount_paid': amount,
                'payment_date': today_str,
                'payment_method': 'Cash',
                'official_receipt_no': '',
                'collected_by': self.collector.pk,
                'status': 'Partial',
                'remarks': remark,
            }, headers={'hx-request': 'true'})

        r1 = post_partial('50.00', 'Pay modal 1')
        self.assertEqual(r1.status_code, 200)
        self.assertIn('location.href =', r1.content.decode())
        self.billing.refresh_from_db()
        self.assertEqual(self.billing.status, 'Partial')
        self.assertEqual(self.billing.balance, Decimal('70.00'))

        r2 = post_partial('30.00', 'Pay modal 2')
        self.assertEqual(r2.status_code, 200)
        self.assertIn('location.href =', r2.content.decode())
        self.billing.refresh_from_db()
        self.assertEqual(self.billing.status, 'Partial')
        self.assertEqual(self.billing.balance, Decimal('40.00'))

        r3 = post_partial('40.00', 'Pay modal final')
        self.assertEqual(r3.status_code, 200)
        self.assertIn('location.href =', r3.content.decode())
        self.billing.refresh_from_db()
        self.assertEqual(self.billing.status, 'Paid')
        self.assertEqual(self.billing.balance, Decimal('0.00'))
        self.assertEqual(Payment.objects.filter(billing=self.billing).count(), 3)

    def test_partial_label_shown_in_amount_collected_for_partially_paid_overdue_bill(self):
        self.billing.due_date = date.today() - timedelta(days=20)
        self.billing.penalty_amount = Decimal('20.00')
        self.billing.total_due = Decimal('120.00')
        self.billing.balance = Decimal('120.00')
        self.billing.status = 'Overdue'
        self.billing.save()

        post_resp = self.client.post(reverse('billing_collect', args=[self.billing.pk]), {
            'amount_paid': '50.00',
            'payment_method': 'Cash',
            'payment_date': date.today().isoformat(),
            'remarks': 'Partial on overdue bill',
        })
        self.assertEqual(post_resp.status_code, 302)

        for url in (
            reverse('billing_list'),
            reverse('billing_tenant_collect', args=[self.tenant.pk]),
            reverse('billing_view', args=[self.billing.pk]),
        ):
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200)
            self.assertContains(resp, '>Partial</span>')
