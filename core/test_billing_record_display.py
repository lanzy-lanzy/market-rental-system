from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse

from core.helpers import describe_billing_penalty
from core.models import SystemSetting, UserProfile
from core.test_payment_service import BillingFixtureMixin


class BillingRecordDisplayTests(BillingFixtureMixin, TestCase):
    def test_records_show_newest_period_first_across_years(self):
        UserProfile.objects.create(user=self.collector, role='collector')
        self.client.force_login(self.collector)
        original_id = self.billing.pk
        for year, month in [(2025, 12), (2026, 2)]:
            self.billing.pk = None
            self.billing.billing_year = year
            self.billing.billing_month = month
            self.billing.due_date = date(year, month, 5)
            self.billing.save()
        with patch('core.views.billing.ensure_current_month_billings'), patch('core.views.billing.maybe_apply_overdue_penalties'), patch('core.views.billing.refresh_tenant_accounts'):
            response = self.client.get(reverse('billing_list'))
        self.assertEqual(response.status_code, 200)
        rows = response.context['page_obj'][0]['billings']
        self.assertEqual([(b.billing_year, b.billing_month) for b in rows], [(2026, 2), (2026, 1), (2025, 12)])
        self.assertContains(response, 'February 2026')
        self.assertContains(response, 'newest billing month first')

    def test_penalty_breakdown_explains_posted_charges_without_adding_more(self):
        settings = SystemSetting.objects.first()
        settings.penalty_type = 'percentage'
        settings.penalty_value = Decimal('2')
        self.billing.penalty_amount = Decimal('4')
        details = describe_billing_penalty(self.billing, settings=settings)
        self.assertEqual(details['monthly_amount'], Decimal('2'))
        self.assertEqual(details['charges'], 2)
        self.assertEqual(details['rate'], '2%')
        self.assertEqual(self.billing.penalty_amount, Decimal('4'))
