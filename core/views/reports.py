from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from core.permissions import management_required, admin_required, staff_required, is_collector
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Sum, Count, Q
from django.http import HttpResponse
from django.utils import timezone
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
import calendar

from core.models import (
    Stall, Tenant, RentalContract, Billing, Payment,
    TenantLedger, Notice, AuditLog, MarketSection, UserProfile
)


def is_htmx(request):
    return getattr(request, 'htmx', None) or request.headers.get('HX-Request') == 'true'


BILLING_STATUS_FILTER_LABELS = {
    '': 'All Outstanding',
    'all': 'All Statuses',
    'paid': 'Paid',
    'unpaid': 'Unpaid',
    'partial': 'Partial',
    'overdue': 'Overdue',
    'balance': 'With Balance (> 0)',
}


def _normalize_billing_status_filter(raw_status, default=''):
    value = (raw_status or '').strip().lower()
    if not value:
        return default
    if value in ('all', 'paid', 'unpaid', 'partial', 'overdue', 'balance'):
        return value
    return default


def _apply_billing_status_filter(queryset, status_filter, default_mode='outstanding'):
    """Filter a Billing queryset by status or remaining balance."""
    if status_filter == 'all':
        return queryset
    if status_filter == 'paid':
        return queryset.filter(status='Paid')
    if status_filter == 'unpaid':
        return queryset.filter(status='Unpaid')
    if status_filter == 'partial':
        return queryset.filter(status='Partial')
    if status_filter == 'overdue':
        return queryset.filter(status='Overdue')
    if status_filter == 'balance':
        return queryset.filter(balance__gt=0)

    if default_mode == 'paid':
        return queryset.filter(status='Paid')
    if default_mode == 'overdue':
        return queryset.filter(status='Overdue')
    if default_mode == 'outstanding':
        return queryset.filter(
            Q(status='Unpaid') | Q(status='Partial') | Q(status='Overdue') | Q(balance__gt=0)
        )
    return queryset


def _apply_billing_search_filter(queryset, search_query):
    if not search_query:
        return queryset
    return queryset.filter(
        Q(tenant__full_name__icontains=search_query)
        | Q(tenant__first_name__icontains=search_query)
        | Q(tenant__last_name__icontains=search_query)
        | Q(tenant__tenant_id__icontains=search_query)
        | Q(stall__stall_number__icontains=search_query)
        | Q(stall__section__name__icontains=search_query)
    )


def _parse_optional_int(value, min_val=None, max_val=None):
    raw = (value or '').strip()
    if not raw:
        return None
    try:
        num = int(raw)
    except (ValueError, TypeError):
        return None
    if min_val is not None and num < min_val:
        return None
    if max_val is not None and num > max_val:
        return None
    return num


def _group_billings_by_tenant(billings_qs, sort_by='balance_desc'):
    """Aggregate filtered Billing rows by tenant so each tenant appears once.

    Returns ``(grouped_rows, totals)`` where each row summarizes the tenant's
    stalls, sections, billing periods, rent, penalty, total due, paid, balance,
    earliest due date, and rolled-up status.
    """
    two_dp = Decimal('0.01')
    buckets = {}

    for billing in billings_qs:
        tid = billing.tenant_id
        bucket = buckets.get(tid)
        if bucket is None:
            bucket = {
                'tenant': billing.tenant,
                'stalls': set(),
                'sections': set(),
                'periods': set(),
                'statuses': set(),
                'billing_ids': [],
                'bills': [],
                'bill_count': 0,
                'earliest_due_date': billing.due_date,
                'rental_amount': Decimal('0.00'),
                'penalty_amount': Decimal('0.00'),
                'total_due': Decimal('0.00'),
                'amount_paid': Decimal('0.00'),
                'balance': Decimal('0.00'),
            }
            buckets[tid] = bucket

        bucket['billing_ids'].append(billing.pk)
        bucket['bills'].append(billing)
        bucket['bill_count'] += 1
        if billing.stall_id:
            bucket['stalls'].add(billing.stall.stall_number)
            if billing.stall.section_id:
                bucket['sections'].add(billing.stall.section.name)
        bucket['periods'].add((billing.billing_year, billing.billing_month))
        if billing.status:
            bucket['statuses'].add(billing.status)
        if billing.due_date and (
            bucket['earliest_due_date'] is None or billing.due_date < bucket['earliest_due_date']
        ):
            bucket['earliest_due_date'] = billing.due_date

        bucket['rental_amount'] += Decimal(billing.rental_amount or 0)
        bucket['penalty_amount'] += Decimal(billing.penalty_amount or 0)
        bucket['total_due'] += Decimal(billing.total_due or 0)
        bucket['amount_paid'] += Decimal(billing.amount_paid or 0)
        bucket['balance'] += Decimal(billing.balance or 0)

    grouped_rows = []
    total_rental = Decimal('0.00')
    total_penalty = Decimal('0.00')
    total_due = Decimal('0.00')
    total_collected = Decimal('0.00')
    total_balance = Decimal('0.00')
    total_bills = 0

    for bucket in buckets.values():
        statuses = bucket['statuses']
        balance = bucket['balance'].quantize(two_dp)
        amount_paid = bucket['amount_paid'].quantize(two_dp)

        if 'Overdue' in statuses:
            agg_status = 'Overdue'
        elif 'Partial' in statuses or (amount_paid > 0 and balance > 0):
            agg_status = 'Partial'
        elif balance > 0 or 'Unpaid' in statuses:
            agg_status = 'Unpaid'
        else:
            agg_status = 'Paid'

        sorted_periods = sorted(bucket['periods'])
        if not sorted_periods:
            periods_display = '—'
        elif len(sorted_periods) == 1:
            y, m = sorted_periods[0]
            periods_display = f'{m:02d}/{y}'
        else:
            y1, m1 = sorted_periods[0]
            y2, m2 = sorted_periods[-1]
            periods_display = f'{m1:02d}/{y1} – {m2:02d}/{y2}'

        sorted_bills = [
            {
                'id': b.pk,
                'period_label': f'{calendar.month_name[b.billing_month]} {b.billing_year}',
                'period_code': f'{b.billing_month:02d}/{b.billing_year}',
                'stall_number': b.stall.stall_number if b.stall_id else '—',
                'section_name': b.stall.section.name if b.stall_id and b.stall.section_id else '—',
                'rental_amount': Decimal(b.rental_amount or 0).quantize(two_dp),
                'penalty_amount': Decimal(b.penalty_amount or 0).quantize(two_dp),
                'total_due': Decimal(b.total_due or 0).quantize(two_dp),
                'amount_paid': Decimal(b.amount_paid or 0).quantize(two_dp),
                'balance': Decimal(b.balance or 0).quantize(two_dp),
                'due_date': b.due_date,
                'status': b.status,
            }
            for b in sorted(
                bucket['bills'],
                key=lambda b: (
                    b.billing_year,
                    b.billing_month,
                    b.stall.stall_number if b.stall_id else '',
                    b.pk,
                ),
            )
        ]

        row = {
            'tenant': bucket['tenant'],
            'stalls_display': ', '.join(sorted(bucket['stalls'])) or '—',
            'sections_display': ', '.join(sorted(bucket['sections'])) or '—',
            'periods_display': periods_display,
            'bill_count': bucket['bill_count'],
            'billing_ids': bucket['billing_ids'],
            'bills': sorted_bills,
            'earliest_due_date': bucket['earliest_due_date'],
            'rental_amount': bucket['rental_amount'].quantize(two_dp),
            'penalty_amount': bucket['penalty_amount'].quantize(two_dp),
            'total_due': bucket['total_due'].quantize(two_dp),
            'amount_paid': amount_paid,
            'balance': balance,
            'status': agg_status,
        }
        grouped_rows.append(row)

        total_rental += row['rental_amount']
        total_penalty += row['penalty_amount']
        total_due += row['total_due']
        total_collected += row['amount_paid']
        total_balance += row['balance']
        total_bills += row['bill_count']

    if sort_by == 'name':
        grouped_rows.sort(
            key=lambda r: ((r['tenant'].full_name or '').lower(), r['tenant'].tenant_id or '')
        )
    else:
        grouped_rows.sort(
            key=lambda r: (-r['balance'], (r['tenant'].full_name or '').lower(), r['tenant'].tenant_id or '')
        )

    totals = {
        'total_rental': total_rental,
        'total_penalty': total_penalty,
        'total_due': total_due,
        'total_collected': total_collected,
        'total_balance': total_balance,
        'tenant_count': len(grouped_rows),
        'total_bills': total_bills,
    }
    return grouped_rows, totals


