import calendar
from core.ledger_statement import billing_arrears_summary
from collections import OrderedDict
from decimal import Decimal

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from core.permissions import (
    management_required, management_or_tenant_required, admin_required,
    get_user_role, collector_required,
)
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q, Sum
from django.db import transaction
from datetime import date, datetime

from core.models import Billing, Tenant, Stall, RentalContract, Payment, TenantLedger, AuditLog, SystemSetting
from core.forms import BillingForm, QuickCollectForm
from core.helpers import (
    ensure_current_month_billings, ensure_initial_billing, render_to_pdf_response,
    record_payment, maybe_apply_overdue_penalties, receipt_print_url,
    generate_receipt_number, refresh_tenant_accounts, evaluate_contract_expirations,
)


def is_htmx(request):
    return getattr(request, 'htmx', None) or request.headers.get('HX-Request') == 'true'


def compute_penalty(contract, billing_month, billing_year, due_date):
    from datetime import timedelta
    settings = SystemSetting.objects.first()
    if not settings:
        return 0
    penalty_settings = contract.penalty_settings.filter(is_active=True).first()
    if penalty_settings:
        p_type = penalty_settings.penalty_type
        p_value = penalty_settings.penalty_value
        grace = penalty_settings.grace_period
    else:
        p_type = settings.penalty_type
        p_value = settings.penalty_value
        grace = settings.grace_period
    today = date.today()
    # Honor grace period: penalty only after due_date + grace days
    if today <= due_date + timedelta(days=grace or 0):
        return 0
    if p_type == 'fixed':
        return p_value
    elif p_type == 'percentage':
        return contract.monthly_rent * (p_value / 100)
    return 0


def safe_due_date(year, month, due_day):
    """Create due date safely handling 28/29/30/31 edge — use last day of month if due_day exceeds month length."""
    import calendar
    _, last_day = calendar.monthrange(int(year), int(month))
    safe_day = min(int(due_day), last_day)
    return date(int(year), int(month), safe_day)


@login_required
def billing_list(request):
    # Auto-ensure current month billings for collectors/cashiers — seamless workflow: new contracts immediately billable
    try:
        if get_user_role(request.user) in {'admin', 'collector', 'cashier', 'supervisor', 'treasurer'} or request.user.is_superuser:
            ensure_current_month_billings()
            maybe_apply_overdue_penalties()
            evaluate_contract_expirations()
    except Exception:
        pass

    from core.helpers import sync_tenant_billing_ledger
    tenants_to_sync = Tenant.objects.filter(billings__isnull=False).distinct()
    if get_user_role(request.user) == 'tenant':
        tenants_to_sync = tenants_to_sync.filter(user=request.user)
    for tenant in tenants_to_sync:
        refresh_tenant_accounts(tenant)

    billings = Billing.objects.select_related(
        'tenant', 'stall', 'contract'
    ).all()

    # Tenant isolation: show only own billings
    if get_user_role(request.user) == 'tenant':
        billings = billings.filter(tenant__user=request.user)

    month_filter = request.GET.get('month')
    year_filter = request.GET.get('year')
    tenant_filter = request.GET.get('tenant')
    status_filter = request.GET.get('status')
    search_query = request.GET.get('search') or request.GET.get('q') or ''
    search_query = search_query.strip()

    if month_filter:
        billings = billings.filter(billing_month=month_filter)
    if year_filter:
        billings = billings.filter(billing_year=year_filter)
    if tenant_filter:
        billings = billings.filter(tenant_id=tenant_filter)
    if status_filter:
        billings = billings.filter(status=status_filter)
    if search_query:
        billings = billings.filter(
            Q(tenant__full_name__icontains=search_query) |
            Q(tenant__tenant_id__icontains=search_query) |
            Q(tenant__business_name__icontains=search_query) |
            Q(stall__stall_number__icontains=search_query) |
            Q(stall__section__name__icontains=search_query) |
            Q(contract__id__icontains=search_query)
        )

    # Keep tenant groups stable and show the newest bill first within each group.
    billings = billings.order_by(
        'tenant__full_name', '-billing_year', '-billing_month', '-created_at', '-id'
    )

    totals = billings.aggregate(
        due=Sum('total_due'),
        paid=Sum('amount_paid'),
        balance=Sum('balance'),
    )
    total_due = totals['due'] or 0
    total_paid = totals['paid'] or 0
    total_balance = totals['balance'] or 0

    # Collapse to one visual group per tenant so a tenant with N outstanding
    # months appears as a single card in the list instead of N rows.
    groups: "OrderedDict[int, dict]" = OrderedDict()
    penalty_defaults = SystemSetting.objects.first()
    from core.helpers import describe_billing_penalty
    for b in billings:
        b.month_label = f'{calendar.month_name[b.billing_month]} {b.billing_year}'
        b.penalty_display = describe_billing_penalty(b, settings=penalty_defaults)
        key = b.tenant_id
        g = groups.get(key)
        if g is None:
            g = {
                'tenant': b.tenant,
                'stalls': [],
                'billings': [],
                'total_rent': Decimal('0.00'),
                'total_penalty': Decimal('0.00'),
                'total_due': Decimal('0.00'),
                'total_paid': Decimal('0.00'),
                'total_balance': Decimal('0.00'),
                'unpaid_count': 0,
                'oldest_period': None,
                'newest_period': None,
            }
            groups[key] = g
        g['billings'].append(b)
        g['total_rent'] += Decimal(str(b.rental_amount))
        g['total_penalty'] += Decimal(str(b.penalty_amount))
        g['total_due'] += Decimal(str(b.total_due))
        g['total_paid'] += Decimal(str(b.amount_paid))
        g['total_balance'] += Decimal(str(b.balance))
        if b.balance and b.balance > 0:
            g['unpaid_count'] += 1
        if b.stall.stall_number not in g['stalls']:
            g['stalls'].append(b.stall.stall_number)
        period = (b.billing_year, b.billing_month)
        if g['oldest_period'] is None or period < g['oldest_period']:
            g['oldest_period'] = period
        if g['newest_period'] is None or period > g['newest_period']:
            g['newest_period'] = period

    paginator = Paginator(list(groups.values()), 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'page_obj': page_obj,
        'month_filter': month_filter,
        'year_filter': year_filter,
        'tenant_filter': tenant_filter,
        'status_filter': status_filter,
        'search_query': search_query,
        'total_due': total_due,
        'total_paid': total_paid,
        'total_balance': total_balance,
        'tenant_count': len(groups),
        'pagination_target': 'billing-table-wrapper',
    }
    if is_htmx(request):
        return render(request, 'billing/_table.html', context)
    return render(request, 'billing/list.html', context)


