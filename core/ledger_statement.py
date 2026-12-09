import calendar
from decimal import Decimal
from types import SimpleNamespace

from django.utils import timezone

from core.models import Billing, Payment

ZERO = Decimal('0.00')


def _unique_remarks(values):
    seen = []
    for val in values:
        text = (val or '').strip()
        if text and text not in seen:
            seen.append(text)
    return '; '.join(seen)


def tenant_statement(tenant, include_not_yet_due=False):
    """Build a statement from charges and valid receipts, never cached ledger balances.

    Charges include the bill's current penalties. Receipts are applied only to
    their own bill; excess cash cannot settle another bill. Stored billing and ledger
    postings are reconciled before building the statement.

    By default, unpaid bills whose due_date has not yet arrived are excluded from
    the ledger so future/not-yet-due months are not shown as unpaid.
    """
    from core.helpers import sync_tenant_billing_ledger
    sync_tenant_billing_ledger(tenant)
    all_bills = list(Billing.objects.filter(tenant=tenant).select_related('stall', 'contract'))
    payments = list(Payment.objects.filter(
        billing__tenant=tenant, status__in=['Paid', 'Partial']
    ).order_by('payment_date', 'created_at', 'id'))
    by_id = {bill.pk: bill for bill in all_bills}
    applied = {bill.pk: ZERO for bill in all_bills}
    receipts = {bill.pk: [] for bill in all_bills}
    excess = ZERO
    for payment in payments:
        bill = by_id[payment.billing_id]
        credit = min(max(payment.amount_paid, ZERO), max(bill.total_due - applied[bill.pk], ZERO))
        applied[bill.pk] += credit
        excess += max(payment.amount_paid - credit, ZERO)
        receipts[bill.pk].append(payment)
    today = timezone.localdate()
    if include_not_yet_due:
        bills = all_bills
    else:
        bills = [
            b for b in all_bills
            if applied[b.pk] > ZERO or b.due_date <= today
        ]
    total_due = sum((b.total_due for b in bills), ZERO)
    total_paid = sum((applied[b.pk] for b in bills), ZERO)
    for bill in bills:
        bill.balance = max(bill.total_due - applied[bill.pk], ZERO)
    entries = []
    for bill in sorted(bills, key=lambda b: (b.billing_year, b.billing_month, b.stall.stall_number), reverse=True):
        payment_remarks = _unique_remarks(p.remarks for p in receipts[bill.pk])
        contract_remarks = (bill.contract.remarks or '').strip() if bill.contract_id else ''
        entry_remarks = payment_remarks or contract_remarks
        entries.append(SimpleNamespace(
            billing=bill,
            month_name=calendar.month_name[bill.billing_month],
            payments=receipts[bill.pk],
            paid=applied[bill.pk],
            balance=bill.balance,
            status=bill.status,
            remarks=entry_remarks,
        ))

    if any(b.status == 'Overdue' for b in bills):
        account_status = 'Overdue'
    elif any(b.status == 'Partial' for b in bills):
        account_status = 'Partial'
    elif any(b.status == 'Unpaid' for b in bills):
        account_status = 'Unpaid'
    elif bills:
        account_status = 'Paid'
    else:
        account_status = 'No Bills'

    latest_payment_remark = next((p.remarks.strip() for p in reversed(payments) if (p.remarks or '').strip()), '')
    contract_remark = next(
        (b.contract.remarks.strip() for b in bills if b.contract_id and (b.contract.remarks or '').strip()),
        '',
    )
    account_remarks = _unique_remarks([
        getattr(tenant, 'notes', ''),
        latest_payment_remark,
        contract_remark if not getattr(tenant, 'notes', '').strip() and not latest_payment_remark else '',
    ])

    current_period = (today.year, today.month)
    current_balance = sum((e.balance for e in entries
                           if (e.billing.billing_year, e.billing.billing_month) == current_period), ZERO)
    carried_balance = sum((e.balance for e in entries
                           if (e.billing.billing_year, e.billing.billing_month) < current_period), ZERO)
    return {
        'entries': entries,
        'current_month_label': f'{calendar.month_name[today.month]} {today.year}',
        'current_month_balance': current_balance,
        'carried_balance': carried_balance,
        'payable_balance': current_balance + carried_balance,
        'total_debits': total_due, 'total_credits': total_paid,
        'running_balance': total_due - total_paid,
        'unapplied_amount': excess,
        'paid_bills': sum(b.balance == ZERO for b in bills),
        'unpaid_bills': sum(b.balance > ZERO for b in bills),
        'account_status': account_status,
        'account_remarks': account_remarks,
    }


def billing_arrears_summary(billing):
    """Show prior unpaid months alongside a bill without posting the debt twice."""
    statement = tenant_statement(billing.tenant, include_not_yet_due=True)
    period = (billing.billing_year, billing.billing_month)
    arrears = [entry for entry in statement['entries']
               if entry.billing.stall_id == billing.stall_id
               and (entry.billing.billing_year, entry.billing.billing_month) < period
               and entry.balance > ZERO]
    current = next((entry.balance for entry in statement['entries']
                    if entry.billing.pk == billing.pk), ZERO)
    carried = sum((entry.balance for entry in arrears), ZERO)
    return {'arrears_entries': arrears, 'arrears_balance': carried,
            'current_month_balance': current, 'combined_balance': current + carried}


def ensure_ledger_current_month(tenant):
    """Create only this tenant's eligible current-month bills, idempotently."""
    from core.helpers import get_or_create_billing, refresh_tenant_accounts
    today = timezone.localdate()
    period = (today.year, today.month)
    for contract in tenant.contracts.filter(status='Active').select_related('tenant', 'stall'):
        if (contract.start_date.year, contract.start_date.month) > period:
            continue
        if contract.end_date and (contract.end_date.year, contract.end_date.month) < period:
            continue
        get_or_create_billing(contract, today.month, today.year)
    refresh_tenant_accounts(tenant, today=today)