def get_date_range(request):
    date_from = request.GET.get('date_from')
    date_to = request.GET.get('date_to')
    if not date_from:
        date_from = date.today().replace(day=1).isoformat()
    if not date_to:
        date_to = date.today().isoformat()
    return date_from, date_to


def get_month_year(request):
    month = request.GET.get('month', date.today().month)
    year = request.GET.get('year', date.today().year)
    try:
        month = int(month)
        year = int(year)
    except (ValueError, TypeError):
        month = date.today().month
        year = date.today().year
    return month, year


@management_required
def report_dashboard(request):
    today = date.today()
    month, year = get_month_year(request)
    _, last_day = calendar.monthrange(year, month)

    total_stalls = Stall.objects.count()
    occupied = Stall.objects.filter(status='Occupied').count()
    vacant = Stall.objects.filter(status='Vacant').count()

    billings = Billing.objects.filter(billing_month=month, billing_year=year)
    total_billed = billings.aggregate(total=Sum('total_due'))['total'] or 0
    total_collected = billings.aggregate(total=Sum('amount_paid'))['total'] or 0
    total_balance = billings.aggregate(total=Sum('balance'))['total'] or 0
    paid_count = billings.filter(status='Paid').count()
    unpaid_count = billings.filter(status='Unpaid').count()
    partial_count = billings.filter(status='Partial').count()
    overdue_count = billings.filter(status='Overdue').count()
    balance_count = billings.filter(balance__gt=0).count()
    total_count = billings.count()

    collection_rate = round(float(total_collected) / float(total_billed) * 100, 2) if total_billed else 0

    context = {
        'total_stalls': total_stalls,
        'occupied': occupied,
        'vacant': vacant,
        'month': month,
        'year': year,
        'total_billed': total_billed,
        'total_collected': total_collected,
        'total_balance': total_balance,
        'paid_count': paid_count,
        'unpaid_count': unpaid_count,
        'partial_count': partial_count,
        'overdue_count': overdue_count,
        'balance_count': balance_count,
        'total_count': total_count,
        'collection_rate': collection_rate,
        'month_name': calendar.month_name[month],
    }
    return render(request, 'reports/dashboard.html', context)


@management_required
def report_daily(request):
    date_from, date_to = get_date_range(request)
    payments = Payment.objects.filter(
        status__in=['Paid', 'Partial'],
        payment_date__gte=date_from,
        payment_date__lte=date_to,
    ).select_related('tenant', 'stall', 'collected_by').order_by('-payment_date', '-created_at', '-id')

    paginator = Paginator(payments, 50)
    page_obj = paginator.get_page(request.GET.get('page'))

    summary = payments.aggregate(
        total=Sum('amount_paid'),
        total_count=Count('id'),
        collection_days=Count(
            'payment_date',
            distinct=True,
            filter=Q(amount_paid__gt=0),
        ),
    )
    total_collected = summary['total'] or Decimal('0.00')
    total_count = summary['total_count']
    collection_days = summary['collection_days']
    average_daily_collection = (
        (total_collected / collection_days).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        if collection_days else Decimal('0.00')
    )

    context = {
        'page_obj': page_obj,
        'date_from': date_from,
        'date_to': date_to,
        'total_collected': total_collected,
        'total_count': total_count,
        'collection_days': collection_days,
        'average_daily_collection': average_daily_collection,
        'report_type': 'Daily Collection Report',
    }
    return render(request, 'reports/daily.html', context)


@management_required
def report_weekly(request):
    today = date.today()
    weekday = today.weekday()
    start_of_week = today - timedelta(days=weekday)
    end_of_week = start_of_week + timedelta(days=6)

    date_from = request.GET.get('date_from', start_of_week.isoformat())
    date_to = request.GET.get('date_to', end_of_week.isoformat())

    payments = Payment.objects.filter(
        status__in=['Paid', 'Partial'],
        payment_date__gte=date_from,
        payment_date__lte=date_to,
    ).select_related('tenant', 'stall', 'collected_by').order_by('-payment_date', '-created_at', '-id')

    paginator = Paginator(payments, 50)
    page_obj = paginator.get_page(request.GET.get('page'))

    total_collected = payments.aggregate(total=Sum('amount_paid'))['total'] or 0
    total_count = payments.count()

    context = {
        'page_obj': page_obj,
        'date_from': date_from,
        'date_to': date_to,
        'total_collected': total_collected,
        'total_count': total_count,
        'report_type': 'Weekly Collection Report',
    }
    return render(request, 'reports/weekly.html', context)


@management_required
def report_monthly(request):
    month, year = get_month_year(request)
    _, last_day = calendar.monthrange(year, month)
    start_date = date(year, month, 1)
    end_date = date(year, month, last_day)

    payments = Payment.objects.filter(
        status__in=['Paid', 'Partial'],
        payment_date__gte=start_date,
        payment_date__lte=end_date,
    ).select_related('tenant', 'stall', 'collected_by').order_by('-payment_date', '-created_at', '-id')

    paginator = Paginator(payments, 50)
    page_obj = paginator.get_page(request.GET.get('page'))

    total_collected = payments.aggregate(total=Sum('amount_paid'))['total'] or 0
    total_count = payments.count()

    billings = Billing.objects.filter(billing_month=month, billing_year=year)
    total_billed = billings.aggregate(total=Sum('total_due'))['total'] or 0

    context = {
        'page_obj': page_obj,
        'month': month,
        'year': year,
        'month_name': calendar.month_name[month],
        'total_collected': total_collected,
        'total_billed': total_billed,
        'total_count': total_count,
        'report_type': 'Monthly Collection Report',
    }
    return render(request, 'reports/monthly.html', context)


@management_required
def report_annual(request):
    year = request.GET.get('year', date.today().year)
    try:
        year = int(year)
    except (ValueError, TypeError):
        year = date.today().year

    monthly_data = []
    for m in range(1, 13):
        payments = Payment.objects.filter(
            status__in=['Paid', 'Partial'],
            payment_date__year=year,
            payment_date__month=m,
        )
        total = payments.aggregate(total=Sum('amount_paid'))['total'] or 0
        count = payments.count()
        monthly_data.append({
            'month': m,
            'month_name': calendar.month_name[m],
            'total': total,
            'count': count,
        })

    grand_total = sum(d['total'] for d in monthly_data)
    grand_count = sum(d['count'] for d in monthly_data)

    context = {
        'year': year,
        'monthly_data': monthly_data,
        'grand_total': grand_total,
        'grand_count': grand_count,
        'report_type': 'Annual Collection Report',
    }
    return render(request, 'reports/annual.html', context)