@management_required
def billing_generate(request):
    if request.method == 'POST':
        tenant_id = request.POST.get('tenant')
        contract_id = request.POST.get('contract')
        billing_month = request.POST.get('billing_month')
        billing_year = request.POST.get('billing_year')

        contract = get_object_or_404(RentalContract, pk=contract_id)
        stall = contract.stall
        tenant = contract.tenant

        existing = Billing.objects.filter(
            tenant=tenant, stall=stall,
            billing_month=billing_month, billing_year=billing_year
        ).first()
        if existing:
            messages.warning(request, f'Billing already exists for {tenant.full_name} - {stall.stall_number} ({billing_month}/{billing_year}).')
            return redirect('billing_list')

        due_day = contract.due_day
        due_date = safe_due_date(billing_year, billing_month, due_day)
        raw_custom_amount = (request.POST.get('custom_amount') or '').strip()
        if raw_custom_amount:
            try:
                rental_amount = Decimal(raw_custom_amount).quantize(Decimal('0.01'))
            except Exception:
                messages.error(request, 'Invalid custom billing amount.')
                return redirect('billing_generate')
            if rental_amount <= 0:
                messages.error(request, 'Billing amount must be greater than zero.')
                return redirect('billing_generate')
        else:
            rental_amount = contract.monthly_rent
        penalty_amount = compute_penalty(contract, billing_month, billing_year, due_date)
        total_due = rental_amount + penalty_amount

        billing = Billing.objects.create(
            tenant=tenant,
            stall=stall,
            contract=contract,
            billing_month=billing_month,
            billing_year=billing_year,
            rental_amount=rental_amount,
            penalty_amount=penalty_amount,
            total_due=total_due,
            amount_paid=0,
            balance=total_due,
            due_date=due_date,
            status='Unpaid',
        )

        TenantLedger.objects.create(
            tenant=tenant,
            billing=billing,
            transaction_date=due_date,
            description=f'Rental billing for {billing_month}/{billing_year} - {stall.stall_number}',
            debit=total_due,
            credit=0,
            balance=total_due,
        )

        AuditLog.objects.create(
            user=request.user,
            action='GENERATE',
            module='Billing',
            description=f'Generated billing for {tenant.full_name} - {stall.stall_number} ({billing_month}/{billing_year})',
            ip_address=request.META.get('REMOTE_ADDR'),
        )

        messages.success(request, f'Billing generated for {tenant.full_name}. Total due: {total_due}')
        return redirect('billing_list')

    tenants = Tenant.objects.filter(status='Active')
    contracts = RentalContract.objects.filter(status='Active').select_related('tenant', 'stall')
    now = date.today()
    context = {
        'tenants': tenants,
        'contracts': contracts,
        'current_month': now.month,
        'current_year': now.year,
    }
    return render(request, 'billing/generate.html', context)


