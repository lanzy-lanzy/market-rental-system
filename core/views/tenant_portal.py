# core/views/tenant_portal.py
# Tenant self-service portal: a read-only, strictly isolated dashboard where a
# logged-in Tenant can review their own balance, payment milestones, upcoming
# due dates and complete transaction history. All data is scoped to the Tenant
# record linked to ``request.user``; there is no cross-tenant access.

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.core.paginator import Paginator
from django.db.models import Sum, Q
from django.utils import timezone
from django.views.decorators.http import require_POST
from datetime import date
from decimal import Decimal

from core.models import RentalContract, Billing, Payment, TenantLedger, AuditLog, Tenant, Notice
from core.forms import TenantPasswordChangeForm
from core.permissions import tenant_required, get_request_tenant


def is_htmx(request):
    return getattr(request, 'htmx', None) or request.headers.get('HX-Request') == 'true'


def _zero(value):
    return value if value is not None else Decimal('0.00')


def _try_autolink(request, user):
    """Repair a tenant-role login that has no linked ``Tenant`` row.

    Two scenarios produce this state today:

    * an admin created the account via ``/users/add/`` with role='tenant'
      instead of going through ``/tenants/add/`` (which is the canonical
      entry point that both creates the Tenant AND generates the login),
    * a legacy Tenant record exists but its ``user`` FK was never set.

    We attempt a safe, one-shot reconnection: match on ``tenant_id`` equal
    to the login username (case-insensitive), or on the email address. If
    exactly one candidate Tenant is found and is currently unassigned, we
    link it. Any ambiguity — multiple candidates, or the Tenant is already
    linked to a different user — is left untouched so we never silently
    re-point someone else's data.
    """
    if not user or not user.is_authenticated:
        return None
    base_qs = Tenant.objects.filter(user__isnull=True)
    candidates = list(base_qs.filter(tenant_id__iexact=user.username)[:2])
    if len(candidates) != 1 and user.email:
        candidates = list(base_qs.filter(email__iexact=user.email)[:2])
    if len(candidates) != 1:
        return None
    tenant = candidates[0]
    tenant.user = user
    tenant.save(update_fields=['user'])
    AuditLog.objects.create(
        user=user,
        action='UPDATE',
        module='Tenant',
        description=(
            f'Auto-linked tenant login {user.username} to Tenant {tenant.tenant_id} '
            'on first portal access (no prior link).'
        ),
        ip_address=request.META.get('REMOTE_ADDR'),
    )
    return tenant


def _render_no_tenant(request):
    """Rendered when a tenant-role account has no linked Tenant record."""
    return render(request, 'tenant_portal/no_tenant.html', {}, 200)


def _must_change_password(request):
    """True if the logged-in tenant still has a temporary auto-generated password."""
    profile = getattr(request.user, 'profile', None)
    return bool(profile and profile.must_change_password)


def _tenant_summary(tenant):
    """Authoritative financial totals for a single tenant (never cross-tenant)."""
    billings = Billing.objects.filter(tenant=tenant)
    payments = Payment.objects.filter(tenant=tenant, status__in=['Paid', 'Partial'])

    outstanding_qs = billings.filter(status__in=['Unpaid', 'Partial', 'Overdue'])
    total_billed = _zero(billings.aggregate(t=Sum('total_due'))['t'])
    total_paid = _zero(payments.aggregate(t=Sum('amount_paid'))['t'])
    outstanding_balance = _zero(outstanding_qs.aggregate(t=Sum('balance'))['t'])
    overdue_qs = outstanding_qs.filter(status='Overdue')
    overdue_balance = _zero(overdue_qs.aggregate(t=Sum('balance'))['t'])
    overdue_count = overdue_qs.count()

    return {
        'total_billed': total_billed,
        'total_paid': total_paid,
        'outstanding_balance': outstanding_balance,
        'overdue_balance': overdue_balance,
        'overdue_count': overdue_count,
    }


