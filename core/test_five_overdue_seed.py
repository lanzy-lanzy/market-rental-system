from datetime import date
from decimal import Decimal
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase

from core.helpers import ensure_initial_billing
from core.models import Tenant


class FiveOverdueSeedTests(TestCase):
    def test_five_overdue_months_plus_current_bill_and_no_hidden_backfill(self):
        class DemoDate(date):
            @classmethod
            def today(cls):
                return cls(2026, 12, 1)
        with patch('core.management.commands.seed_data.date', DemoDate):
            call_command('seed_data', five_overdue=True, stdout=StringIO())
        tenant = Tenant.objects.get(tenant_id='TEN-004')
        bills = list(tenant.billings.order_by('billing_year', 'billing_month'))
        self.assertEqual(len(bills), 6)
        self.assertEqual([b.billing_month for b in bills], [7, 8, 9, 10, 11, 12])
        self.assertEqual([b.penalty_amount for b in bills], [Decimal(v) for v in ['120', '96', '72', '48', '24', '0']])
        self.assertEqual(sum(b.status == 'Overdue' for b in bills), 5)
        self.assertFalse(tenant.payments.exists())
        self.assertEqual(sum(b.balance for b in bills), Decimal('7560'))
        ensure_initial_billing(tenant.contracts.get(status='Active'))
        self.assertEqual(tenant.billings.count(), 6)
