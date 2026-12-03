from datetime import date, timedelta
from decimal import Decimal

from django.contrib.messages import get_messages
from django.test import TestCase
from django.urls import reverse

from core.forms import PaymentForm, QuickCollectForm
from core.models import Billing, Payment, UserProfile
from core.test_payment_service import BillingFixtureMixin


class FreeCollectionAndNoAdvanceDateTests(BillingFixtureMixin, TestCase):
    def setUp(self):
        super().setUp()
        UserProfile.objects.create(user=self.collector, role='collector')
        self.client.force_login(self.collector)

        # Month 1 (Jan 2026): overdue
        self.billing.due_date = date.today() - timedelta(days=40)
        self.billing.status = 'Overdue'
        self.billing.save()

        # Month 2 (Feb 2026): unpaid
        self.billing_feb = Billing.objects.create(
            tenant=self.tenant,
            stall=self.stall,
            contract=self.contract,
            billing_month=2,
            billing_year=2026,
            rental_amount=Decimal('100.00'),
            penalty_amount=Decimal('0.00'),
            total_due=Decimal('100.00'),
            amount_paid=Decimal('0.00'),
            balance=Decimal('100.00'),
            due_date=date.today() + timedelta(days=10),
            status='Unpaid',
        )
        self.workspace_url = reverse('billing_tenant_collect', args=[self.tenant.pk])

    def test_selected_mode_allows_collecting_newer_month_even_when_earlier_is_overdue(self):
        resp = self.client.post(self.workspace_url, {
            'collection_mode': 'selected',
            'billing_ids': [str(self.billing_feb.pk)],
            'payment_method': 'Cash',
            'payment_date': date.today().isoformat(),
        })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(Payment.objects.count(), 1)
        self.billing_feb.refresh_from_db()
        self.billing.refresh_from_db()
        self.assertEqual(self.billing_feb.status, 'Paid')
        self.assertEqual(self.billing_feb.balance, Decimal('0.00'))
        self.assertEqual(self.billing.status, 'Overdue')

    def test_quick_collect_allows_collecting_newer_month_even_when_earlier_is_overdue(self):
        url = reverse('billing_collect', args=[self.billing_feb.pk])

        # HTMX modal GET has no arrears-first block
        get_resp = self.client.get(url, headers={'hx-request': 'true'})
        self.assertEqual(get_resp.status_code, 200)
        self.assertNotContains(get_resp, 'Arrears-First Rule')

        # HTMX partial payment on Month 2 succeeds even while Month 1 is Overdue
        htmx_resp = self.client.post(
            url,
            {
                'amount_paid': '40.00',
                'payment_method': 'Cash',
                'payment_date': date.today().isoformat(),
                'remarks': 'Partial on Feb while Jan overdue',
            },
            headers={'hx-request': 'true'},
        )
        self.assertEqual(htmx_resp.status_code, 200)
        self.assertIn('location.href =', htmx_resp.content.decode())
        self.billing_feb.refresh_from_db()
        self.assertEqual(self.billing_feb.status, 'Partial')
        self.assertEqual(self.billing_feb.balance, Decimal('60.00'))
        self.assertEqual(Payment.objects.count(), 1)

    def test_payment_form_allows_newer_month_even_when_earlier_is_overdue(self):
        pform = PaymentForm(data={
            'tenant': self.tenant.pk,
            'stall': self.stall.pk,
            'billing': self.billing_feb.pk,
            'billing_month': 2,
            'billing_year': 2026,
            'rental_amount': '100.00',
            'penalty_amount': '0.00',
            'total_amount_due': '100.00',
            'amount_paid': '50.00',
            'payment_date': date.today().isoformat(),
            'payment_method': 'Cash',
            'official_receipt_no': '',
            'collected_by': self.collector.pk,
            'status': 'Partial',
            'remarks': '',
        })
        self.assertTrue(pform.is_valid(), pform.errors)

    def test_future_payment_date_rejected_in_workspace_selected_and_fifo(self):
        future_date = (date.today() + timedelta(days=5)).isoformat()

        for payload in (
            {
                'collection_mode': 'selected',
                'billing_ids': [str(self.billing.pk)],
                'payment_method': 'Cash',
                'payment_date': future_date,
            },
            {
                'collection_mode': 'fifo',
                'amount_tendered': '100.00',
                'payment_method': 'Cash',
                'payment_date': future_date,
            },
        ):
            resp = self.client.post(self.workspace_url, payload)
            self.assertEqual(resp.status_code, 302)
            msgs = [str(m) for m in get_messages(resp.wsgi_request)]
            self.assertTrue(any('future' in m.lower() for m in msgs), msgs)
            self.assertEqual(Payment.objects.count(), 0)

    def test_future_payment_date_rejected_in_quick_collect_and_payment_form(self):
        future_date = (date.today() + timedelta(days=5)).isoformat()

        qform = QuickCollectForm(
            data={
                'amount_paid': '100.00',
                'payment_method': 'Cash',
                'payment_date': future_date,
                'remarks': '',
            },
            billing=self.billing,
        )
        self.assertFalse(qform.is_valid())
        self.assertIn('payment_date', qform.errors)

        pform_future = PaymentForm(data={
            'tenant': self.tenant.pk,
            'stall': self.stall.pk,
            'billing': self.billing.pk,
            'billing_month': 1,
            'billing_year': 2026,
            'rental_amount': '100.00',
            'penalty_amount': '0.00',
            'total_amount_due': '100.00',
            'amount_paid': '100.00',
            'payment_date': future_date,
            'payment_method': 'Cash',
            'official_receipt_no': '',
            'collected_by': self.collector.pk,
            'status': 'Paid',
            'remarks': '',
        })
        self.assertFalse(pform_future.is_valid())
        self.assertIn('payment_date', pform_future.errors)

    def test_workspace_renders_max_date_without_arrears_forcing_script(self):
        resp = self.client.get(self.workspace_url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, f'max="{date.today().isoformat()}"')
        self.assertNotContains(resp, 'enforceArrearsOrder')
