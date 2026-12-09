from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.db import transaction
from django.test import TestCase
from django.urls import reverse

from core.helpers import record_payment
from core.ledger_statement import tenant_statement
from core.models import TenantLedger
from core.test_payment_service import BillingFixtureMixin


class LedgerStatementTests(BillingFixtureMixin, TestCase):
    def pay(self, amount):
        with transaction.atomic():
            return record_payment(
                tenant=self.tenant, billing=self.billing, amount=Decimal(amount),
                payment_date=self.billing.due_date, collected_by=self.collector,
            )

    def test_fully_paid_ignores_stale_ledger_and_cached_bill_values(self):
        self.pay('100')
        TenantLedger.objects.filter(tenant=self.tenant).update(balance=999, debit=300)
        self.billing.__class__.objects.filter(pk=self.billing.pk).update(amount_paid=0, balance=100)
        statement = tenant_statement(self.tenant)
        self.assertEqual(statement['running_balance'], Decimal('0'))
        self.assertEqual(statement['total_debits'], Decimal('100'))
        self.assertEqual(statement['paid_bills'], 1)
        self.assertTrue(all(e.billing.balance == 0 for e in statement['entries']))
        self.assertEqual(statement['entries'][0].balance, 0)

    def test_partial_and_void_receipts(self):
        self.pay('40')
        void = self.pay('60')
        void.status = 'Void'
        void.save()
        statement = tenant_statement(self.tenant)
        self.assertEqual(statement['total_credits'], Decimal('40'))
        self.assertEqual(statement['running_balance'], Decimal('60'))
        self.assertEqual(statement['unpaid_bills'], 1)
        self.assertEqual(len(statement['entries']), 1)
        self.assertEqual(len(statement['entries'][0].payments), 1)
        self.assertEqual(statement['entries'][0].billing.status, 'Partial')

    def test_excess_is_separate_and_never_negative_due(self):
        self.pay('150')
        statement = tenant_statement(self.tenant)
        self.assertEqual(statement['running_balance'], 0)
        self.assertEqual(statement['total_credits'], 100)
        self.assertEqual(statement['unapplied_amount'], 50)

    @patch('core.ledger_statement.timezone.localdate', return_value=date(2026, 1, 20))
    def test_screen_print_and_pdf_share_totals_and_bill_balances(self, mock_today):
        self.pay('100')
        self.collector.is_superuser = True
        self.collector.save()
        self.client.force_login(self.collector)
        for route in ['ledger_view', 'ledger_print']:
            response = self.client.get(reverse(route, args=[self.tenant.pk]))
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.context['running_balance'], 0)
            self.assertContains(response, 'Remaining')
            self.assertNotContains(response, 'Account Balance After Entry')
            self.assertEqual(len(response.context['entries']), 1)
            self.assertContains(response, '&#8369;0.00')
        with patch('core.views.ledger.render_to_pdf_response') as render:
            from django.http import HttpResponse
            render.return_value = HttpResponse('pdf')
            self.client.get(reverse('ledger_view_export_pdf', args=[self.tenant.pk]))
            self.assertEqual(render.call_args.args[2]['running_balance'], 0)

    def test_excess_on_one_bill_does_not_hide_another_unpaid_bill(self):
        self.pay('150')
        self.billing.pk = None
        self.billing.billing_month = 2
        self.billing.save()
        statement = tenant_statement(self.tenant)
        self.assertEqual(statement['running_balance'], Decimal('100'))
        self.assertEqual(statement['paid_bills'], 1)
        self.assertEqual(statement['unpaid_bills'], 1)
        self.assertEqual(statement['unapplied_amount'], Decimal('50'))

    def test_empty_account_has_zero_totals(self):
        self.billing.delete()
        statement = tenant_statement(self.tenant)
        self.assertEqual(statement['entries'], [])
        self.assertEqual(statement['running_balance'], Decimal('0'))
        self.assertEqual(statement['paid_bills'], 0)

    def test_arrears_summary_includes_prior_balance_once(self):
        from core.ledger_statement import billing_arrears_summary
        from core.models import Billing
        self.pay('40')
        current = Billing.objects.create(
            tenant=self.tenant, stall=self.stall, contract=self.contract,
            billing_month=2, billing_year=2026, rental_amount=100,
            penalty_amount=0, total_due=100, amount_paid=0, balance=100,
            due_date=self.billing.due_date, status='Unpaid',
        )
        summary = billing_arrears_summary(current)
        self.assertEqual(summary['arrears_balance'], Decimal('60'))
        self.assertEqual(summary['current_month_balance'], Decimal('100'))
        self.assertEqual(summary['combined_balance'], Decimal('160'))
        self.assertEqual(len(summary['arrears_entries']), 1)
        current.refresh_from_db()
        self.assertEqual(current.total_due, Decimal('100'))
        self.pay('60')
        self.assertEqual(billing_arrears_summary(current)['combined_balance'], Decimal('100'))

    @patch('core.ledger_statement.timezone.localdate', return_value=date(2026, 2, 5))
    def test_current_month_is_created_and_arrears_carried_once(self, mock_today):
        from core.ledger_statement import ensure_ledger_current_month
        self.pay('40')
        ensure_ledger_current_month(self.tenant)
        ensure_ledger_current_month(self.tenant)
        statement = tenant_statement(self.tenant)
        self.assertEqual(len(statement['entries']), 2)
        self.assertEqual(statement['current_month_label'], 'February 2026')
        self.assertEqual(statement['current_month_balance'], Decimal('100'))
        self.assertEqual(statement['carried_balance'], Decimal('60'))
        self.assertEqual(statement['payable_balance'], Decimal('160'))
        self.assertEqual(statement['running_balance'], Decimal('160'))
        self.pay('60')
        statement = tenant_statement(self.tenant)
        self.assertEqual(statement['carried_balance'], Decimal('0'))
        self.assertEqual(statement['payable_balance'], Decimal('100'))

    def test_unpaid_not_yet_due_month_is_hidden_in_ledger_until_due_or_paid(self):
        from core.ledger_statement import ensure_ledger_current_month
        from core.models import Billing
        self.pay('100')  # January 2026 paid
        # On Feb 1 (before Feb 5 due date), unpaid February bill should not appear in ledger
        with patch('core.ledger_statement.timezone.localdate', return_value=date(2026, 2, 1)):
            ensure_ledger_current_month(self.tenant)
            statement = tenant_statement(self.tenant)
            self.assertEqual(len(statement['entries']), 1)
            self.assertEqual(statement['entries'][0].billing.billing_month, 1)
            self.assertEqual(statement['running_balance'], Decimal('0'))
            self.assertEqual(statement['unpaid_bills'], 0)
            self.assertEqual(statement['account_status'], 'Paid')

            # Once paid (even partially) before due date, it should appear in ledger
            feb_bill = Billing.objects.get(tenant=self.tenant, billing_month=2, billing_year=2026)
            with transaction.atomic():
                record_payment(
                    tenant=self.tenant, billing=feb_bill, amount=Decimal('50'),
                    payment_date=date(2026, 2, 1), collected_by=self.collector,
                )
            statement = tenant_statement(self.tenant)
            self.assertEqual(len(statement['entries']), 2)
            self.assertEqual(statement['running_balance'], Decimal('50'))

        # An unpaid March bill (due Mar 5) is hidden on Mar 4, shown on Mar 5
        Billing.objects.create(
            tenant=self.tenant, stall=self.stall, contract=self.contract,
            billing_month=3, billing_year=2026, rental_amount=Decimal('100'),
            penalty_amount=Decimal('0'), total_due=Decimal('100'),
            amount_paid=Decimal('0'), balance=Decimal('100'),
            due_date=date(2026, 3, 5), status='Unpaid',
        )
        with patch('core.ledger_statement.timezone.localdate', return_value=date(2026, 3, 4)):
            statement = tenant_statement(self.tenant)
            self.assertEqual([e.billing.billing_month for e in statement['entries']], [2, 1])
        with patch('core.ledger_statement.timezone.localdate', return_value=date(2026, 3, 5)):
            statement = tenant_statement(self.tenant)
            self.assertEqual([e.billing.billing_month for e in statement['entries']], [3, 2, 1])

    def test_stored_billing_and_ledger_sync_after_payment_edit_and_void(self):
        from core.helpers import sync_tenant_billing_ledger
        payment = self.pay('40')
        payment.amount_paid = Decimal('75')
        payment.save()
        TenantLedger.objects.filter(payment=payment).update(credit=999)
        sync_tenant_billing_ledger(self.tenant)
        self.billing.refresh_from_db()
        self.assertEqual(self.billing.amount_paid, Decimal('75'))
        self.assertEqual(self.billing.balance, Decimal('25'))
        self.assertEqual(TenantLedger.objects.get(payment=payment).credit, Decimal('75'))
        payment.status = 'Void'
        payment.save()
        sync_tenant_billing_ledger(self.tenant)
        self.billing.refresh_from_db()
        self.assertEqual(self.billing.amount_paid, Decimal('0'))
        self.assertEqual(self.billing.balance, Decimal('100'))
        self.assertEqual(TenantLedger.objects.get(payment=payment).credit, Decimal('0'))

    def test_sync_preserves_penalty_postings_without_double_billing(self):
        from core.helpers import sync_tenant_billing_ledger
        from django.db.models import Sum
        self.billing.penalty_amount = Decimal('60')
        self.billing.total_due = Decimal('160')
        self.billing.save()
        TenantLedger.objects.create(tenant=self.tenant, billing=self.billing,
            transaction_date=self.billing.due_date, description='Penalty',
            debit=30, credit=0, balance=0)
        for _ in range(2):
            sync_tenant_billing_ledger(self.tenant)
        self.assertEqual(self.billing.ledger_entries.aggregate(t=Sum('debit'))['t'], Decimal('160'))
        self.billing.refresh_from_db()
        statement = tenant_statement(self.tenant)
        self.assertEqual(statement['running_balance'], self.billing.balance)
        self.assertEqual(statement['entries'][0].status, self.billing.status)