@management_required
def billing_generate_all(request):
    if request.method == 'POST':
        now = date.today()
        billing_month = request.POST.get('billing_month', now.month)
        billing_year = request.POST.get('billing_year', now.year)

        active_contracts = RentalContract.objects.filter(status='Active').select_related('tenant', 'stall')
        count = 0
        for contract in active_contracts:
            existing = Billing.objects.filter(
                tenant=contract.tenant, stall=contract.stall,
                billing_month=billing_month, billing_year=billing_year
            ).exists()
            if existing:
                continue

            due_day = contract.due_day
            due_date = safe_due_date(billing_year, billing_month, due_day)
            rental_amount = contract.monthly_rent
            penalty_amount = compute_penalty(contract, billing_month, billing_year, due_date)
            total_due = rental_amount + penalty_amount

            billing = Billing.objects.create(
                tenant=contract.tenant,
                stall=contract.stall,
                contract=contract,
                billing_month=billing_month,
                billing_year=billing_year,
                rental_amount=rental_amount,
                penalty_amount=penalty_amount,
                total_due=total_due,
                amount_paid=0,
                balance=total_due,
                due_date=due_date,
                status='Unpaid',
            )

            TenantLedger.objects.create(
                tenant=contract.tenant,
                billing=billing,
                transaction_date=due_date,
                description=f'Rental billing for {billing_month}/{billing_year} - {contract.stall.stall_number}',
                debit=total_due,
                credit=0,
                balance=total_due,
            )
            count += 1

        AuditLog.objects.create(
            user=request.user,
            action='GENERATE_ALL',
            module='Billing',
            description=f'Generated {count} billings for {billing_month}/{billing_year}',
            ip_address=request.META.get('REMOTE_ADDR'),
        )

        messages.success(request, f'Generated {count} billings for {billing_month}/{billing_year}.')
        return redirect('billing_list')

    now = date.today()
    context = {
        'current_month': now.month,
        'current_year': now.year,
    }
    return render(request, 'billing/generate_all.html', context)


@login_required
def billing_view(request, pk):
    billing = get_object_or_404(
        Billing.objects.select_related('tenant', 'stall', 'stall__section', 'contract'),
        pk=pk
    )
    if get_user_role(request.user) == 'tenant' and billing.tenant.user != request.user:
        messages.error(request, 'You can only view your own billing.')
        return redirect('dashboard')
    from core.ledger_statement import ensure_ledger_current_month
    ensure_ledger_current_month(billing.tenant)
    evaluate_contract_expirations(contract=billing.contract)
    billing.refresh_from_db()
    payments = Payment.objects.filter(billing=billing).order_by('-payment_date', '-created_at', '-id')
    context = {
        'billing': billing,
        **billing_arrears_summary(billing),
        'payments': payments,
    }
    return render(request, 'billing/view.html', context)


@management_required
def billing_add_modal(request):
    if request.method == 'POST':
        form = BillingForm(request.POST)
        if form.is_valid():
            billing = form.save()
            TenantLedger.objects.create(
                tenant=billing.tenant,
                billing=billing,
                transaction_date=billing.due_date,
                description=f'Billing for {billing.billing_month}/{billing.billing_year} - {billing.stall.stall_number}',
                debit=billing.total_due,
                credit=0,
                balance=billing.total_due,
            )
            AuditLog.objects.create(
                user=request.user,
                action='CREATE',
                module='Billing',
                description=f'Created billing for {billing.tenant.full_name} (modal)',
                ip_address=request.META.get('REMOTE_ADDR'),
            )
            if is_htmx(request):
                from django.http import HttpResponse
                return HttpResponse('''<script>
                    closeModal();
                    showToast('Billing created.', 'success');
                    setTimeout(function() { location.reload(); }, 500);
                </script>''')
            messages.success(request, 'Billing created.')
            return redirect('billing_list')
        if is_htmx(request):
            return render(request, 'billing/_modal_form.html', {'form': form, 'is_add': True})
    else:
        form = BillingForm()
    return render(request, 'billing/_modal_form.html', {'form': form, 'is_add': True})