@management_required
def report_section(request):
    month, year = get_month_year(request)

    sections = MarketSection.objects.annotate(
        stall_count=Count('stalls')
    )
    section_data = []
    for section in sections:
        section_stalls = Stall.objects.filter(section=section)
        occupied = section_stalls.filter(status='Occupied').count()
        vacant = section_stalls.filter(status='Vacant').count()

        billings = Billing.objects.filter(
            stall__section=section,
            billing_month=month,
            billing_year=year,
        )
        total_billed = billings.aggregate(total=Sum('total_due'))['total'] or 0
        total_collected = billings.aggregate(total=Sum('amount_paid'))['total'] or 0
        total_balance = billings.aggregate(total=Sum('balance'))['total'] or 0

        section_data.append({
            'section': section,
            'total_stalls': section_stalls.count(),
            'occupied': occupied,
            'vacant': vacant,
            'total_billed': total_billed,
            'total_collected': total_collected,
            'total_balance': total_balance,
        })

    context = {
        'section_data': section_data,
        'month': month,
        'year': year,
        'month_name': calendar.month_name[month],
        'report_type': 'Collection by Section',
    }
    return render(request, 'reports/section.html', context)


@management_required
def report_collector(request):
    date_from, date_to = get_date_range(request)

    collectors = UserProfile.objects.filter(
        role__in=['collector', 'cashier', 'admin']
    ).select_related('user')
    collector_data = []
    for profile in collectors:
        payments = Payment.objects.filter(
            collected_by=profile.user,
            status__in=['Paid', 'Partial'],
            payment_date__gte=date_from,
            payment_date__lte=date_to,
        )
        total = payments.aggregate(total=Sum('amount_paid'))['total'] or 0
        count = payments.count()
        collector_data.append({
            'collector': profile.user,
            'total': total,
            'count': count,
        })

    grand_total = sum(d['total'] for d in collector_data)
    grand_count = sum(d['count'] for d in collector_data)

    context = {
        'collector_data': collector_data,
        'date_from': date_from,
        'date_to': date_to,
        'grand_total': grand_total,
        'grand_count': grand_count,
        'report_type': 'Collection by Collector',
    }
    return render(request, 'reports/collector.html', context)


@management_required
def report_paid_tenants(request):
    month, year = get_month_year(request)
    status_filter = _normalize_billing_status_filter(request.GET.get('status'), default='paid')
    search_query = (request.GET.get('search') or '').strip()

    billings = Billing.objects.filter(
        billing_month=month,
        billing_year=year,
    ).select_related('tenant', 'stall', 'stall__section')
    billings = _apply_billing_status_filter(billings, status_filter, default_mode='paid')
    billings = _apply_billing_search_filter(billings, search_query)

    grouped_rows, totals = _group_billings_by_tenant(billings, sort_by='name')

    paginator = Paginator(grouped_rows, 50)
    page_obj = paginator.get_page(request.GET.get('page'))

    context = {
        'page_obj': page_obj,
        'month': month,
        'year': year,
        'month_name': calendar.month_name[month],
        'status_filter': status_filter,
        'status_label': BILLING_STATUS_FILTER_LABELS.get(status_filter, 'Paid'),
        'search_query': search_query,
        'export_report_key': 'paid',
        'report_url_name': 'report_paid_tenants',
        'total_rental': totals['total_rental'],
        'total_penalty': totals['total_penalty'],
        'total_due': totals['total_due'],
        'total_collected': totals['total_collected'],
        'total_balance': totals['total_balance'],
        'total_count': totals['tenant_count'],
        'total_bills': totals['total_bills'],
        'report_type': 'Paid Tenants Report',
        'pagination_target': 'report-tenants-wrapper',
    }
    template = 'reports/_tenants_report_content.html' if is_htmx(request) else 'reports/paid_tenants.html'
    return render(request, template, context)


@management_required
def report_unpaid_tenants(request):
    month, year = get_month_year(request)
    status_filter = _normalize_billing_status_filter(request.GET.get('status'), default='')
    search_query = (request.GET.get('search') or '').strip()

    billings = Billing.objects.filter(
        billing_month=month,
        billing_year=year,
    ).select_related('tenant', 'stall', 'stall__section')
    billings = _apply_billing_status_filter(billings, status_filter, default_mode='outstanding')
    billings = _apply_billing_search_filter(billings, search_query)

    grouped_rows, totals = _group_billings_by_tenant(billings, sort_by='balance_desc')

    paginator = Paginator(grouped_rows, 50)
    page_obj = paginator.get_page(request.GET.get('page'))

    context = {
        'page_obj': page_obj,
        'month': month,
        'year': year,
        'month_name': calendar.month_name[month],
        'status_filter': status_filter,
        'status_label': BILLING_STATUS_FILTER_LABELS.get(status_filter, 'All Outstanding'),
        'search_query': search_query,
        'export_report_key': 'unpaid',
        'report_url_name': 'report_unpaid_tenants',
        'total_rental': totals['total_rental'],
        'total_penalty': totals['total_penalty'],
        'total_due': totals['total_due'],
        'total_collected': totals['total_collected'],
        'total_balance': totals['total_balance'],
        'total_unpaid': totals['total_balance'],
        'total_count': totals['tenant_count'],
        'total_bills': totals['total_bills'],
        'report_type': 'Unpaid Tenants Report',
        'pagination_target': 'report-tenants-wrapper',
    }
    template = 'reports/_tenants_report_content.html' if is_htmx(request) else 'reports/unpaid_tenants.html'
    return render(request, template, context)


@management_required
def report_overdue(request):
    status_filter = _normalize_billing_status_filter(request.GET.get('status'), default='overdue')
    search_query = (request.GET.get('search') or '').strip()
    month_filter = _parse_optional_int(request.GET.get('month'), min_val=1, max_val=12)
    year_filter = _parse_optional_int(request.GET.get('year'), min_val=1900, max_val=2100)

    billings = Billing.objects.select_related('tenant', 'stall', 'stall__section')
    if month_filter is not None:
        billings = billings.filter(billing_month=month_filter)
    if year_filter is not None:
        billings = billings.filter(billing_year=year_filter)
    billings = _apply_billing_status_filter(billings, status_filter, default_mode='overdue')
    billings = _apply_billing_search_filter(billings, search_query)

    grouped_rows, totals = _group_billings_by_tenant(billings, sort_by='balance_desc')

    paginator = Paginator(grouped_rows, 50)
    page_obj = paginator.get_page(request.GET.get('page'))

    context = {
        'page_obj': page_obj,
        'status_filter': status_filter,
        'status_label': BILLING_STATUS_FILTER_LABELS.get(status_filter, 'Overdue'),
        'search_query': search_query,
        'month_filter': month_filter,
        'year_filter': year_filter,
        'total_rental': totals['total_rental'],
        'total_penalty': totals['total_penalty'],
        'total_due': totals['total_due'],
        'total_collected': totals['total_collected'],
        'total_overdue': totals['total_balance'],
        'total_balance': totals['total_balance'],
        'total_count': totals['tenant_count'],
        'total_bills': totals['total_bills'],
        'report_type': 'Overdue Accounts Report',
        'pagination_target': 'report-overdue-wrapper',
    }
    template = 'reports/_overdue_content.html' if is_htmx(request) else 'reports/overdue.html'
    return render(request, template, context)


