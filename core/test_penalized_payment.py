from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.test import TestCase

from core.forms import PaymentForm, QuickCollectForm
from core.helpers import record_payment
from core.models import Payment
from core.test_payment_service import BillingFixtureMixin


class PenalizedPaymentTests(BillingFixtureMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.billing.penalty_amount = Decimal('30')
        self.billing.total_due = self.billing.balance = Decimal('130')
        self.billing.save()

    def pay(self, amount):
        with transaction.atomic():
            return record_payment(tenant=self.tenant, billing=self.billing,
                amount=Decimal(amount), payment_date=date(2026, 1, 10),
                collected_by=self.collector)

    def test_service_rejects_rent_only_or_partial_payment(self):
        for amount in ['40', '100', '129.99']:
            with self.assertRaisesMessage(ValidationError, 'Full payment'):
                self.pay(amount)
        self.assertFalse(Payment.objects.exists())
        self.billing.refresh_from_db()
        self.assertEqual(self.billing.balance, Decimal('130'))

    def test_full_rent_and_penalty_payment_settles(self):
        payment = self.pay('130')
        self.billing.refresh_from_db()
        self.assertEqual(payment.amount_paid, Decimal('130'))
        self.assertEqual(payment.penalty_amount, Decimal('30'))
        self.assertEqual(self.billing.balance, Decimal('0'))
        self.assertEqual(self.billing.status, 'Paid')

    def test_collect_form_requires_full_amount_and_is_readonly(self):
        form = QuickCollectForm({'amount_paid': '100', 'payment_date': '2026-01-10',
                                 'payment_method': 'Cash'}, billing=self.billing)
        self.assertFalse(form.is_valid())
        self.assertIn('Full payment', str(form.errors['amount_paid']))
        self.assertTrue(form.fields['amount_paid'].widget.attrs['readonly'])

    def test_payment_form_uses_real_bill_penalty_despite_tampered_fields(self):
        form = PaymentForm({
            'tenant': self.tenant.pk, 'stall': self.stall.pk, 'billing': self.billing.pk,
            'billing_month': 1, 'billing_year': 2026, 'rental_amount': '100',
            'penalty_amount': '0', 'total_amount_due': '100', 'amount_paid': '100',
            'payment_date': '2026-01-10', 'payment_method': 'Cash',
            'collected_by': self.collector.pk, 'status': 'Partial',
        })
        self.assertFalse(form.is_valid())
        self.assertIn('Full payment', str(form.errors['amount_paid']))
        self.assertFalse(Payment.objects.exists())