@management_required
@transaction.atomic
def billing_edit_modal(request, pk):
    billing = get_object_or_404(Billing, pk=pk)
    if request.method == 'POST':
        form = BillingForm(request.POST, instance=billing)
        if form.is_valid():
            billing = form.save()
            from core.helpers import sync_tenant_billing_ledger
            sync_tenant_billing_ledger(billing.tenant)
            AuditLog.objects.create(
                user=request.user,
                action='UPDATE',
                module='Billing',
                description=f'Updated billing for {billing.tenant.full_name} (modal)',
                ip_address=request.META.get('REMOTE_ADDR'),
            )
            if is_htmx(request):
                from django.http import HttpResponse
                resp = HttpResponse('''<script>
                    closeModal();
                    showToast('Billing updated.', 'success');
                    setTimeout(function() { location.reload(); }, 500);
                </script>''')
                return resp
            messages.success(request, 'Billing updated.')
            return redirect('billing_list')
        if is_htmx(request):
            return render(request, 'billing/_modal_form.html', {'form': form, 'is_add': False, 'billing': billing})
    else:
        form = BillingForm(instance=billing)
    return render(request, 'billing/_modal_form.html', {'form': form, 'is_add': False, 'billing': billing})


def _earlier_outstanding_billings(tenant, target_billing):
    """Return unpaid/overdue billings strictly older than ``target_billing``."""
    return list(
        Billing.objects.filter(tenant=tenant, balance__gt=0)
        .exclude(status='Paid')
        .filter(
            Q(billing_year__lt=target_billing.billing_year)
            | Q(billing_year=target_billing.billing_year, billing_month__lt=target_billing.billing_month)
        )
        .order_by('billing_year', 'billing_month', 'id')
    )


@collector_required
@transaction.atomic
def billing_collect(request, pk):
    """
    Simplified collector workflow: billing is already present (auto-generated on contract).
    Collector only enters Amount and confirms Paid. System handles Payment + Ledger + Billing update.
    """
    billing = get_object_or_404(Billing.objects.select_related('tenant', 'stall', 'stall__section', 'contract'), pk=pk)
    refresh_tenant_accounts(billing.tenant)
    billing.refresh_from_db()
    # Already paid? Show info
    if billing.status == 'Paid' and billing.balance == 0:
        if is_htmx(request):
            from django.http import HttpResponse
            return HttpResponse('''<script>showToast('This billing is already fully paid.', 'info'); closeModal();</script>''')
        messages.info(request, 'This billing is already fully paid.')
        return redirect('billing_list')

    earlier_unpaid = _earlier_outstanding_billings(billing.tenant, billing)
    from core.forms import QuickCollectForm
    if request.method == 'POST':
        form = QuickCollectForm(request.POST, billing=billing)
        if earlier_unpaid:
            periods = ', '.join(f'{b.billing_month:02d}/{b.billing_year}' for b in earlier_unpaid)
            err_msg = (
                f'Arrears-first rule: settle earlier unpaid/overdue period(s) ({periods}) '
                f'before collecting {billing.billing_month:02d}/{billing.billing_year}.'
            )
            if is_htmx(request):
                form.add_error(None, err_msg)
                return render(
                    request,
                    'billing/_collect_modal.html',
                    {'form': form, 'billing': billing, 'earlier_unpaid': earlier_unpaid},
                )
            messages.error(request, err_msg)
            return redirect('billing_tenant_collect', tenant_pk=billing.tenant_id)
        if form.is_valid():
            amount = form.cleaned_data['amount_paid']
            # The amount alone decides the outcome: less than the balance is a
            # partial payment, the balance (or the 0.01 tolerance) settles it.
            if amount > billing.balance:
                amount = billing.balance

            # Single source of truth for Payment + Billing totals + Ledger credit.
            payment = record_payment(
                tenant=billing.tenant,
                billing=billing,
                amount=amount,
                payment_date=form.cleaned_data['payment_date'],
                payment_method=form.cleaned_data['payment_method'],
                collected_by=request.user,
                remarks=form.cleaned_data.get('remarks', ''),
            )
            billing = payment.billing
            amount = payment.amount_paid
            receipt_number = payment.receipt_number

            if billing.balance > 0:
                outcome = f'Partial payment — ₱{billing.balance:.2f} remaining'
            else:
                outcome = 'Paid in full'

            AuditLog.objects.create(
                user=request.user,
                action='COLLECT',
                module='Billing',
                description=f'Collected ₱{amount} ({outcome}) for {billing.tenant.full_name} - {billing.stall.stall_number} {billing.billing_month:02d}/{billing.billing_year} (Receipt {receipt_number})',
                ip_address=request.META.get('REMOTE_ADDR'),
            )

            # A collection is not finished until the receipt can be printed, so
            # both entry points end on the auto-printing receipt page.
            if is_htmx(request):
                from django.http import HttpResponse
                return HttpResponse(f'''<script>
                    closeModal();
                    location.href = '{receipt_print_url(payment, back="billing")}';
                </script>''')
            messages.success(
                request,
                f'Collected ₱{amount:.2f} for {billing.tenant.full_name}. {outcome}. '
                f'Receipt: {receipt_number}'
            )
            return redirect(receipt_print_url(payment, back='billing'))
        else:
            if is_htmx(request):
                return render(request, 'billing/_collect_modal.html', {'form': form, 'billing': billing, 'earlier_unpaid': earlier_unpaid})
    else:
        from core.forms import QuickCollectForm
        form = QuickCollectForm(billing=billing)

    return render(request, 'billing/_collect_modal.html', {'form': form, 'billing': billing, 'earlier_unpaid': earlier_unpaid})