@management_required
def report_ledger(request):
    tenant_id = request.GET.get('tenant')
    date_from, date_to = get_date_range(request)

    today = timezone.localdate()
    entries = TenantLedger.objects.select_related('tenant', 'billing', 'payment').exclude(
        payment__isnull=True,
        billing__isnull=False,
        billing__due_date__gt=today,
        billing__amount_paid__lte=0,
    ).order_by('-transaction_date', '-created_at', '-id')
    if tenant_id:
        entries = entries.filter(tenant_id=tenant_id)
    if date_from:
        entries = entries.filter(transaction_date__gte=date_from)
    if date_to:
        entries = entries.filter(transaction_date__lte=date_to)

    paginator = Paginator(entries, 50)
    page_obj = paginator.get_page(request.GET.get('page'))

    total_debit = entries.aggregate(total=Sum('debit'))['total'] or 0
    total_credit = entries.aggregate(total=Sum('credit'))['total'] or 0

    context = {
        'page_obj': page_obj,
        'tenant_id': tenant_id,
        'date_from': date_from,
        'date_to': date_to,
        'total_debit': total_debit,
        'total_credit': total_credit,
        'report_type': 'Tenant Ledger Report',
    }
    return render(request, 'reports/ledger.html', context)


@management_required
def report_occupancy(request):
    stalls = Stall.objects.select_related('section', 'stall_type').all().order_by('section__name', 'stall_number')

    section_filter = request.GET.get('section')
    status_filter = request.GET.get('status')

    if section_filter:
        stalls = stalls.filter(section_id=section_filter)
    if status_filter:
        stalls = stalls.filter(status=status_filter)

    paginator = Paginator(stalls, 50)
    page_obj = paginator.get_page(request.GET.get('page'))

    total = stalls.count()
    occupied = stalls.filter(status='Occupied').count()
    vacant = stalls.filter(status='Vacant').count()

    sections = MarketSection.objects.all().order_by('name')

    context = {
        'page_obj': page_obj,
        'total': total,
        'occupied': occupied,
        'vacant': vacant,
        'sections': sections,
        'section_filter': section_filter,
        'status_filter': status_filter,
        'report_type': 'Stall Occupancy Report',
    }
    return render(request, 'reports/occupancy.html', context)


@management_required
def report_vacant(request):
    stalls = Stall.objects.filter(status='Vacant').select_related('section', 'stall_type').order_by('stall_number')
    section_filter = request.GET.get('section')
    if section_filter:
        stalls = stalls.filter(section_id=section_filter)

    paginator = Paginator(stalls, 50)
    page_obj = paginator.get_page(request.GET.get('page'))

    context = {
        'page_obj': page_obj,
        'total': stalls.count(),
        'section_filter': section_filter,
        'sections': MarketSection.objects.all().order_by('name'),
        'report_type': 'Vacant Stall Report',
    }
    return render(request, 'reports/vacant.html', context)


