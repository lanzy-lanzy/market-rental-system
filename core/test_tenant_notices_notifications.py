from datetime import date

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from core.models import Notice, SystemSetting, Tenant, UserProfile


class TenantNoticeNotificationTests(TestCase):
    """End-to-end coverage for admin -> tenant in-app notice notifications,
    sidebar My Notices + counter badge, header bell, mark-as-read, and isolation."""

    @classmethod
    def setUpTestData(cls):
        SystemSetting.objects.get_or_create(
            municipality_name='Municipality of Dumingag',
            market_name='Dumingag Public Market',
            office_name='Market Administration Office',
            receipt_prefix='DMPM-',
        )
        cls.admin = User.objects.create_user(
            username='notice_admin', password='Admin!Pass123', is_staff=True, is_superuser=True
        )
        UserProfile.objects.create(user=cls.admin, role='admin')

        cls.tenant_a_user = User.objects.create_user(
            username='tenant_alpha', password='Tenant!Pass123', first_name='Alpha', last_name='Vendor'
        )
        UserProfile.objects.create(user=cls.tenant_a_user, role='tenant')
        cls.tenant_a = Tenant.objects.create(
            tenant_id='TEN-701',
            user=cls.tenant_a_user,
            first_name='Alpha',
            last_name='Vendor',
            full_name='Alpha Vendor',
            address='Poblacion, Dumingag',
            contact_number='09170000701',
            status='Active',
        )

        cls.tenant_b_user = User.objects.create_user(
            username='tenant_beta', password='Tenant!Pass123', first_name='Beta', last_name='Vendor'
        )
        UserProfile.objects.create(user=cls.tenant_b_user, role='tenant')
        cls.tenant_b = Tenant.objects.create(
            tenant_id='TEN-702',
            user=cls.tenant_b_user,
            first_name='Beta',
            last_name='Vendor',
            full_name='Beta Vendor',
            address='Poblacion, Dumingag',
            contact_number='09170000702',
            status='Active',
        )

    def _admin_create_notice(self, tenant, notice_type='Payment Reminder', content='Please settle rent.'):
        self.client.force_login(self.admin)
        resp = self.client.post(reverse('notice_add'), {
            'tenant': tenant.pk,
            'notice_type': notice_type,
            'date_issued': date.today().isoformat(),
            'content': content,
            'remarks': 'Official reminder',
        })
        self.assertEqual(resp.status_code, 302)
        return Notice.objects.filter(tenant=tenant).order_by('-id').first()

    def test_admin_created_notice_delivers_in_app_notification_and_badges_to_tenant(self):
        notice = self._admin_create_notice(
            self.tenant_a,
            notice_type='Overdue Notice',
            content='Your stall rental for this month is past due.',
        )
        self.assertIsNotNone(notice)
        self.assertFalse(notice.is_read)
        self.assertIsNone(notice.read_at)

        self.client.force_login(self.tenant_a_user)
        resp = self.client.get(reverse('tenant_portal'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context['unread_notice_count'], 1)
        self.assertEqual(len(resp.context['recent_unread_notices']), 1)

        html = resp.content.decode('utf-8')
        # Sidebar My Notices link + counter badge
        self.assertIn(f'href="{reverse("tenant_portal_notices")}"', html)
        self.assertIn('My Notices', html)
        self.assertIn('data-notice-sidebar-badge', html)
        # Header notification bell badge
        self.assertIn('data-notice-bell-badge', html)
        # Dashboard notification banner
        self.assertIn('data-notice-dashboard-banner', html)
        self.assertIn(notice.notice_number, html)

    def test_viewing_notice_marks_it_read_and_clears_counter_badge(self):
        notice = self._admin_create_notice(
            self.tenant_a,
            notice_type='Final Demand',
            content='Final demand for overdue stall rental.',
        )
        self.client.force_login(self.tenant_a_user)

        detail_resp = self.client.get(reverse('tenant_portal_notice_view', args=[notice.pk]))
        self.assertEqual(detail_resp.status_code, 200)
        self.assertContains(detail_resp, notice.notice_number)
        self.assertContains(detail_resp, 'Final demand for overdue stall rental.')

        notice.refresh_from_db()
        self.assertTrue(notice.is_read)
        self.assertIsNotNone(notice.read_at)

        # Counter badge and dashboard banner should now be gone
        dash_resp = self.client.get(reverse('tenant_portal'))
        self.assertEqual(dash_resp.context['unread_notice_count'], 0)
        html = dash_resp.content.decode('utf-8')
        self.assertNotIn('data-notice-sidebar-badge', html)
        self.assertNotIn('data-notice-bell-badge', html)
        self.assertNotIn('data-notice-dashboard-banner', html)

    def test_mark_single_and_mark_all_read_endpoints(self):
        n1 = self._admin_create_notice(self.tenant_a, notice_type='Payment Reminder', content='Notice 1')
        n2 = self._admin_create_notice(self.tenant_a, notice_type='Overdue Notice', content='Notice 2')
        n3 = self._admin_create_notice(self.tenant_a, notice_type='Final Demand', content='Notice 3')

        self.client.force_login(self.tenant_a_user)

        # Filter tabs on My Notices page
        unread_resp = self.client.get(reverse('tenant_portal_notices') + '?filter=unread')
        self.assertEqual(unread_resp.status_code, 200)
        self.assertEqual(unread_resp.context['unread_count'], 3)
        self.assertEqual(unread_resp.context['total_count'], 3)

        # Mark single notice read
        r1 = self.client.post(reverse('tenant_portal_notice_mark_read', args=[n1.pk]))
        self.assertEqual(r1.status_code, 302)
        n1.refresh_from_db()
        self.assertTrue(n1.is_read)
        self.assertIsNotNone(n1.read_at)

        dash_resp = self.client.get(reverse('tenant_portal'))
        self.assertEqual(dash_resp.context['unread_notice_count'], 2)

        # Mark all remaining notices read
        r_all = self.client.post(reverse('tenant_portal_notices_mark_all_read'))
        self.assertEqual(r_all.status_code, 302)
        n2.refresh_from_db()
        n3.refresh_from_db()
        self.assertTrue(n2.is_read)
        self.assertTrue(n3.is_read)

        read_resp = self.client.get(reverse('tenant_portal_notices') + '?filter=read')
        self.assertEqual(read_resp.context['read_count'], 3)
        self.assertEqual(read_resp.context['unread_count'], 0)

    def test_strict_tenant_isolation_for_notices_and_badges(self):
        notice_a = self._admin_create_notice(
            self.tenant_a,
            notice_type='Payment Reminder',
            content='Confidential notice for Alpha only.',
        )

        # Tenant B sees 0 unread notices and cannot view or mark-read Tenant A's notice
        self.client.force_login(self.tenant_b_user)
        b_dash = self.client.get(reverse('tenant_portal'))
        self.assertEqual(b_dash.status_code, 200)
        self.assertEqual(b_dash.context['unread_notice_count'], 0)
        self.assertNotIn('data-notice-sidebar-badge', b_dash.content.decode('utf-8'))

        b_notices = self.client.get(reverse('tenant_portal_notices'))
        self.assertEqual(b_notices.status_code, 200)
        self.assertNotContains(b_notices, notice_a.notice_number)

        b_view_a = self.client.get(reverse('tenant_portal_notice_view', args=[notice_a.pk]))
        self.assertEqual(b_view_a.status_code, 404)

        b_mark_a = self.client.post(reverse('tenant_portal_notice_mark_read', args=[notice_a.pk]))
        self.assertEqual(b_mark_a.status_code, 404)

        notice_a.refresh_from_db()
        self.assertFalse(notice_a.is_read)