@collector_required
def billing_quick_pay(request, pk):
    """Alias for billing_collect to support legacy links."""
    return billing_collect(request, pk)


def _tenant_outstanding_qs(tenant):
    """Every billing for ``tenant`` that still carries a balance, oldest first.

    Includes Paid months so the collector sees the full contract history; the
    template marks which rows are open.
    """
    return (
        Billing.objects.filter(tenant=tenant)
        .select_related('stall', 'stall__section', 'contract')
        .order_by('billing_year', 'billing_month', 'stall__stall_number', 'id')
    )


@collector_required
@transaction.atomic
def billing_tenant_collect(request, tenant_pk):
    """Grouped collection workspace for one tenant.

    Lists every billing month (past and current) tied to the tenant's
    contracts, oldest first, so the collector can review the complete picture
    before tapping Collect. Supports both:
    - Checkbox selection (`collection_mode='selected'`): settle ticked months in full.
    - Arrears-First FIFO (`collection_mode='fifo'`): enter `amount_tendered` and
      allocate strictly oldest unpaid/overdue month first (full settlement on older
      months, partial on the next month), computing `change_due` if cash exceeds
      total outstanding.
    """
    tenant = get_object_or_404(Tenant, pk=tenant_pk)

    # Backfill months that were never generated for this tenant's contracts —
    # idempotent, safe to call on every page load. Covers ending months inside
    # a contract window so nothing is silently skipped.
    try:
        for contract in tenant.contracts.select_related('tenant', 'stall'):
            ensure_initial_billing(contract)
    except Exception:
        pass

    refresh_tenant_accounts(tenant)
    for contract in tenant.contracts.filter(status__in=['Active', 'Pending Settlement', 'For Renewal']):
        evaluate_contract_expirations(contract=contract)
    billings = list(_tenant_outstanding_qs(tenant))
    outstanding = [b for b in billings if b.balance and b.balance > 0 and b.status != 'Paid']
    today = date.today()
    overdue_count = sum(
        1 for b in outstanding
        if b.status == 'Overdue' or (b.due_date and b.due_date < today)
    )
    total_rent = sum((Decimal(str(b.rental_amount or 0)) for b in billings), Decimal('0.00'))
    total_penalty = sum((Decimal(str(b.penalty_amount or 0)) for b in billings), Decimal('0.00'))
    total_due = sum((Decimal(str(b.total_due or 0)) for b in billings), Decimal('0.00'))
    total_paid = sum((Decimal(str(b.amount_paid or 0)) for b in billings), Decimal('0.00'))
    total_outstanding = sum((Decimal(str(b.balance)) for b in outstanding), Decimal('0.00'))

    if request.method == 'POST':
        collection_mode = (request.POST.get('collection_mode') or 'selected').strip().lower()

        raw_date = (request.POST.get('payment_date') or '').strip()
        try:
            pay_date = datetime.strptime(raw_date, '%Y-%m-%d').date() if raw_date else today
        except ValueError:
            messages.error(request, 'Invalid payment date.')
            return redirect('billing_tenant_collect', tenant_pk=tenant.pk)

        if pay_date > today:
            messages.error(request, 'Payment date cannot be in the future (advance payment dates are not allowed).')
            return redirect('billing_tenant_collect', tenant_pk=tenant.pk)

        payment_method = request.POST.get('payment_method') or 'Cash'
        if payment_method not in dict(Payment.PAYMENT_METHOD_CHOICES):
            payment_method = 'Cash'
        remarks = (request.POST.get('remarks') or '').strip()

        shared_or = generate_receipt_number()
        created_payments = []
        amount_tendered = None
        change_due = Decimal('0.00')

        if collection_mode == 'fifo':
            raw_tendered = (request.POST.get('amount_tendered') or '').strip()
            try:
                amount_tendered = Decimal(raw_tendered).quantize(Decimal('0.01'))
            except Exception:
                amount_tendered = Decimal('0.00')
            if amount_tendered <= 0:
                messages.error(request, 'Enter a cash tendered amount greater than zero.')
                return redirect('billing_tenant_collect', tenant_pk=tenant.pk)

            # Lock all unpaid/partial/overdue billings strictly oldest-first (FIFO).
            ordered = list(
                Billing.objects.select_for_update()
                .filter(tenant=tenant, balance__gt=0)
                .exclude(status='Paid')
                .order_by('billing_year', 'billing_month', 'id')
            )
            # Validate the complete allocation before creating any receipts.
            from core.helpers import validate_penalty_full_payment
            from django.core.exceptions import ValidationError
            cash_to_check = amount_tendered
            for bill in ordered:
                if cash_to_check <= 0:
                    break
                allocation = min(cash_to_check, Decimal(bill.balance))
                try:
                    validate_penalty_full_payment(bill, allocation)
                except ValidationError as error:
                    messages.error(request, f'{bill.billing_month:02d}/{bill.billing_year}: {error.messages[0]} No payments were recorded. Choose months to settle in full.')
                    return redirect('billing_tenant_collect', tenant_pk=tenant.pk)
                cash_to_check -= allocation
            remaining_cash = amount_tendered
            for billing in ordered:
                if remaining_cash <= 0:
                    break
                bill_balance = Decimal(str(billing.balance or 0)).quantize(Decimal('0.01'))
                if bill_balance <= 0 or billing.status == 'Paid':
                    continue
                apply_amount = min(remaining_cash, bill_balance).quantize(Decimal('0.01'))
                payment = record_payment(
                    tenant=tenant,
                    billing=billing,
                    amount=apply_amount,
                    payment_date=pay_date,
                    payment_method=payment_method,
                    collected_by=request.user,
                    remarks=remarks,
                    official_receipt_no=shared_or,
                )
                created_payments.append(payment)
                remaining_cash = (remaining_cash - apply_amount).quantize(Decimal('0.01'))

            if not created_payments:
                messages.info(request, 'Nothing to collect — all billing months are already settled.')
                return redirect('billing_tenant_collect', tenant_pk=tenant.pk)

            total_collected = sum((p.amount_paid for p in created_payments), Decimal('0.00'))
            change_due = max(Decimal('0.00'), (amount_tendered - total_collected).quantize(Decimal('0.01')))
        else:
            selected_ids = {int(x) for x in request.POST.getlist('billing_ids') if x.isdigit()}
            if not selected_ids:
                messages.error(request, 'Select at least one billing month to collect.')
                return redirect('billing_tenant_collect', tenant_pk=tenant.pk)

            # Re-query with select_for_update inside the transaction so concurrent
            # collectors cannot settle the same month twice while this page loads.
            all_outstanding = list(
                Billing.objects.select_for_update()
                .filter(tenant=tenant, balance__gt=0)
                .exclude(status='Paid')
                .order_by('billing_year', 'billing_month', 'id')
            )
            billings_map = {
                b.pk: b
                for b in all_outstanding
                if b.pk in selected_ids
            }
            # Always settle oldest first so partials line up with the contract.
            ordered = sorted(billings_map.values(), key=lambda b: (b.billing_year, b.billing_month, b.id))

            if ordered:
                latest_selected_period = max((b.billing_year, b.billing_month) for b in ordered)
                skipped = [
                    b for b in all_outstanding
                    if b.pk not in selected_ids and (b.billing_year, b.billing_month) < latest_selected_period
                ]
                if skipped:
                    skipped_periods = ', '.join(
                        f'{b.billing_month:02d}/{b.billing_year}' for b in skipped
                    )
                    messages.error(
                        request,
                        f'Arrears-first rule: cannot skip earlier unpaid/overdue period(s) ({skipped_periods}). '
                        f'Please select and settle earlier overdue balances first.',
                    )
                    return redirect('billing_tenant_collect', tenant_pk=tenant.pk)

            for billing in ordered:
                if billing.status == 'Paid' or Decimal(str(billing.balance)) <= 0:
                    continue
                amount = Decimal(str(billing.balance))
                payment = record_payment(
                    tenant=tenant,
                    billing=billing,
                    amount=amount,
                    payment_date=pay_date,
                    payment_method=payment_method,
                    collected_by=request.user,
                    remarks=remarks,
                    official_receipt_no=shared_or,
                )
                created_payments.append(payment)

            if not created_payments:
                messages.info(request, 'Nothing to collect — the selected months are already settled.')
                return redirect('billing_tenant_collect', tenant_pk=tenant.pk)

            total_collected = sum((p.amount_paid for p in created_payments), Decimal('0.00'))

        periods = ', '.join(
            f'{p.billing_month:02d}/{p.billing_year}' for p in created_payments
        )
        audit_action = 'COLLECT_FIFO' if collection_mode == 'fifo' else 'COLLECT_BATCH'
        change_note = f' (tendered ₱{amount_tendered:.2f}, change ₱{change_due:.2f})' if amount_tendered is not None else ''
        AuditLog.objects.create(
            user=request.user,
            action=audit_action,
            module='Billing',
            description=(
                f'Batch collected {len(created_payments)} month(s) [{periods}] '
                f'for {tenant.full_name} — ₱{total_collected}{change_note} '
                f'under consolidated OR {shared_or}'
            ),
            ip_address=request.META.get('REMOTE_ADDR'),
        )
        if amount_tendered is not None and change_due > 0:
            messages.success(
                request,
                f'Collected {len(created_payments)} month(s) totalling ₱{total_collected:.2f} '
                f'(Tendered ₱{amount_tendered:.2f} • Change due: ₱{change_due:.2f}) '
                f'under OR {shared_or}.',
            )
        else:
            messages.success(
                request,
                f'Collected {len(created_payments)} month(s) totalling ₱{total_collected:.2f} '
                f'under OR {shared_or}.',
            )
        # Stash the batch so the printable page renders every month as one
        # line item on a single consolidated receipt.
        from core.views.payments import BATCH_RECEIPT_SESSION_KEY
        request.session[BATCH_RECEIPT_SESSION_KEY] = [p.pk for p in created_payments]
        if len(created_payments) == 1:
            # Single-month batch: keep the classic one-receipt flow.
            return redirect(receipt_print_url(created_payments[0], back='billing'))
        from django.urls import reverse
        return redirect(f"{reverse('payment_batch_receipt')}?auto=1&back=billing")

    earliest_period = (
        (outstanding[0].billing_year, outstanding[0].billing_month)
        if outstanding else None
    )
    context = {
        'tenant': tenant,
        'billings': billings,
        'outstanding': outstanding,
        'earliest_period': earliest_period,
        'overdue_count': overdue_count,
        'total_rent': total_rent,
        'total_penalty': total_penalty,
        'total_due': total_due,
        'total_paid': total_paid,
        'total_outstanding': total_outstanding,
        'today': today,
        'payment_methods': Payment.PAYMENT_METHOD_CHOICES,
    }
    return render(request, 'billing/collect_grouped.html', context)