@management_required
def report_export_pdf(request):
    report_type = request.GET.get('report', 'monthly')
    month, year = get_month_year(request)
    date_from, date_to = get_date_range(request)
    raw_status = request.GET.get('status')
    search_query = (request.GET.get('search') or '').strip()

    try:
        import weasyprint
    except (ImportError, OSError) as e:
        messages.error(request, f'PDF export unavailable on this system ({e}). Install weasyprint system dependencies or use Excel/Print.')
        return render(request, 'reports/export_pdf.html', {'error': True})

    # Route to correct dataset and template
    if report_type == 'monthly':
        status_filter = _normalize_billing_status_filter(raw_status, default='all')
        billings = Billing.objects.filter(billing_month=month, billing_year=year).select_related('tenant', 'stall', 'stall__section')
        billings = _apply_billing_status_filter(billings, status_filter, default_mode='all')
        billings = _apply_billing_search_filter(billings, search_query)
        total_billed = billings.aggregate(total=Sum('total_due'))['total'] or 0
        total_collected = billings.aggregate(total=Sum('amount_paid'))['total'] or 0
        template = 'reports/pdf/monthly.html'
        context = {'billings': billings, 'month': month, 'year': year, 'month_name': calendar.month_name[month], 'total_billed': total_billed, 'total_collected': total_collected, 'status_label': BILLING_STATUS_FILTER_LABELS.get(status_filter, ''), 'report_type': 'Monthly Collection Report'}
    elif report_type == 'daily':
        payments = Payment.objects.filter(status__in=['Paid', 'Partial'], payment_date__gte=date_from, payment_date__lte=date_to).select_related('tenant', 'stall', 'collected_by')
        total_collected = payments.aggregate(total=Sum('amount_paid'))['total'] or 0
        template = 'reports/pdf/daily.html'
        context = {'payments': payments, 'date_from': date_from, 'date_to': date_to, 'total_collected': total_collected, 'report_type': 'Daily Collection Report'}
    elif report_type == 'weekly':
        payments = Payment.objects.filter(status__in=['Paid', 'Partial'], payment_date__gte=date_from, payment_date__lte=date_to).select_related('tenant', 'stall', 'collected_by')
        total_collected = payments.aggregate(total=Sum('amount_paid'))['total'] or 0
        template = 'reports/pdf/daily.html'
        context = {'payments': payments, 'date_from': date_from, 'date_to': date_to, 'total_collected': total_collected, 'report_type': 'Weekly Collection Report'}
    elif report_type == 'annual':
        payments = Payment.objects.filter(status__in=['Paid', 'Partial'], payment_date__year=year).select_related('tenant', 'stall', 'collected_by')
        total_collected = payments.aggregate(total=Sum('amount_paid'))['total'] or 0
        template = 'reports/pdf/daily.html'
        context = {'payments': payments, 'date_from': f'{year}-01-01', 'date_to': f'{year}-12-31', 'total_collected': total_collected, 'report_type': f'Annual Collection Report {year}'}
    elif report_type == 'section':
        from core.models import MarketSection
        sections = MarketSection.objects.annotate(stall_count=__import__('django.db.models', fromlist=['Count']).Count('stalls'))
        section_data = []
        for section in sections:
            section_stalls = Stall.objects.filter(section=section)
            occupied = section_stalls.filter(status='Occupied').count()
            vacant = section_stalls.filter(status='Vacant').count()
            billings = Billing.objects.filter(stall__section=section, billing_month=month, billing_year=year)
            total_billed = billings.aggregate(total=Sum('total_due'))['total'] or 0
            total_collected = billings.aggregate(total=Sum('amount_paid'))['total'] or 0
            total_balance = billings.aggregate(total=Sum('balance'))['total'] or 0
            section_data.append({'section': section, 'total_stalls': section_stalls.count(), 'occupied': occupied, 'vacant': vacant, 'total_billed': total_billed, 'total_collected': total_collected, 'total_balance': total_balance})
        template = 'reports/pdf/section.html'
        context = {'section_data': section_data, 'month': month, 'year': year, 'month_name': __import__('calendar').month_name[month], 'report_type': 'Collection by Section'}
    elif report_type == 'collector':
        from core.models import UserProfile
        collectors = UserProfile.objects.filter(role__in=['collector', 'cashier', 'admin']).select_related('user')
        collector_data = []
        for profile in collectors:
            payments = Payment.objects.filter(collected_by=profile.user, status__in=['Paid', 'Partial'], payment_date__gte=date_from, payment_date__lte=date_to)
            total = payments.aggregate(total=Sum('amount_paid'))['total'] or 0
            count = payments.count()
            collector_data.append({'collector': profile.user, 'total': total, 'count': count})
        grand_total = sum(d['total'] for d in collector_data)
        template = 'reports/pdf/collector.html'
        context = {'collector_data': collector_data, 'date_from': date_from, 'date_to': date_to, 'grand_total': grand_total, 'report_type': 'Collection by Collector'}
    elif report_type in ['paid', 'paid_tenants']:
        status_filter = _normalize_billing_status_filter(raw_status, default='paid')
        billings = Billing.objects.filter(billing_month=month, billing_year=year).select_related('tenant', 'stall', 'stall__section')
        billings = _apply_billing_status_filter(billings, status_filter, default_mode='paid')
        billings = _apply_billing_search_filter(billings, search_query)
        grouped_rows, totals = _group_billings_by_tenant(billings, sort_by='name')
        template = 'reports/pdf/monthly.html'
        context = {
            'grouped_rows': grouped_rows,
            'month': month,
            'year': year,
            'month_name': calendar.month_name[month],
            'total_rental': totals['total_rental'],
            'total_penalty': totals['total_penalty'],
            'total_billed': totals['total_due'],
            'total_collected': totals['total_collected'],
            'total_balance': totals['total_balance'],
            'total_count': totals['tenant_count'],
            'total_bills': totals['total_bills'],
            'status_label': BILLING_STATUS_FILTER_LABELS.get(status_filter, 'Paid'),
            'report_type': 'Paid Tenants Report',
        }
    elif report_type in ['unpaid', 'unpaid_tenants']:
        status_filter = _normalize_billing_status_filter(raw_status, default='')
        billings = Billing.objects.filter(billing_month=month, billing_year=year).select_related('tenant', 'stall', 'stall__section')
        billings = _apply_billing_status_filter(billings, status_filter, default_mode='outstanding')
        billings = _apply_billing_search_filter(billings, search_query)
        grouped_rows, totals = _group_billings_by_tenant(billings, sort_by='balance_desc')
        template = 'reports/pdf/monthly.html'
        context = {
            'grouped_rows': grouped_rows,
            'month': month,
            'year': year,
            'month_name': calendar.month_name[month],
            'total_rental': totals['total_rental'],
            'total_penalty': totals['total_penalty'],
            'total_billed': totals['total_due'],
            'total_collected': totals['total_collected'],
            'total_balance': totals['total_balance'],
            'total_count': totals['tenant_count'],
            'total_bills': totals['total_bills'],
            'status_label': BILLING_STATUS_FILTER_LABELS.get(status_filter, 'All Outstanding'),
            'report_type': 'Unpaid Tenants Report',
        }
    elif report_type == 'overdue':
        status_filter = _normalize_billing_status_filter(raw_status, default='overdue')
        month_filter = _parse_optional_int(request.GET.get('month'), min_val=1, max_val=12)
        year_filter = _parse_optional_int(request.GET.get('year'), min_val=1900, max_val=2100)
        billings = Billing.objects.select_related('tenant', 'stall', 'stall__section')
        if month_filter is not None:
            billings = billings.filter(billing_month=month_filter)
        if year_filter is not None:
            billings = billings.filter(billing_year=year_filter)
        billings = _apply_billing_status_filter(billings, status_filter, default_mode='overdue')
        billings = _apply_billing_search_filter(billings, search_query)
        grouped_rows, totals = _group_billings_by_tenant(billings, sort_by='balance_desc')
        template = 'reports/pdf/monthly.html'
        context = {
            'grouped_rows': grouped_rows,
            'month': month_filter or month,
            'year': year_filter or year,
            'month_name': calendar.month_name[month_filter] if month_filter else 'All Months',
            'total_rental': totals['total_rental'],
            'total_penalty': totals['total_penalty'],
            'total_billed': totals['total_due'],
            'total_collected': totals['total_collected'],
            'total_balance': totals['total_balance'],
            'total_count': totals['tenant_count'],
            'total_bills': totals['total_bills'],
            'status_label': BILLING_STATUS_FILTER_LABELS.get(status_filter, 'Overdue'),
            'report_type': 'Overdue Accounts Report',
        }
    elif report_type in ['occupancy', 'vacant']:
        qs = Stall.objects.select_related('section', 'stall_type').all().order_by('section__name', 'stall_number')
        section_filter = (request.GET.get('section') or '').strip()
        occ_status_filter = (request.GET.get('status') or '').strip()
        if section_filter and section_filter != 'None':
            qs = qs.filter(section_id=section_filter)
        if report_type == 'vacant':
            qs = qs.filter(status='Vacant')
        elif occ_status_filter and occ_status_filter != 'None':
            qs = qs.filter(status=occ_status_filter)
        template = 'reports/pdf/occupancy.html'
        context = {'stalls': qs, 'total': qs.count(), 'report_type': 'Vacant Stall Report' if report_type == 'vacant' else 'Stall Occupancy Report'}
    elif report_type == 'ledger':
        tenant_id = request.GET.get('tenant')
        today = timezone.localdate()
        entries = TenantLedger.objects.select_related('tenant', 'billing', 'payment').exclude(
            payment__isnull=True,
            billing__isnull=False,
            billing__due_date__gt=today,
            billing__amount_paid__lte=0,
        ).order_by('-transaction_date', '-created_at', '-id')
        if tenant_id:
            entries = entries.filter(tenant_id=tenant_id)
        if date_from:
            entries = entries.filter(transaction_date__gte=date_from)
        if date_to:
            entries = entries.filter(transaction_date__lte=date_to)
        total_debit = entries.aggregate(total=Sum('debit'))['total'] or 0
        total_credit = entries.aggregate(total=Sum('credit'))['total'] or 0
        template = 'reports/pdf/ledger.html'
        context = {'entries': entries, 'date_from': date_from, 'date_to': date_to, 'total_debit': total_debit, 'total_credit': total_credit, 'report_type': 'Tenant Ledger Report'}
    else:
        billings = Billing.objects.filter(billing_month=month, billing_year=year).select_related('tenant', 'stall')
        total_billed = billings.aggregate(total=Sum('total_due'))['total'] or 0
        total_collected = billings.aggregate(total=Sum('amount_paid'))['total'] or 0
        template = 'reports/pdf/monthly.html'
        context = {'billings': billings, 'month': month, 'year': year, 'month_name': __import__('calendar').month_name[month], 'total_billed': total_billed, 'total_collected': total_collected, 'report_type': 'Collection Report'}

    html_string = render(request, template, context).content
    # weasyprint expects str, decode if bytes
    if isinstance(html_string, bytes):
        html_string = html_string.decode('utf-8')
    pdf_file = weasyprint.HTML(string=html_string).write_pdf()
    response = HttpResponse(pdf_file, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{report_type}_report_{date.today()}.pdf"'
    return response


@management_required
def report_export_excel(request):
    report_type = request.GET.get('report', 'monthly')
    month, year = get_month_year(request)
    date_from, date_to = get_date_range(request)
    raw_status = request.GET.get('status')
    search_query = (request.GET.get('search') or '').strip()

    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment
    except ImportError:
        messages.error(request, 'openpyxl is not installed. Excel export is unavailable.')
        return render(request, 'reports/export_excel.html', {'error': True})

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f'{report_type.title()} Report'

    header_font = Font(bold=True, color='FFFFFF')
    header_fill = PatternFill(start_color='115E59', end_color='115E59', fill_type='solid')

    def style_header(headers):
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal='center')

    if report_type == 'monthly':
        status_filter = _normalize_billing_status_filter(raw_status, default='all')
        billings = Billing.objects.filter(billing_month=month, billing_year=year).select_related('tenant', 'stall', 'stall__section')
        billings = _apply_billing_status_filter(billings, status_filter, default_mode='all')
        billings = _apply_billing_search_filter(billings, search_query)
        headers = ['Tenant ID', 'Tenant Name', 'Stall', 'Section', 'Rental', 'Penalty', 'Total Due', 'Amount Paid', 'Balance', 'Status']
        style_header(headers)
        for row, billing in enumerate(billings, 2):
            ws.cell(row=row, column=1, value=billing.tenant.tenant_id)
            ws.cell(row=row, column=2, value=billing.tenant.full_name)
            ws.cell(row=row, column=3, value=billing.stall.stall_number)
            ws.cell(row=row, column=4, value=billing.stall.section.name)
            ws.cell(row=row, column=5, value=float(billing.rental_amount))
            ws.cell(row=row, column=6, value=float(billing.penalty_amount))
            ws.cell(row=row, column=7, value=float(billing.total_due))
            ws.cell(row=row, column=8, value=float(billing.amount_paid))
            ws.cell(row=row, column=9, value=float(billing.balance))
            ws.cell(row=row, column=10, value=billing.get_status_display())
    elif report_type in ['daily', 'weekly']:
        payments = Payment.objects.filter(status__in=['Paid', 'Partial'], payment_date__gte=date_from, payment_date__lte=date_to).select_related('tenant', 'stall', 'collected_by')
        headers = ['Receipt#', 'Date', 'Tenant', 'Stall', 'Amount Paid', 'Method', 'Collected By', 'Status']
        style_header(headers)
        for row, payment in enumerate(payments, 2):
            ws.cell(row=row, column=1, value=payment.receipt_number)
            ws.cell(row=row, column=2, value=payment.payment_date.isoformat())
            ws.cell(row=row, column=3, value=payment.tenant.full_name)
            ws.cell(row=row, column=4, value=payment.stall.stall_number)
            ws.cell(row=row, column=5, value=float(payment.amount_paid))
            ws.cell(row=row, column=6, value=payment.get_payment_method_display())
            ws.cell(row=row, column=7, value=payment.collected_by.get_full_name() if payment.collected_by else '')
            ws.cell(row=row, column=8, value=payment.get_status_display())
    elif report_type == 'annual':
        headers = ['Month', 'Transactions', 'Total Collected', '% of Grand']
        style_header(headers)
        monthly_data = []
        for m in range(1, 13):
            payments = Payment.objects.filter(status__in=['Paid', 'Partial'], payment_date__year=year, payment_date__month=m)
            total = payments.aggregate(total=Sum('amount_paid'))['total'] or 0
            count = payments.count()
            monthly_data.append((m, count, total))
        grand = sum(t for _, _, t in monthly_data)
        for idx, (m, count, total) in enumerate(monthly_data, 2):
            ws.cell(row=idx, column=1, value=__import__('calendar').month_name[m])
            ws.cell(row=idx, column=2, value=count)
            ws.cell(row=idx, column=3, value=float(total))
            ws.cell(row=idx, column=4, value=round(float(total)/float(grand)*100,2) if grand else 0)
    elif report_type == 'section':
        from core.models import MarketSection
        sections = MarketSection.objects.all()
        headers = ['Section', 'Stalls', 'Occupied', 'Vacant', 'Billed', 'Collected', 'Balance']
        style_header(headers)
        for row, section in enumerate(sections, 2):
            section_stalls = Stall.objects.filter(section=section)
            occupied = section_stalls.filter(status='Occupied').count()
            vacant = section_stalls.filter(status='Vacant').count()
            billings = Billing.objects.filter(stall__section=section, billing_month=month, billing_year=year)
            total_billed = billings.aggregate(total=Sum('total_due'))['total'] or 0
            total_collected = billings.aggregate(total=Sum('amount_paid'))['total'] or 0
            total_balance = billings.aggregate(total=Sum('balance'))['total'] or 0
            ws.cell(row=row, column=1, value=section.name)
            ws.cell(row=row, column=2, value=section_stalls.count())
            ws.cell(row=row, column=3, value=occupied)
            ws.cell(row=row, column=4, value=vacant)
            ws.cell(row=row, column=5, value=float(total_billed))
            ws.cell(row=row, column=6, value=float(total_collected))
            ws.cell(row=row, column=7, value=float(total_balance))
    elif report_type == 'collector':
        from core.models import UserProfile
        collectors = UserProfile.objects.filter(role__in=['collector', 'cashier', 'admin']).select_related('user')
        headers = ['Collector', 'Transactions', 'Total Collected']
        style_header(headers)
        for row, profile in enumerate(collectors, 2):
            payments = Payment.objects.filter(collected_by=profile.user, status__in=['Paid', 'Partial'], payment_date__gte=date_from, payment_date__lte=date_to)
            total = payments.aggregate(total=Sum('amount_paid'))['total'] or 0
            ws.cell(row=row, column=1, value=profile.user.get_full_name() or profile.user.username)
            ws.cell(row=row, column=2, value=payments.count())
            ws.cell(row=row, column=3, value=float(total))
    elif report_type in ['paid', 'paid_tenants']:
        status_filter = _normalize_billing_status_filter(raw_status, default='paid')
        billings = Billing.objects.filter(billing_month=month, billing_year=year).select_related('tenant', 'stall', 'stall__section')
        billings = _apply_billing_status_filter(billings, status_filter, default_mode='paid')
        billings = _apply_billing_search_filter(billings, search_query)
        grouped_rows, totals = _group_billings_by_tenant(billings, sort_by='name')
        headers = ['Tenant ID', 'Tenant Name', 'Stall(s)', 'Section(s)', 'Periods', 'Bills', 'Rental', 'Penalty', 'Total Due', 'Amount Paid', 'Balance', 'Status']
        style_header(headers)
        for row_idx, item in enumerate(grouped_rows, 2):
            ws.cell(row=row_idx, column=1, value=item['tenant'].tenant_id)
            ws.cell(row=row_idx, column=2, value=item['tenant'].full_name)
            ws.cell(row=row_idx, column=3, value=item['stalls_display'])
            ws.cell(row=row_idx, column=4, value=item['sections_display'])
            ws.cell(row=row_idx, column=5, value=item['periods_display'])
            ws.cell(row=row_idx, column=6, value=item['bill_count'])
            ws.cell(row=row_idx, column=7, value=float(item['rental_amount']))
            ws.cell(row=row_idx, column=8, value=float(item['penalty_amount']))
            ws.cell(row=row_idx, column=9, value=float(item['total_due']))
            ws.cell(row=row_idx, column=10, value=float(item['amount_paid']))
            ws.cell(row=row_idx, column=11, value=float(item['balance']))
            ws.cell(row=row_idx, column=12, value=item['status'])
        total_row = len(grouped_rows) + 2
        bold_font = Font(bold=True)
        ws.cell(row=total_row, column=1, value='GRAND TOTAL').font = bold_font
        ws.cell(row=total_row, column=2, value=f"{totals['tenant_count']} tenant(s)").font = bold_font
        ws.cell(row=total_row, column=6, value=totals['total_bills']).font = bold_font
        ws.cell(row=total_row, column=7, value=float(totals['total_rental'])).font = bold_font
        ws.cell(row=total_row, column=8, value=float(totals['total_penalty'])).font = bold_font
        ws.cell(row=total_row, column=9, value=float(totals['total_due'])).font = bold_font
        ws.cell(row=total_row, column=10, value=float(totals['total_collected'])).font = bold_font
        ws.cell(row=total_row, column=11, value=float(totals['total_balance'])).font = bold_font
    elif report_type in ['unpaid', 'unpaid_tenants']:
        status_filter = _normalize_billing_status_filter(raw_status, default='')
        billings = Billing.objects.filter(billing_month=month, billing_year=year).select_related('tenant', 'stall', 'stall__section')
        billings = _apply_billing_status_filter(billings, status_filter, default_mode='outstanding')
        billings = _apply_billing_search_filter(billings, search_query)
        grouped_rows, totals = _group_billings_by_tenant(billings, sort_by='balance_desc')
        headers = ['Tenant ID', 'Tenant Name', 'Stall(s)', 'Section(s)', 'Periods', 'Bills', 'Rental', 'Penalty', 'Total Due', 'Amount Paid', 'Balance', 'Status']
        style_header(headers)
        for row_idx, item in enumerate(grouped_rows, 2):
            ws.cell(row=row_idx, column=1, value=item['tenant'].tenant_id)
            ws.cell(row=row_idx, column=2, value=item['tenant'].full_name)
            ws.cell(row=row_idx, column=3, value=item['stalls_display'])
            ws.cell(row=row_idx, column=4, value=item['sections_display'])
            ws.cell(row=row_idx, column=5, value=item['periods_display'])
            ws.cell(row=row_idx, column=6, value=item['bill_count'])
            ws.cell(row=row_idx, column=7, value=float(item['rental_amount']))
            ws.cell(row=row_idx, column=8, value=float(item['penalty_amount']))
            ws.cell(row=row_idx, column=9, value=float(item['total_due']))
            ws.cell(row=row_idx, column=10, value=float(item['amount_paid']))
            ws.cell(row=row_idx, column=11, value=float(item['balance']))
            ws.cell(row=row_idx, column=12, value=item['status'])
        total_row = len(grouped_rows) + 2
        bold_font = Font(bold=True)
        ws.cell(row=total_row, column=1, value='GRAND TOTAL').font = bold_font
        ws.cell(row=total_row, column=2, value=f"{totals['tenant_count']} tenant(s)").font = bold_font
        ws.cell(row=total_row, column=6, value=totals['total_bills']).font = bold_font
        ws.cell(row=total_row, column=7, value=float(totals['total_rental'])).font = bold_font
        ws.cell(row=total_row, column=8, value=float(totals['total_penalty'])).font = bold_font
        ws.cell(row=total_row, column=9, value=float(totals['total_due'])).font = bold_font
        ws.cell(row=total_row, column=10, value=float(totals['total_collected'])).font = bold_font
        ws.cell(row=total_row, column=11, value=float(totals['total_balance'])).font = bold_font
    elif report_type == 'overdue':
        status_filter = _normalize_billing_status_filter(raw_status, default='overdue')
        month_filter = _parse_optional_int(request.GET.get('month'), min_val=1, max_val=12)
        year_filter = _parse_optional_int(request.GET.get('year'), min_val=1900, max_val=2100)
        billings = Billing.objects.select_related('tenant', 'stall', 'stall__section')
        if month_filter is not None:
            billings = billings.filter(billing_month=month_filter)
        if year_filter is not None:
            billings = billings.filter(billing_year=year_filter)
        billings = _apply_billing_status_filter(billings, status_filter, default_mode='overdue')
        billings = _apply_billing_search_filter(billings, search_query)
        grouped_rows, totals = _group_billings_by_tenant(billings, sort_by='balance_desc')
        headers = ['Tenant ID', 'Tenant Name', 'Stall(s)', 'Section(s)', 'Periods', 'Bills', 'Rental', 'Penalty', 'Total Due', 'Amount Paid', 'Balance', 'Earliest Due', 'Status']
        style_header(headers)
        for row_idx, item in enumerate(grouped_rows, 2):
            ws.cell(row=row_idx, column=1, value=item['tenant'].tenant_id)
            ws.cell(row=row_idx, column=2, value=item['tenant'].full_name)
            ws.cell(row=row_idx, column=3, value=item['stalls_display'])
            ws.cell(row=row_idx, column=4, value=item['sections_display'])
            ws.cell(row=row_idx, column=5, value=item['periods_display'])
            ws.cell(row=row_idx, column=6, value=item['bill_count'])
            ws.cell(row=row_idx, column=7, value=float(item['rental_amount']))
            ws.cell(row=row_idx, column=8, value=float(item['penalty_amount']))
            ws.cell(row=row_idx, column=9, value=float(item['total_due']))
            ws.cell(row=row_idx, column=10, value=float(item['amount_paid']))
            ws.cell(row=row_idx, column=11, value=float(item['balance']))
            ws.cell(row=row_idx, column=12, value=item['earliest_due_date'].isoformat() if item['earliest_due_date'] else '')
            ws.cell(row=row_idx, column=13, value=item['status'])
        total_row = len(grouped_rows) + 2
        bold_font = Font(bold=True)
        ws.cell(row=total_row, column=1, value='GRAND TOTAL').font = bold_font
        ws.cell(row=total_row, column=2, value=f"{totals['tenant_count']} tenant(s)").font = bold_font
        ws.cell(row=total_row, column=6, value=totals['total_bills']).font = bold_font
        ws.cell(row=total_row, column=7, value=float(totals['total_rental'])).font = bold_font
        ws.cell(row=total_row, column=8, value=float(totals['total_penalty'])).font = bold_font
        ws.cell(row=total_row, column=9, value=float(totals['total_due'])).font = bold_font
        ws.cell(row=total_row, column=10, value=float(totals['total_collected'])).font = bold_font
        ws.cell(row=total_row, column=11, value=float(totals['total_balance'])).font = bold_font
    elif report_type in ['occupancy', 'vacant']:
        qs = Stall.objects.select_related('section', 'stall_type').all().order_by('section__name', 'stall_number')
        section_filter = (request.GET.get('section') or '').strip()
        occ_status_filter = (request.GET.get('status') or '').strip()
        if section_filter and section_filter != 'None':
            qs = qs.filter(section_id=section_filter)
        if report_type == 'vacant':
            qs = qs.filter(status='Vacant')
        elif occ_status_filter and occ_status_filter != 'None':
            qs = qs.filter(status=occ_status_filter)
        headers = ['Stall #', 'Section', 'Type', 'Size', 'Monthly Rate', 'Status', 'Tenant']
        style_header(headers)
        for row, stall in enumerate(qs, 2):
            tenant_name = ''
            active_contract = stall.contracts.filter(status='Active').first()
            if active_contract:
                tenant_name = active_contract.tenant.full_name
            ws.cell(row=row, column=1, value=stall.stall_number)
            ws.cell(row=row, column=2, value=stall.section.name)
            ws.cell(row=row, column=3, value=stall.stall_type.name if stall.stall_type else '--')
            ws.cell(row=row, column=4, value=float(stall.size) if stall.size else 0)
            ws.cell(row=row, column=5, value=float(stall.monthly_rate))
            ws.cell(row=row, column=6, value=stall.status)
            ws.cell(row=row, column=7, value=tenant_name)
    elif report_type == 'ledger':
        tenant_id = request.GET.get('tenant')
        today = timezone.localdate()
        entries = TenantLedger.objects.select_related('tenant', 'billing', 'payment').exclude(
            payment__isnull=True,
            billing__isnull=False,
            billing__due_date__gt=today,
            billing__amount_paid__lte=0,
        ).order_by('-transaction_date', '-created_at', '-id')
        if tenant_id:
            entries = entries.filter(tenant_id=tenant_id)
        if date_from:
            entries = entries.filter(transaction_date__gte=date_from)
        if date_to:
            entries = entries.filter(transaction_date__lte=date_to)
        headers = ['Date', 'Tenant', 'Description', 'Debit', 'Credit', 'Balance']
        style_header(headers)
        for row, entry in enumerate(entries, 2):
            ws.cell(row=row, column=1, value=entry.transaction_date.isoformat())
            ws.cell(row=row, column=2, value=entry.tenant.full_name)
            ws.cell(row=row, column=3, value=entry.description)
            ws.cell(row=row, column=4, value=float(entry.debit))
            ws.cell(row=row, column=5, value=float(entry.credit))
            ws.cell(row=row, column=6, value=float(entry.balance))
    else:
        payments = Payment.objects.filter(status__in=['Paid', 'Partial'], payment_date__month=month, payment_date__year=year).select_related('tenant', 'stall', 'collected_by')
        headers = ['Receipt#', 'Date', 'Tenant', 'Stall', 'Amount Paid', 'Method', 'Collected By', 'Status']
        style_header(headers)
        for row, payment in enumerate(payments, 2):
            ws.cell(row=row, column=1, value=payment.receipt_number)
            ws.cell(row=row, column=2, value=payment.payment_date.isoformat())
            ws.cell(row=row, column=3, value=payment.tenant.full_name)
            ws.cell(row=row, column=4, value=payment.stall.stall_number)
            ws.cell(row=row, column=5, value=float(payment.amount_paid))
            ws.cell(row=row, column=6, value=payment.get_payment_method_display())
            ws.cell(row=row, column=7, value=payment.collected_by.get_full_name() if payment.collected_by else '')
            ws.cell(row=row, column=8, value=payment.get_status_display())

    for column in ws.columns:
        max_length = 0
        col_letter = column[0].column_letter
        for cell in column:
            if cell.value:
                max_length = max(max_length, len(str(cell.value)))
        ws.column_dimensions[col_letter].width = max_length + 3

    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = f'attachment; filename="{report_type}_report_{date.today()}.xlsx"'
    wb.save(response)
    return response


