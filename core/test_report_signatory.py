"""Regression tests ensuring all print & PDF reports include the signatory 'Noted by: Mae B. Colita'."""

from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.template.loader import render_to_string
from django.test import TestCase
from django.urls import reverse

from core.models import (
    Billing, MarketSection, Notice, Payment, RentalContract, Stall,
    StallType, SystemSetting, Tenant, UserProfile,
)


class ReportSignatoryTests(TestCase):
    def setUp(self):
        self.settings_obj = SystemSetting.objects.create(
            municipality_name='Dumingag',
            market_name='Dumingag Public Market',
            office_name='Office of the Market Administrator',
            receipt_prefix='DMPM',
            default_due_day=5,
        )
        self.admin = User.objects.create_user(
            username='sigadmin', password='Password!123',
            first_name='Admin', last_name='User',
        )
        UserProfile.objects.create(user=self.admin, role='admin')
        self.client.force_login(self.admin)

        self.section = MarketSection.objects.create(name='Dry Goods')
        self.stall_type = StallType.objects.create(name='Regular')
        self.tenant = Tenant.objects.create(
            tenant_id='T-SIG-01',
            first_name='Juan',
            last_name='Dela Cruz',
            full_name='Juan Dela Cruz',
            barangay='Poblacion',
            contact_number='09000000123',
        )
        self.stall = Stall.objects.create(
            stall_number='DG-01',
            section=self.section,
            stall_type=self.stall_type,
            monthly_rate=Decimal('1000.00'),
            status='Occupied',
        )
        today = date.today()
        self.contract = RentalContract.objects.create(
            tenant=self.tenant,
            stall=self.stall,
            monthly_rent=Decimal('1000.00'),
            start_date=today - timedelta(days=30),
            end_date=today + timedelta(days=1065),
            status='Active',
        )
        self.billing = Billing.objects.create(
            tenant=self.tenant,
            stall=self.stall,
            contract=self.contract,
            billing_month=today.month,
            billing_year=today.year,
            rental_amount=Decimal('1000.00'),
            total_due=Decimal('1000.00'),
            amount_paid=Decimal('0.00'),
            balance=Decimal('1000.00'),
            due_date=today + timedelta(days=5),
            status='Unpaid',
        )
        self.payment = Payment.objects.create(
            receipt_number='DMPM-SIG-01',
            official_receipt_no='OR-SIG-01',
            tenant=self.tenant,
            stall=self.stall,
            billing=self.billing,
            billing_month=today.month,
            billing_year=today.year,
            rental_amount=Decimal('1000.00'),
            total_amount_due=Decimal('1000.00'),
            amount_paid=Decimal('500.00'),
            payment_date=today,
            payment_method='Cash',
            collected_by=self.admin,
            status='Partial',
        )
        self.notice = Notice.objects.create(
            tenant=self.tenant,
            notice_type='Payment Reminder',
            notice_number='NTC-SIG-01',
            date_issued=today,
            content='Please settle your balance.',
        )

    def _assert_has_signatory(self, html, label):
        lower = html.lower()
        self.assertIn('prepared by:', lower, msg=f'Missing "Prepared by:" in {label}')
        self.assertIn('mae b. colita', lower, msg=f'Missing "Mae B. Colita" in {label}')
        self.assertIn('municipal treasurer', lower, msg=f'Missing "Municipal Treasurer" in {label}')
        self.assertIn('noted by:', lower, msg=f'Missing "Noted by:" in {label}')
        self.assertEqual(lower.count('mae b. colita'), 1, msg=f'Duplicate signatory in {label}')
        idx_prepared = lower.index('prepared by:')
        idx_mae = lower.index('mae b. colita')
        idx_treasurer = lower.index('municipal treasurer', idx_mae)
        idx_noted = lower.index('noted by:')
        self.assertLess(
            idx_prepared, idx_mae,
            msg=f'"MAE B. COLITA" must appear under "Prepared by:" in {label}',
        )
        self.assertLess(
            idx_mae, idx_treasurer,
            msg=f'"MAE B. COLITA" must appear above "Municipal Treasurer" in {label}',
        )
        self.assertLess(
            idx_treasurer, idx_noted,
            msg=f'"Municipal Treasurer" must appear before "Noted by:" (leave Noted by blank) in {label}',
        )
        self.assertNotIn('verified by', lower, msg=f'Legacy "Verified by" still present in {label}')
        self.assertNotIn('collected by / cashier', lower, msg=f'Legacy cashier signature still present in {label}')

    def _assert_has_receipt_signatory(self, html, label):
        lower = html.lower()
        self.assertIn('mae b. colita', lower, msg=f'Missing "Mae B. Colita" in {label}')
        self.assertIn('municipal treasurer', lower, msg=f'Missing "Municipal Treasurer" in {label}')
        self.assertEqual(lower.count('mae b. colita'), 1, msg=f'Duplicate signatory in {label}')
        self.assertNotIn('prepared by:', lower, msg=f'Old "Prepared by:" still present in {label}')
        self.assertNotIn('noted by:', lower, msg=f'Old "Noted by:" still present in {label}')
        self.assertNotIn('verified by', lower, msg=f'Legacy "Verified by" still present in {label}')
        self.assertNotIn('collected by / cashier', lower, msg=f'Legacy cashier signature still present in {label}')

    def test_all_or_receipt_views_include_signatory(self):
        from core.views.payments import BATCH_RECEIPT_SESSION_KEY

        session = self.client.session
        session[BATCH_RECEIPT_SESSION_KEY] = [self.payment.pk]
        session.save()

        receipt_urls = [
            ('payment_receipt', reverse('payment_receipt', args=[self.payment.pk])),
            ('payment_print_receipt', reverse('payment_print_receipt', args=[self.payment.pk])),
            ('payment_batch_receipt', reverse('payment_batch_receipt')),
        ]
        for label, url in receipt_urls:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, msg=f'{label} returned {resp.status_code}')
            self._assert_has_receipt_signatory(resp.content.decode('utf-8'), label)

    def test_all_report_base_views_include_signatory(self):
        report_urls = [
            'report_daily',
            'report_weekly',
            'report_monthly',
            'report_annual',
            'report_section',
            'report_collector',
            'report_paid_tenants',
            'report_unpaid_tenants',
            'report_overdue',
            'report_ledger',
            'report_occupancy',
            'report_vacant',
            'report_remittance',
        ]
        for url_name in report_urls:
            resp = self.client.get(reverse(url_name))
            self.assertEqual(resp.status_code, 200, msg=f'{url_name} returned {resp.status_code}')
            self._assert_has_signatory(resp.content.decode('utf-8'), url_name)

    def test_all_standalone_print_views_include_signatory(self):
        urls = [
            ('report_remittance_print', reverse('report_remittance_print')),
            ('billing_collection_sheet_print', reverse('billing_collection_sheet_print')),
            ('billing_tenant_soa', reverse('billing_tenant_soa', args=[self.tenant.pk])),
            ('billing_list_print', reverse('billing_list_print')),
            ('billing_view_print', reverse('billing_view_print', args=[self.billing.pk])),
            ('contract_list_print', reverse('contract_list_print')),
            ('contract_view_print', reverse('contract_view_print', args=[self.contract.pk])),
            ('ledger_list_print', reverse('ledger_list_print')),
            ('ledger_print', reverse('ledger_print', args=[self.tenant.pk])),
            ('notice_list_print', reverse('notice_list_print')),
            ('notice_print', reverse('notice_print', args=[self.notice.pk])),
            ('payment_list_print', reverse('payment_list_print')),
            ('stall_list_print', reverse('stall_list_print')),
            ('stall_view_print', reverse('stall_view_print', args=[self.stall.pk])),
            ('tenant_list_print', reverse('tenant_list_print')),
            ('tenant_view_print', reverse('tenant_view_print', args=[self.tenant.pk])),
        ]
        for label, url in urls:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, msg=f'{label} returned {resp.status_code}')
            self._assert_has_signatory(resp.content.decode('utf-8'), label)

    def test_all_pdf_report_templates_include_signatory(self):
        pdf_templates = [
            'reports/pdf/collector.html',
            'reports/pdf/daily.html',
            'reports/pdf/ledger.html',
            'reports/pdf/monthly.html',
            'reports/pdf/occupancy.html',
            'reports/pdf/section.html',
        ]
        base_ctx = {
            'system_settings': self.settings_obj,
            'report_type': 'Test Report',
            'month': 12,
            'year': 2026,
            'month_name': 'December',
            'date_from': '2026-12-01',
            'date_to': '2026-12-03',
            'total_billed': Decimal('1000.00'),
            'total_collected': Decimal('500.00'),
            'total_debit': Decimal('1000.00'),
            'total_credit': Decimal('500.00'),
            'grand_total': Decimal('500.00'),
            'total': 1,
            'billings': [self.billing],
            'payments': [self.payment],
            'entries': [],
            'stalls': [self.stall],
            'section_data': [],
            'collector_data': [],
        }
        for tpl in pdf_templates:
            html = render_to_string(tpl, base_ctx)
            self._assert_has_signatory(html, tpl)