@management_or_tenant_required
def billing_list_print(request):
    try:
        if get_user_role(request.user) in {'admin', 'collector', 'cashier', 'supervisor', 'treasurer'} or request.user.is_superuser:
            ensure_current_month_billings()
            maybe_apply_overdue_penalties()
            evaluate_contract_expirations()
    except Exception:
        pass
    billings = Billing.objects.select_related('tenant', 'stall', 'contract').all().order_by('-billing_year', '-billing_month', '-created_at', '-id')
    if get_user_role(request.user) == 'tenant':
        billings = billings.filter(tenant__user=request.user)
    month_filter = request.GET.get('month')
    year_filter = request.GET.get('year')
    tenant_filter = request.GET.get('tenant')
    status_filter = request.GET.get('status')
    search_query = (request.GET.get('search') or '').strip()
    if month_filter:
        billings = billings.filter(billing_month=month_filter)
    if year_filter:
        billings = billings.filter(billing_year=year_filter)
    if tenant_filter:
        billings = billings.filter(tenant_id=tenant_filter)
    if status_filter:
        billings = billings.filter(status=status_filter)
    if search_query:
        billings = billings.filter(
            Q(tenant__full_name__icontains=search_query) |
            Q(tenant__tenant_id__icontains=search_query) |
            Q(tenant__business_name__icontains=search_query) |
            Q(stall__stall_number__icontains=search_query) |
            Q(stall__section__name__icontains=search_query)
        )
    from core.models import SystemSetting
    context = {
        'billings': billings,
        'month_filter': month_filter,
        'year_filter': year_filter,
        'status_filter': status_filter,
        'search_query': search_query,
        'system_settings': SystemSetting.objects.first(),
        'user': request.user,
        'now': __import__('django.utils.timezone', fromlist=['now']).now(),
    }
    return render(request, 'billing/print_list.html', context)