def _allocate_payment_rent_penalty(payment):
    """Split a Payment's amount_paid into (rent_portion, penalty_portion).

    Guarantees ``rent_portion + penalty_portion == amount_paid`` rounded to 2dp.
    """
    two_dp = Decimal('0.01')
    amount_paid = Decimal(payment.amount_paid or 0).quantize(two_dp, rounding=ROUND_HALF_UP)
    if amount_paid <= 0:
        return Decimal('0.00'), Decimal('0.00')

    billing = payment.billing if payment.billing_id else None
    ref_rental = Decimal(
        payment.rental_amount
        if payment.rental_amount is not None and payment.rental_amount > 0
        else (billing.rental_amount if billing else 0)
        or 0
    )
    ref_penalty = Decimal(
        payment.penalty_amount
        if payment.penalty_amount is not None and payment.penalty_amount > 0
        else (billing.penalty_amount if billing else 0)
        or 0
    )
    ref_total = ref_rental + ref_penalty

    if ref_penalty <= 0 or ref_total <= 0:
        return amount_paid, Decimal('0.00')

    if amount_paid >= ref_total:
        penalty_portion = ref_penalty.quantize(two_dp, rounding=ROUND_HALF_UP)
        if penalty_portion > amount_paid:
            penalty_portion = amount_paid
        rent_portion = (amount_paid - penalty_portion).quantize(two_dp, rounding=ROUND_HALF_UP)
        return rent_portion, penalty_portion

    penalty_portion = (amount_paid * ref_penalty / ref_total).quantize(two_dp, rounding=ROUND_HALF_UP)
    if penalty_portion < Decimal('0.00'):
        penalty_portion = Decimal('0.00')
    elif penalty_portion > amount_paid:
        penalty_portion = amount_paid
    rent_portion = (amount_paid - penalty_portion).quantize(two_dp, rounding=ROUND_HALF_UP)
    return rent_portion, penalty_portion


