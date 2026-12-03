from datetime import date, timedelta
from decimal import Decimal

from django.contrib.messages import get_messages
from django.test import TestCase
from django.urls import reverse

from core.forms import PaymentForm, QuickCollectForm
from core.models import Billing, Payment, UserProfile
from core.test_payment_service import BillingFixtureMixin


class ArrearsFirstAndNoAdvanceDateTests(BillingFixtureMixin, TestCase):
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

    def test_selected_mode_rejects_skipping_earlier_overdue_month(self):
        resp = self.client.post(self.workspace_url, {
            'collection_mode': 'selected',
            'billing_ids': [str(self.billing_feb.pk)],
            'payment_method': 'Cash',
            'payment_date': date.today().isoformat(),
        })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(Payment.objects.count(), 0)
        msgs = [str(m) for m in get_messages(resp.wsgi_request)]
        self.assertTrue(any('01/2026' in m and 'Arrears-first' in m for m in msgs), msgs)

    def test_selected_mode_allows_contiguous_oldest_first_selection(self):
        resp = self.client.post(self.workspace_url, {
            'collection_mode': 'selected',
            'billing_ids': [str(self.billing.pk), str(self.billing_feb.pk)],
            'payment_method': 'Cash',
            'payment_date': date.today().isoformat(),
        })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(Payment.objects.count(), 2)
        self.billing.refresh_from_db()
        self.billing_feb.refresh_from_db()
        self.assertEqual(self.billing.status, 'Paid')
        self.assertEqual(self.billing_feb.status, 'Paid')

    def test_quick_collect_blocks_newer_month_while_older_is_overdue(self):
        url = reverse('billing_collect', args=[self.billing_feb.pk])
        resp = self.client.post(url, {
            'amount_paid': '100.00',
            'payment_method': 'Cash',
            'payment_date': date.today().isoformat(),
            'remarks': '',
        })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp['Location'], self.workspace_url)
        self.assertEqual(Payment.objects.count(), 0)
        msgs = [str(m) for m in get_messages(resp.wsgi_request)]
        self.assertTrue(any('01/2026' in m for m in msgs), msgs)

        # HTMX request renders inline error without creating a payment
        htmx_resp = self.client.post(
            url,
            {
                'amount_paid': '100.00',
                'payment_method': 'Cash',
                'payment_date': date.today().isoformat(),
                'remarks': '',
            },
            headers={'hx-request': 'true'},
        )
        self.assertEqual(htmx_resp.status_code, 200)
        self.assertContains(htmx_resp, 'Arrears-first rule')
        self.assertEqual(Payment.objects.count(), 0)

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

        # QuickCollectForm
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

        # PaymentForm (also tests arrears-first on newer month)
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

        pform_skip = PaymentForm(data={
            'tenant': self.tenant.pk,
            'stall': self.stall.pk,
            'billing': self.billing_feb.pk,
            'billing_month': 2,
            'billing_year': 2026,
            'rental_amount': '100.00',
            'penalty_amount': '0.00',
            'total_amount_due': '100.00',
            'amount_paid': '100.00',
            'payment_date': date.today().isoformat(),
            'payment_method': 'Cash',
            'official_receipt_no': '',
            'collected_by': self.collector.pk,
            'status': 'Paid',
            'remarks': '',
        })
        self.assertFalse(pform_skip.is_valid())
        self.assertIn('billing', pform_skip.errors)

    def test_workspace_renders_max_date_pay_first_and_arrears_script(self):
        resp = self.client.get(self.workspace_url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, f'max="{date.today().isoformat()}"')
        self.assertContains(resp, 'Pay First')
        self.assertContains(resp, 'enforceArrearsOrder')