@management_or_tenant_required
def billing_list_export_pdf(request):
    try:
        if get_user_role(request.user) in {'admin', 'collector', 'cashier', 'supervisor', 'treasurer'} or request.user.is_superuser:
            ensure_current_month_billings()
            maybe_apply_overdue_penalties()
            evaluate_contract_expirations()
    except Exception:
        pass
    billings = Billing.objects.select_related('tenant', 'stall', 'contract').all().order_by('-billing_year', '-billing_month', '-created_at', '-id')
    if get_user_role(request.user) == 'tenant':
        billings = billings.filter(tenant__user=request.user)
    month_filter = request.GET.get('month')
    year_filter = request.GET.get('year')
    tenant_filter = request.GET.get('tenant')
    status_filter = request.GET.get('status')
    search_query = (request.GET.get('search') or '').strip()
    if month_filter:
        billings = billings.filter(billing_month=month_filter)
    if year_filter:
        billings = billings.filter(billing_year=year_filter)
    if tenant_filter:
        billings = billings.filter(tenant_id=tenant_filter)
    if status_filter:
        billings = billings.filter(status=status_filter)
    if search_query:
        billings = billings.filter(
            Q(tenant__full_name__icontains=search_query) |
            Q(tenant__tenant_id__icontains=search_query) |
            Q(tenant__business_name__icontains=search_query) |
            Q(stall__stall_number__icontains=search_query) |
            Q(stall__section__name__icontains=search_query)
        )
    from core.models import SystemSetting
    context = {
        'billings': billings,
        'month_filter': month_filter,
        'year_filter': year_filter,
        'status_filter': status_filter,
        'search_query': search_query,
        'system_settings': SystemSetting.objects.first(),
        'user': request.user,
        'now': __import__('django.utils.timezone', fromlist=['now']).now(),
    }
    filename = f"billing_list_{__import__('datetime').date.today().isoformat()}.pdf"
    return render_to_pdf_response(request, 'billing/print_list.html', context, filename=filename)