def _build_remittance_context(request):
    """Shared context builder for End-of-Day Collector Remittance / AF 51 Abstract."""
    raw_date = (request.GET.get('date') or '').strip()
    try:
        remittance_date = date.fromisoformat(raw_date) if raw_date else date.today()
    except ValueError:
        remittance_date = date.today()

    collector_locked = is_collector(request.user)
    selected_collector = None
    collector_id = ''

    collectors = User.objects.filter(
        Q(profile__role__in=['collector', 'cashier', 'admin', 'treasurer', 'supervisor'])
        | Q(collected_payments__isnull=False)
    ).distinct().order_by('first_name', 'last_name', 'username')

    payments = (
        Payment.objects.filter(
            status__in=['Paid', 'Partial'],
            payment_date=remittance_date,
        )
        .select_related('tenant', 'stall', 'stall__section', 'billing', 'collected_by')
        .order_by('created_at', 'id')
    )

    if collector_locked:
        selected_collector = request.user
        collector_id = str(request.user.pk)
        payments = payments.filter(collected_by=request.user)
    else:
        raw_collector = (request.GET.get('collector') or '').strip()
        collector_pk = _parse_optional_int(raw_collector, min_val=1)
        if collector_pk is not None:
            selected_collector = User.objects.filter(pk=collector_pk).first()
            if selected_collector:
                collector_id = str(selected_collector.pk)
                payments = payments.filter(collected_by=selected_collector)

    rows = []
    total_rent = Decimal('0.00')
    total_penalty = Decimal('0.00')
    grand_total = Decimal('0.00')
    method_totals = {}
    method_order = [choice[0] for choice in Payment.PAYMENT_METHOD_CHOICES]

    for payment in payments:
        or_number = (payment.official_receipt_no or '').strip() or payment.receipt_number
        rent_portion, penalty_portion = _allocate_payment_rent_penalty(payment)
        amount_paid = (rent_portion + penalty_portion).quantize(Decimal('0.01'))

        total_rent += rent_portion
        total_penalty += penalty_portion
        grand_total += amount_paid

        method_key = payment.payment_method or 'Cash'
        method_label = payment.get_payment_method_display() if hasattr(payment, 'get_payment_method_display') else method_key
        if method_key not in method_totals:
            method_totals[method_key] = {
                'key': method_key,
                'label': method_label,
                'count': 0,
                'rent_total': Decimal('0.00'),
                'penalty_total': Decimal('0.00'),
                'amount_total': Decimal('0.00'),
            }
        method_totals[method_key]['count'] += 1
        method_totals[method_key]['rent_total'] += rent_portion
        method_totals[method_key]['penalty_total'] += penalty_portion
        method_totals[method_key]['amount_total'] += amount_paid

        period_label = f'{calendar.month_abbr[payment.billing_month]} {payment.billing_year}' if 1 <= (payment.billing_month or 0) <= 12 else f'{payment.billing_month}/{payment.billing_year}'

        rows.append({
            'payment': payment,
            'or_number': or_number,
            'period_label': period_label,
            'rent_portion': rent_portion,
            'penalty_portion': penalty_portion,
            'amount_paid': amount_paid,
        })

    # Order payment method breakdown predictably
    ordered_methods = []
    for key in method_order:
        if key in method_totals:
            ordered_methods.append(method_totals[key])
    for key, item in method_totals.items():
        if key not in method_order:
            ordered_methods.append(item)

    or_series_start = rows[0]['or_number'] if rows else None
    or_series_end = rows[-1]['or_number'] if rows else None
    if not rows:
        or_series_display = '—'
    elif or_series_start == or_series_end:
        or_series_display = or_series_start
    else:
        or_series_display = f'{or_series_start} — {or_series_end}'

    return {
        'remittance_date': remittance_date,
        'remittance_date_iso': remittance_date.isoformat(),
        'collector_locked': collector_locked,
        'collectors': collectors,
        'selected_collector': selected_collector,
        'collector_id': collector_id,
        'rows': rows,
        'transaction_count': len(rows),
        'or_series_start': or_series_start,
        'or_series_end': or_series_end,
        'or_series_display': or_series_display,
        'total_rent': total_rent,
        'total_penalty': total_penalty,
        'grand_total': grand_total,
        'payment_method_breakdown': ordered_methods,
        'now': timezone.localtime(timezone.now()),
        'report_type': 'Daily Collector Remittance / Abstract of Collection (AF 51)',
    }


@staff_required
def report_remittance(request):
    context = _build_remittance_context(request)
    return render(request, 'reports/remittance.html', context)


@staff_required
def report_remittance_print(request):
    context = _build_remittance_context(request)
    return render(request, 'reports/print_remittance.html', context)
