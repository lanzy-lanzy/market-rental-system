# Overdue penalty policy

An unpaid or partially paid monthly bill receives a late penalty after its due date plus the configured grace period. Another penalty is added after each monthly anniversary of that deadline while the bill remains unpaid.

For rent of PHP 1,500 and a 2% monthly penalty:

| Overdue period | Accumulated penalty | Bill total before payments |
| --- | ---: | ---: |
| First | PHP 30 | PHP 1,530 |
| Second | PHP 60 | PHP 1,560 |
| Third | PHP 90 | PHP 1,590 |

The penalty does not compound: a percentage is based on rent, not rent plus earlier penalties. Fixed penalties use the configured fixed amount each period. Contract penalty settings override the system defaults. Grace periods still apply.

For a bill due January 5 with five grace days, the first penalty applies January 11, the second February 11, and the third March 11. Short-month anniversaries use the last valid day of the month.

Partial payments are accepted only on bills without penalties. Once a bill carries a penalty, its full remaining rent plus accumulated penalties must be paid together. Existing historical partial payments remain credited; the remaining penalized balance must be settled in full. Fully settled bills stop accruing penalties. Prior balances and penalties remain attached to their original bills and are included once in carry-forward summaries; tenants can choose which months to settle.

The accrual service catches up missed periods when it runs, posting only the difference between the target accumulated penalty and penalties already charged. Repeated runs for the same period do not duplicate charges. Accrual uses an atomic transaction and billing row locks, and each increase is posted to the tenant ledger and audit log.

Implementation: `core.helpers.apply_overdue_penalties`; scheduled/request-time wrapper: `maybe_apply_overdue_penalties`. Opening a tenant ledger refreshes that tenant's current-month bill and overdue accrual.
