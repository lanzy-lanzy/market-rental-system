# -*- coding: utf-8 -*-
"""Correct the class-diagram sections of DIAGRAMS.md so operations reflect the
real Django models in core/models.py (fabricated helper methods removed; only
__str__ and genuine Django auth/ORM methods retained) and the constraint name
matches unique_active_contract_per_stall."""
import io, re

SRC = 'DIAGRAMS.md'
with io.open(SRC, 'r', encoding='utf-8') as f:
    text = f.read()

# Fabricated operations to remove entirely (line-anchored, both PlantUML and
# Mermaid variants). Each is removed together with its trailing newline.
fabricated = [
    # PlantUML style ("    + name(...)")
    "    + is_admin(): bool\n",
    "    + is_staff_role(): bool\n",
    "    + log_action(user, action): void\n",
    "    + assign_tenant(tenant): void\n",
    "    + update_status(status): void\n",
    "    + is_occupied(): bool\n",
    "    + renew_contract(): void\n",
    "    + terminate_contract(): void\n",
    "    + get_active_contract(): RentalContract\n",
    "    + get_current_balance(): Decimal\n",
    "    + get_unpaid_billings(): QuerySet\n",
    "    + is_active(): bool\n",
    "    + get_monthly_due(): Decimal\n",
    "    + calculate_balance(): Decimal\n",
    "    + record_payment(amount): void\n",
    "    + mark_overdue(): void\n",
    "    + generate_official_receipt(): str\n",
    "    + void_transaction(): void\n",
    "    + post_entry(debit, credit): void\n",
    "    + get_statement(): QuerySet\n",
    "    + mark_served(date): void\n",
    "    + print_notice_pdf(): File\n",
    # Mermaid style ("        +name(...) ret")
    "        +is_admin() bool\n",
    "        +is_staff_role() bool\n",
    "        +log_action(user, action) void\n",
    "        +assign_tenant(tenant) void\n",
    "        +update_status(status) void\n",
    "        +is_occupied() bool\n",
    "        +renew_contract() void\n",
    "        +terminate_contract() void\n",
    "        +get_active_contract() RentalContract\n",
    "        +get_current_balance() Decimal\n",
    "        +get_unpaid_billings() QuerySet\n",
    "        +is_active() bool\n",
    "        +get_monthly_due() Decimal\n",
    "        +calculate_balance() Decimal\n",
    "        +record_payment(amount) void\n",
    "        +mark_overdue() void\n",
    "        +generate_official_receipt() str\n",
    "        +void_transaction() void\n",
    "        +post_entry(debit, credit) void\n",
    "        +get_statement() QuerySet\n",
    "        +mark_served(date) void\n",
    "        +print_notice_pdf() File\n",
]

removed = 0
for line in fabricated:
    if line in text:
        text = text.replace(line, "")
        removed += 1

# Fix the constraint name to the real one.
before = text
text = text.replace("UniqueConstraint(stall, status='Active')",
                    "unique_active_contract_per_stall")
text = text.replace("unique_active_stall", "unique_active_contract_per_stall")

with io.open(SRC, 'w', encoding='utf-8') as f:
    f.write(text)

print("removed fabricated operation lines:", removed)
print("constraint name corrected:", before != text)