@tenant_required
def tenant_portal_dashboard(request):
    tenant = get_request_tenant(request.user)
    if not tenant:
        tenant = _try_autolink(request, request.user)
    if not tenant:
        return _render_no_tenant(request)

    if _must_change_password(request):
        messages.info(request, 'Please set a new password before using your portal.')
        return redirect('tenant_portal_password')

    today = date.today()
    summary = _tenant_summary(tenant)

    billings = Billing.objects.filter(tenant=tenant).select_related('stall', 'contract')
    payments = Payment.objects.filter(tenant=tenant).select_related('stall', 'billing', 'collected_by')

    active_contract = (
        RentalContract.objects.filter(tenant=tenant, status='Active')
        .select_related('stall', 'stall__section')
        .first()
    )
    active_stalls = (
        RentalContract.objects.filter(tenant=tenant, status='Active')
        .select_related('stall', 'stall__section')
        .order_by('stall__stall_number')
    )

    # Payment milestones: fully paid vs partial payments.
    fully_paid = (
        payments.filter(status='Paid')
        .order_by('-payment_date', '-created_at')[:6]
    )
    partial_paid = (
        payments.filter(status='Partial')
        .order_by('-payment_date', '-created_at')[:6]
    )

    # Upcoming due dates: still-outstanding bills with a due date from today forward.
    upcoming = (
        billings.filter(status__in=['Unpaid', 'Partial', 'Overdue'], due_date__gte=today)
        .order_by('due_date')[:6]
    )
    # If nothing is scheduled ahead, surface the most overdue items so the card is useful.
    if not upcoming:
        upcoming = (
            billings.filter(status__in=['Unpaid', 'Partial', 'Overdue'])
            .order_by('due_date')[:6]
        )

    # Recent transaction history (billing debits + payment credits) from the ledger.
    recent_ledger = (
        TenantLedger.objects.filter(tenant=tenant)
        .select_related('billing', 'billing__stall', 'payment')
        .order_by('-transaction_date', '-id')[:8]
    )

    context = {
        'tenant': tenant,
        'active_contract': active_contract,
        'active_stalls': active_stalls,
        'today': today,
        **summary,
        'fully_paid': fully_paid,
        'partial_paid': partial_paid,
        'upcoming': upcoming,
        'recent_ledger': recent_ledger,
    }
    return render(request, 'tenant_portal/dashboard.html', context)


@tenant_required
def tenant_portal_history(request):
    tenant = get_request_tenant(request.user)
    if not tenant:
        tenant = _try_autolink(request, request.user)
    if not tenant:
        return _render_no_tenant(request)

    if _must_change_password(request):
        messages.info(request, 'Please set a new password before using your portal.')
        return redirect('tenant_portal_password')

    summary = _tenant_summary(tenant)

    base_entries = TenantLedger.objects.filter(tenant=tenant)
    available_years = sorted(
        {y for y in base_entries.values_list('transaction_date__year', flat=True) if y},
        reverse=True,
    )
    if not available_years:
        available_years = [date.today().year]

    entries = base_entries.select_related('billing', 'billing__stall', 'payment')

    type_filter = (request.GET.get('type') or '').strip()
    raw_year = (request.GET.get('year') or '').strip()
    raw_month = (request.GET.get('month') or '').strip()
    status_filter = (request.GET.get('status') or '').strip()
    search_query = (request.GET.get('search') or '').strip()

    year_filter = ''
    if raw_year:
        try:
            year_int = int(raw_year)
            year_filter = str(year_int)
            entries = entries.filter(transaction_date__year=year_int)
            if year_int not in available_years:
                available_years = sorted(set(available_years) | {year_int}, reverse=True)
        except (ValueError, TypeError):
            year_filter = ''

    month_filter = ''
    if raw_month:
        try:
            month_int = int(raw_month)
            if 1 <= month_int <= 12:
                month_filter = str(month_int)
                entries = entries.filter(transaction_date__month=month_int)
        except (ValueError, TypeError):
            month_filter = ''

    if type_filter == 'billing':
        entries = entries.filter(debit__gt=0)
    elif type_filter == 'payment':
        entries = entries.filter(credit__gt=0)
    if status_filter:
        entries = entries.filter(
            Q(billing__status=status_filter) | Q(payment__status=status_filter)
        )
    if search_query:
        entries = entries.filter(
            Q(description__icontains=search_query)
            | Q(billing__stall__stall_number__icontains=search_query)
            | Q(payment__receipt_number__icontains=search_query)
        )

    entries = entries.order_by('-transaction_date', '-id')

    paginator = Paginator(entries, 15)
    page_obj = paginator.get_page(request.GET.get('page'))

    context = {
        'tenant': tenant,
        'page_obj': page_obj,
        'available_years': available_years,
        'type_filter': type_filter,
        'year_filter': year_filter,
        'month_filter': month_filter,
        'status_filter': status_filter,
        'search_query': search_query,
        'pagination_target': 'portal-history-wrapper',
        **summary,
    }
    template = 'tenant_portal/_history_table.html' if is_htmx(request) else 'tenant_portal/history.html'
    return render(request, template, context)