@login_required
def billing_view_print(request, pk):
    billing = get_object_or_404(Billing.objects.select_related('tenant', 'stall', 'stall__section', 'contract'), pk=pk)
    if get_user_role(request.user) == 'tenant' and billing.tenant.user != request.user:
        messages.error(request, 'You can only view your own billing.')
        return redirect('dashboard')
    from core.ledger_statement import ensure_ledger_current_month
    ensure_ledger_current_month(billing.tenant)
    evaluate_contract_expirations(contract=billing.contract)
    billing.refresh_from_db()
    payments = Payment.objects.filter(billing=billing).order_by('-payment_date', '-created_at', '-id')
    from core.models import SystemSetting
    context = {
        'billing': billing,
        **billing_arrears_summary(billing),
        'payments': payments,
        'system_settings': SystemSetting.objects.first(),
        'user': request.user,
        'now': __import__('django.utils.timezone', fromlist=['now']).now(),
    }
    return render(request, 'billing/print_view.html', context)


@login_required
def billing_view_export_pdf(request, pk):
    billing = get_object_or_404(Billing.objects.select_related('tenant', 'stall', 'stall__section', 'contract'), pk=pk)
    if get_user_role(request.user) == 'tenant' and billing.tenant.user != request.user:
        messages.error(request, 'You can only view your own billing.')
        return redirect('dashboard')
    from core.ledger_statement import ensure_ledger_current_month
    ensure_ledger_current_month(billing.tenant)
    evaluate_contract_expirations(contract=billing.contract)
    billing.refresh_from_db()
    payments = Payment.objects.filter(billing=billing).order_by('-payment_date', '-created_at', '-id')
    from core.models import SystemSetting
    context = {
        'billing': billing,
        **billing_arrears_summary(billing),
        'payments': payments,
        'system_settings': SystemSetting.objects.first(),
        'user': request.user,
        'now': __import__('django.utils.timezone', fromlist=['now']).now(),
    }
    filename = f"billing_{billing.billing_month:02d}-{billing.billing_year}_{billing.tenant.tenant_id}_{__import__('datetime').date.today().isoformat()}.pdf"
    return render_to_pdf_response(request, 'billing/print_view.html', context, filename=filename)