@tenant_required
def tenant_portal_password(request):
    """Tenant self-service password change.

    Reached from the portal nav, and enforced automatically on first login
    while the account still carries an admin-generated temporary password.
    """
    tenant = get_request_tenant(request.user)
    forcing = _must_change_password(request)

    if request.method == 'POST':
        form = TenantPasswordChangeForm(request.user, request.POST)
        if form.is_valid():
            user = form.save()
            # Keep the session valid after the password changes.
            update_session_auth_hash(request, user)
            profile = getattr(user, 'profile', None)
            if profile:
                profile.must_change_password = False
                profile.save(update_fields=['must_change_password'])
            AuditLog.objects.create(
                user=user,
                action='PASSWORD_CHANGE',
                module='Tenant',
                description=f'{user.username} changed their own password',
                ip_address=request.META.get('REMOTE_ADDR'),
            )
            messages.success(request, 'Your password has been changed successfully.')
            return redirect('tenant_portal')
        messages.error(request, 'Please correct the errors below.')
    else:
        form = TenantPasswordChangeForm(request.user)

    return render(request, 'tenant_portal/password.html', {
        'tenant': tenant,
        'form': form,
        'forcing': forcing,
    })


@tenant_required
def tenant_portal_notices(request):
    """List all notices issued to the logged-in tenant (with All / Unread / Read filter)."""
    tenant = get_request_tenant(request.user)
    if not tenant:
        tenant = _try_autolink(request, request.user)
    if not tenant:
        return _render_no_tenant(request)

    if _must_change_password(request):
        messages.info(request, 'Please set a new password before using your portal.')
        return redirect('tenant_portal_password')

    read_filter = (request.GET.get('filter') or 'all').strip().lower()
    if read_filter not in {'all', 'unread', 'read'}:
        read_filter = 'all'

    base_qs = Notice.objects.filter(tenant=tenant).order_by('-date_issued', '-created_at', '-id')
    total_count = base_qs.count()
    unread_count = base_qs.filter(is_read=False).count()
    read_count = total_count - unread_count

    notices = base_qs
    if read_filter == 'unread':
        notices = notices.filter(is_read=False)
    elif read_filter == 'read':
        notices = notices.filter(is_read=True)

    paginator = Paginator(notices, 10)
    page_obj = paginator.get_page(request.GET.get('page'))

    return render(request, 'tenant_portal/notices.html', {
        'tenant': tenant,
        'page_obj': page_obj,
        'read_filter': read_filter,
        'total_count': total_count,
        'unread_count': unread_count,
        'read_count': read_count,
    })


@tenant_required
def tenant_portal_notice_view(request, pk):
    """Display full notice details to the owning tenant and automatically mark it as read."""
    tenant = get_request_tenant(request.user)
    if not tenant:
        tenant = _try_autolink(request, request.user)
    if not tenant:
        return _render_no_tenant(request)

    if _must_change_password(request):
        messages.info(request, 'Please set a new password before using your portal.')
        return redirect('tenant_portal_password')

    # Strict tenant isolation: 404 if notice does not belong to this tenant.
    notice = get_object_or_404(Notice, pk=pk, tenant=tenant)
    if not notice.is_read:
        notice.is_read = True
        notice.read_at = timezone.now()
        notice.save(update_fields=['is_read', 'read_at'])

    return render(request, 'tenant_portal/notice_detail.html', {
        'tenant': tenant,
        'notice': notice,
    })


@tenant_required
@require_POST
def tenant_portal_notice_mark_read(request, pk):
    """Mark a single notice belonging to the logged-in tenant as read."""
    tenant = get_request_tenant(request.user)
    if not tenant:
        tenant = _try_autolink(request, request.user)
    if not tenant:
        return _render_no_tenant(request)

    notice = get_object_or_404(Notice, pk=pk, tenant=tenant)
    if not notice.is_read:
        notice.is_read = True
        notice.read_at = timezone.now()
        notice.save(update_fields=['is_read', 'read_at'])
        messages.success(request, f'Notice {notice.notice_number} marked as read.')

    next_url = request.POST.get('next') or request.META.get('HTTP_REFERER')
    if next_url and next_url.startswith('/'):
        return redirect(next_url)
    return redirect('tenant_portal_notices')


@tenant_required
@require_POST
def tenant_portal_notices_mark_all_read(request):
    """Mark all unread notices for the logged-in tenant as read."""
    tenant = get_request_tenant(request.user)
    if not tenant:
        tenant = _try_autolink(request, request.user)
    if not tenant:
        return _render_no_tenant(request)

    updated = Notice.objects.filter(tenant=tenant, is_read=False).update(
        is_read=True,
        read_at=timezone.now(),
    )
    if updated:
        messages.success(request, f'Marked {updated} notice{"s" if updated != 1 else ""} as read.')

    next_url = request.POST.get('next') or request.META.get('HTTP_REFERER')
    if next_url and next_url.startswith('/'):
        return redirect(next_url)
    return redirect('tenant_portal_notices')
