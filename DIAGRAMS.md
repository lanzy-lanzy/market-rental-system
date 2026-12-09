# Public Market Rental and Collection Management System
## System Architecture Diagrams: PlantUML and Mermaid Code Reference

This document provides both **PlantUML** and **Mermaid** source code for each diagram included in the research document (`market_rental.docx`) for the Municipality of Dumingag.

---

## Table of Contents
1. [Figure 3.1: Waterfall Model](#1-figure-31-waterfall-model)
2. [Figure 3.2: Sequence Diagram of Public Market Rental and Collection System](#2-figure-32-sequence-diagram)
3. [Figure 3.3: Activity Diagram (Flowchart Workflow)](#3-figure-33-activity-diagram)
4. [Figure 3.4a: Role-Based Class Diagram — Administrator Domain](#4-figure-34a-class-diagram-administrator-domain)
5. [Figure 3.4b: Role-Based Class Diagram — Market Collector Domain](#5-figure-34b-class-diagram-market-collector-domain)
6. [Figure 3.4c: Role-Based Class Diagram — Tenant Self-Service Domain](#6-figure-34c-class-diagram-tenant-self-service-domain)
7. [Figure 3.5a: Use Case Diagram — Administrator Role](#7-figure-35a-use-case-diagram-administrator-role)
8. [Figure 3.5b: Use Case Diagram — Market Collector Role](#8-figure-35b-use-case-diagram-market-collector-role)
9. [Figure 3.5c: Use Case Diagram — Tenant / Stallholder Role](#9-figure-35c-use-case-diagram-tenant--stallholder-role)

---

## 1. Figure 3.1: Waterfall Model

### PlantUML
```plantuml
@startuml
skinparam monochrome true
skinparam shadowing false
skinparam defaultFontName "Times New Roman"
skinparam defaultFontSize 12

title Figure 3.1: Waterfall Model SDLC

rectangle "1. Requirements Analysis\n• Stakeholder interviews & operational logs\n• Identify tenant, stall, and revenue rules" as RA
rectangle "2. System Design\n• Relational database schema & UML models\n• RBAC architecture & responsive wireframes" as SD
rectangle "3. Implementation\n• Django backend, ORM, & authentication\n• Tailwind CSS, Alpine.js, & HTMX frontend" as IMP
rectangle "4. Testing\n• Unit, integration, & financial balance checks\n• Security tests & User Acceptance Testing (UAT)" as TST
rectangle "5. Deployment & Maintenance\n• Database migration & account provisioning\n• Automated backups & ongoing maintenance" as DEP

RA -down-> SD
SD -down-> IMP
IMP -down-> TST
TST -down-> DEP
@enduml
```

### Mermaid
```mermaid
flowchart TD
    RA["1. Requirements Analysis<br>• Stakeholder interviews & operational logs<br>• Identify tenant, stall, and revenue rules"]
    SD["2. System Design<br>• Relational database schema & UML models<br>• RBAC architecture & responsive wireframes"]
    IMP["3. Implementation<br>• Django backend, ORM, & authentication<br>• Tailwind CSS, Alpine.js, & HTMX frontend"]
    TST["4. Testing<br>• Unit, integration, & financial balance checks<br>• Security tests & User Acceptance Testing (UAT)"]
    DEP["5. Deployment & Maintenance<br>• Database migration & account provisioning<br>• Automated backups & ongoing maintenance"]

    RA --> SD
    SD --> IMP
    IMP --> TST
    TST --> DEP
```

---

## 2. Figure 3.2: Sequence Diagram

### PlantUML
```plantuml
@startuml
skinparam monochrome true
skinparam shadowing false
skinparam defaultFontName "Times New Roman"
skinparam defaultFontSize 11

actor "Tenant /\nStallholder" as Tenant
actor "Market\nCollector" as Collector
boundary "System\nInterface" as UI
control "Billing & Collection\nBackend" as Backend
database "Database" as DB
actor "Administrator" as Admin

autonumber

Tenant -> Collector : Pays rental
Collector -> UI : Search tenant account
UI -> Backend : Request billing and balance details
Backend -> DB : Retrieve billing records
DB --> Backend : Billing records, penalties, outstanding balance
Backend --> UI : Display billing details
Collector -> UI : Record payment (Amount, Method, OR No.)
UI -> Backend : Submit payment transaction
Backend -> Backend : Compute payment type (Full, Partial, Overdue)
Backend -> DB : Store payment
Backend -> DB : Update tenant ledger
DB --> Backend : Payment and ledger updated
Backend --> UI : Generate receipt and updated balance
UI --> Collector : Display receipt and balance
Collector -> Tenant : Issues printed official receipt

Admin -> UI : View collection report
UI -> Backend : Request collection report
Backend -> DB : Retrieve collection data
DB --> Backend : Collection records
Backend --> UI : Generate collection report
UI --> Admin : Display collection report
@enduml
```

### Mermaid
```mermaid
sequenceDiagram
    autonumber
    actor Tenant as Tenant / Stallholder
    actor Collector as Market Collector
    participant UI as System Interface
    participant Backend as Billing & Collection Backend
    participant DB as Database
    actor Admin as Administrator

    Tenant->>Collector: 1. Pays rental
    Collector->>UI: 2. Search tenant account
    UI->>Backend: 3. Request billing and balance details
    Backend->>DB: 4. Retrieve billing records
    DB-->>Backend: 5. Billing records, penalties, outstanding balance
    Backend-->>UI: 6. Display billing details
    Collector->>UI: 7. Record payment (Amount, Method, OR No.)
    UI->>Backend: 8. Submit payment transaction
    Backend->>Backend: 9. Compute payment type (Full, Partial, Overdue)
    Backend->>DB: 10. Store payment
    Backend->>DB: 11. Update tenant ledger
    DB-->>Backend: 12. Payment and ledger updated
    Backend-->>UI: 13. Generate receipt and updated balance
    UI-->>Collector: 14. Display receipt and balance
    Admin->>UI: 15. View collection report
    UI->>Backend: 16. Request collection report
    Backend->>DB: 17. Retrieve collection data
    DB-->>Backend: 18. Collection records
    Backend-->>UI: 19. Generate collection report
    UI-->>Admin: 20. Display collection report
```

---

## 3. Figure 3.3: Activity Diagram

### PlantUML
```plantuml
@startuml
skinparam monochrome true
skinparam shadowing false
skinparam defaultFontName "Times New Roman"
skinparam defaultFontSize 11

start

:1. User Login & Role Authentication
Verifies Administrator, Collector, or Tenant via RBAC;

:2. Search & Select Tenant Account
Query by Tenant Name, Stall Number, or ID;

:3. Retrieve Active Contract & Monthly Billing
Loads base monthly rental, prior dues, and payment terms;

if (Is Account Overdue?) then (yes)
  :Apply Penalty Surcharge
  Computed via municipal grace period rule;
else (no)
endif

:4. Display Total Balance & Applicable Charges
Itemizes rental fee, penalty surcharges, and total due;

:5. Collector Enters Payment & Receipt Details
Inputs Amount Paid, Payment Method (Cash/GCash), & OR Number;

if (Payment Status?) then (Full: Amount >= Due)
  :Mark Billing Status: 'Paid'
  Set balance to 0.00; full settlement;
else (Partial: Amount < Due)
  :Mark Billing Status: 'Partial'
  Record partial payment; retain residual balance;
endif

:6. Commit Transaction & Update System Records
• Store Payment record with unique OR Number & collected_by
• Post Debit/Credit to TenantLedger & record entry in AuditLog;

:7. Generate Official Receipt & Synchronize Reports
Issues printed receipt to tenant and refreshes daily treasury summaries;

stop
@enduml
```

### Mermaid
```mermaid
flowchart TD
    Start(["START"]) --> S1["1. User Login & Role Authentication<br><small>Verifies Administrator, Collector, or Tenant via RBAC</small>"]
    S1 --> S2["2. Search & Select Tenant Account<br><small>Query by Tenant Name, Stall Number, or ID</small>"]
    S2 --> S3["3. Retrieve Active Contract & Monthly Billing<br><small>Loads base monthly rental, prior dues, and payment terms</small>"]
    
    S3 --> D1{"Is Account<br>Overdue?"}
    D1 -- "[ YES ]" --> P1["Apply Penalty Surcharge<br><small>Computed via municipal grace period rule</small>"]
    P1 --> S4["4. Display Total Balance & Applicable Charges<br><small>Itemizes rental fee, penalty surcharges, and total due</small>"]
    D1 -- "[ NO ]" --> S4
    
    S4 --> S5["5. Collector Enters Payment & Receipt Details<br><small>Inputs Amount Paid, Method (Cash/GCash), & OR No.</small>"]
    S5 --> D2{"Check Payment<br>Status"}
    
    D2 -- "[ Full: Amount >= Due ]" --> B1["Mark Billing Status: 'Paid'<br><small>Set balance to 0.00; full settlement</small>"]
    D2 -- "[ Partial: Amount < Due ]" --> B2["Mark Billing Status: 'Partial'<br><small>Record partial payment; retain residual balance</small>"]
    
    B1 --> S6["6. Commit Transaction & Update System Records<br><small>• Store Payment record with unique OR No. & collected_by<br>• Post Debit/Credit to TenantLedger & log to AuditLog</small>"]
    B2 --> S6
    
    S6 --> S7["7. Generate Official Receipt & Synchronize Reports<br><small>Issues printed receipt and refreshes daily treasury summaries</small>"]
    S7 --> End(["END"])
```

---

## 4. Figure 3.4a: Class Diagram — Administrator Domain

### PlantUML
```plantuml
@startuml
skinparam monochrome true
skinparam shadowing false
skinparam classAttributeIconSize 0
skinparam defaultFontName "Times New Roman"
skinparam defaultFontSize 11

package "Administrator & Governance Domain" {

  class User <<Django Auth>> {
    - id: BigAutoField [PK]
    - username: CharField(150)
    - email: EmailField
    - is_staff: BooleanField
    - is_superuser: BooleanField
    - is_active: BooleanField
    + check_password(raw_pwd): bool
    + set_password(raw_pwd): void
    + get_full_name(): str
  }

  class UserProfile <<RBAC Extension>> {
    - id: BigAutoField [PK]
    - user_id: OneToOneField [FK]
    - role: CharField(20) [admin]
    - phone: CharField(20)
    - address: TextField
    - must_change_password: bool
    + get_role_display(): str
  }

  class SystemSetting <<Configuration>> {
    - id: BigAutoField [PK]
    - municipality_name: CharField
    - market_name: CharField
    - default_due_day: PositiveIntegerField
    - penalty_type: CharField
    - penalty_value: DecimalField
    - grace_period: PositiveIntegerField
    + clean(): void
    + save(*args, **kwargs): void
  }

  class AuditLog <<Security Audit>> {
    - id: BigAutoField [PK]
    - user_id: ForeignKey [FK]
    - action: CharField(100)
    - module: CharField(100)
    - description: TextField
    - ip_address: GenericIPAddressField
    - created_at: DateTimeField
  }

  class Stall <<Market Asset>> {
    - id: BigAutoField [PK]
    - stall_number: CharField(20) [UQ]
    - section_id: ForeignKey [FK]
    - monthly_rate: DecimalField
    - status: CharField [Vacant/Occupied]
    - created_at: DateTimeField
  }

  class RentalContract <<Lease Agreement>> {
    - id: BigAutoField [PK]
    - tenant_id: ForeignKey [FK]
    - stall_id: ForeignKey [FK]
    - start_date: DateField
    - monthly_rent: DecimalField
    - status: CharField [Active/Expired]
    - unique_active_contract_per_stall
    + clean(): void
  }

}

User "1" -right- "1" UserProfile : extends
User "1" -- "*" AuditLog : tracks activity
Stall "1" -- "0..*" RentalContract : assigned in
@enduml
```

### Mermaid
```mermaid
classDiagram
    direction TB
    
    class User {
        -id: BigAutoField [PK]
        -username: CharField
        -email: EmailField
        -is_staff: BooleanField
        -is_superuser: BooleanField
        -is_active: BooleanField
        +check_password(raw_pwd) bool
        +set_password(raw_pwd) void
        +get_full_name() str
    }

    class UserProfile {
        -id: BigAutoField [PK]
        -user_id: OneToOneField [FK]
        -role: CharField [admin]
        -phone: CharField
        -address: TextField
        -must_change_password: bool
        +get_role_display() str
    }

    class SystemSetting {
        -id: BigAutoField [PK]
        -municipality_name: CharField
        -market_name: CharField
        -default_due_day: PositiveInt
        -penalty_type: CharField
        -penalty_value: Decimal
        -grace_period: PositiveInt
        +clean() void
        +save() void
    }

    class AuditLog {
        -id: BigAutoField [PK]
        -user_id: ForeignKey [FK]
        -action: CharField
        -module: CharField
        -description: TextField
        -ip_address: GenericIPAddress
        -created_at: DateTimeField
    }

    class Stall {
        -id: BigAutoField [PK]
        -stall_number: CharField [UQ]
        -section_id: ForeignKey [FK]
        -monthly_rate: DecimalField
        -status: CharField [Vacant/Occupied]
    }

    class RentalContract {
        -id: BigAutoField [PK]
        -tenant_id: ForeignKey [FK]
        -stall_id: ForeignKey [FK]
        -start_date: DateField
        -monthly_rent: DecimalField
        -status: CharField [Active]
        +clean() void
    }

    User "1" -- "1" UserProfile : extends
    User "1" -- "*" AuditLog : tracks activity
    Stall "1" -- "0..*" RentalContract : assigned in
```

---

## 5. Figure 3.4b: Class Diagram — Market Collector Domain

### PlantUML
```plantuml
@startuml
skinparam monochrome true
skinparam shadowing false
skinparam classAttributeIconSize 0
skinparam defaultFontName "Times New Roman"
skinparam defaultFontSize 11

package "Market Collector & Collection Operations Domain" {

  class Tenant <<Stallholder Entity>> {
    - id: BigAutoField [PK]
    - tenant_id: CharField(20) [UQ]
    - full_name: CharField(200)
    - contact_number: CharField(20)
    - business_name: CharField(200)
    - status: CharField [Active/Inactive]
  }

  class RentalContract <<Lease Contract>> {
    - id: BigAutoField [PK]
    - tenant_id: ForeignKey [FK]
    - stall_id: ForeignKey [FK]
    - start_date: DateField
    - monthly_rent: DecimalField
    - due_day: PositiveIntegerField
    - status: CharField [Active]
  }

  class Billing <<Monthly Assessment>> {
    - id: BigAutoField [PK]
    - tenant_id: ForeignKey [FK]
    - stall_id: ForeignKey [FK]
    - contract_id: ForeignKey [FK]
    - billing_month: PositiveIntegerField
    - rental_amount: DecimalField
    - penalty_amount: DecimalField
    - total_due: DecimalField
    - amount_paid: DecimalField
    - balance: DecimalField
    - status: CharField [Unpaid/Paid/Partial]
  }

  class Payment <<Collection Receipt>> {
    - id: BigAutoField [PK]
    - receipt_number: CharField(50) [UQ]
    - tenant_id: ForeignKey [FK]
    - billing_id: ForeignKey [FK]
    - amount_paid: DecimalField
    - payment_date: DateField
    - payment_method: CharField
    - official_receipt_no: CharField(50)
    - collected_by_id: ForeignKey(User) [FK]
    - status: CharField [Paid/Partial]
  }

  class TenantLedger <<Financial Ledger Posting>> {
    - id: BigAutoField [PK]
    - tenant_id: ForeignKey [FK]
    - billing_id: ForeignKey [FK]
    - transaction_date: DateField
    - debit: DecimalField
    - credit: DecimalField
    - balance: DecimalField
    - payment_id: ForeignKey [FK, null=True]
  }

  class Notice <<Demand & Reminder>> {
    - id: BigAutoField [PK]
    - tenant_id: ForeignKey [FK]
    - notice_type: CharField
    - notice_number: CharField [UQ]
    - date_issued: DateField
    - is_served: BooleanField
    - content: TextField
  }

}

Tenant "1" -- "1..*" RentalContract : binds
RentalContract "1" -- "*" Billing : generates
Tenant "1" -- "*" Notice : receives
Billing "1" -- "*" Payment : settled by
Payment "0..1" -- "1" TenantLedger : posts to
@enduml
```

### Mermaid
```mermaid
classDiagram
    direction TB

    class Tenant {
        -id: BigAutoField [PK]
        -tenant_id: CharField [UQ]
        -full_name: CharField
        -contact_number: CharField
        -business_name: CharField
        -status: CharField [Active]
    }

    class RentalContract {
        -id: BigAutoField [PK]
        -tenant_id: ForeignKey [FK]
        -stall_id: ForeignKey [FK]
        -start_date: DateField
        -monthly_rent: DecimalField
        -due_day: PositiveInt
        -status: CharField [Active]
    }

    class Billing {
        -id: BigAutoField [PK]
        -tenant_id: ForeignKey [FK]
        -stall_id: ForeignKey [FK]
        -contract_id: ForeignKey [FK]
        -billing_month: PositiveInt
        -rental_amount: Decimal
        -penalty_amount: Decimal
        -total_due: Decimal
        -amount_paid: Decimal
        -balance: Decimal
        -status: CharField [Unpaid/Paid/Partial]
    }

    class Payment {
        -id: BigAutoField [PK]
        -receipt_number: CharField [UQ]
        -tenant_id: ForeignKey [FK]
        -billing_id: ForeignKey [FK]
        -amount_paid: Decimal
        -payment_date: DateField
        -official_receipt_no: CharField
        -collected_by_id: ForeignKey [FK]
        -status: CharField [Paid/Partial]
    }

    class TenantLedger {
        -id: BigAutoField [PK]
        -tenant_id: ForeignKey [FK]
        -billing_id: ForeignKey [FK]
        -transaction_date: DateField
        -debit: Decimal
        -credit: Decimal
        -balance: Decimal
        -payment_id: ForeignKey [FK]
    }

    class Notice {
        -id: BigAutoField [PK]
        -tenant_id: ForeignKey [FK]
        -notice_type: CharField
        -notice_number: CharField [UQ]
        -date_issued: DateField
        -is_served: BooleanField
        -content: TextField
    }

    Tenant "1" -- "1..*" RentalContract : binds
    RentalContract "1" -- "*" Billing : generates
    Tenant "1" -- "*" Notice : receives
    Billing "1" -- "*" Payment : settled by
    Payment "0..1" -- "1" TenantLedger : posts to
```

---

## 6. Figure 3.4c: Class Diagram — Tenant Self-Service Domain

### PlantUML
```plantuml
@startuml
skinparam monochrome true
skinparam shadowing false
skinparam classAttributeIconSize 0
skinparam defaultFontName "Times New Roman"
skinparam defaultFontSize 11

package "Tenant Self-Service Domain (Isolated)" {

  class User_Tenant <<Authentication>> {
    - id: BigAutoField [PK]
    - username: CharField [Login ID]
    - password: EncryptedHash
    - email: EmailField
    - is_active: BooleanField
    + check_password(raw_pwd): bool
    + set_password(raw_pwd): void
  }

  class Tenant_Profile <<Personal Profile>> {
    - id: BigAutoField [PK]
    - tenant_id: CharField(20) [UQ]
    - user_id: OneToOneField [FK -> User]
    - full_name: CharField(200)
    - contact_number: CharField(20)
    - status: CharField [Active]
    + view_profile(): Dict
    + update_contact_info(): void
  }

  class RentalContract_View <<Read-Only Lease>> {
    - id: BigAutoField [PK]
    - tenant_id: ForeignKey [FK]
    - stall_id: ForeignKey [FK]
    - start_date: DateField
    - monthly_rent: DecimalField
    - due_day: PositiveIntegerField
    - status: CharField [Active]
    + view_contract_terms(): str
    + download_contract_pdf(): File
  }

  class Billing_View <<Read-Only Statement>> {
    - id: BigAutoField [PK]
    - tenant_id: ForeignKey [FK]
    - billing_month: PositiveIntegerField
    - rental_amount: DecimalField
    - penalty_amount: DecimalField
    - total_due: DecimalField
    - balance: DecimalField
    - status: CharField [Unpaid/Paid]
    + view_billing_statement(): Dict
    + get_outstanding_balance(): Decimal
  }

  class Payment_History <<Historical Receipts>> {
    - id: BigAutoField [PK]
    - receipt_number: CharField [UQ]
    - amount_paid: DecimalField
    - payment_date: DateField
    - official_receipt_no: CharField
    - status: CharField [Paid]
    + view_receipt(): Dict
    + print_official_receipt(): File
  }

  class TenantLedger_View <<Statement of Account>> {
    - id: BigAutoField [PK]
    - tenant_id: ForeignKey [FK]
    - transaction_date: DateField
    - debit: DecimalField
    - credit: DecimalField
    - balance: DecimalField
    + view_account_ledger(): QuerySet
    + download_statement_pdf(): File
  }

}

User_Tenant "1" -right- "1" Tenant_Profile : 1:1 account link
Tenant_Profile "1" -- "*" RentalContract_View : covered by
Tenant_Profile "1" -- "*" Billing_View : receives
Tenant_Profile "1" -- "*" Payment_History : view receipts
Tenant_Profile "1" -- "*" TenantLedger_View : view ledger
@enduml
```

### Mermaid
```mermaid
classDiagram
    direction TB

    class User_Tenant {
        -id: BigAutoField [PK]
        -username: CharField [Login ID]
        -password: EncryptedHash
        -email: EmailField
        -is_active: BooleanField
        +check_password() bool
        +set_password() void
    }

    class Tenant_Profile {
        -id: BigAutoField [PK]
        -tenant_id: CharField [UQ]
        -user_id: OneToOneField [FK]
        -full_name: CharField
        -contact_number: CharField
        -status: CharField [Active]
        +view_profile() Dict
        +update_contact_info() void
    }

    class RentalContract_View {
        -id: BigAutoField [PK]
        -tenant_id: ForeignKey [FK]
        -stall_id: ForeignKey [FK]
        -start_date: DateField
        -monthly_rent: Decimal
        -due_day: PositiveInt
        -status: CharField [Active]
        +view_contract_terms() str
        +download_contract_pdf() File
    }

    class Billing_View {
        -id: BigAutoField [PK]
        -tenant_id: ForeignKey [FK]
        -billing_month: PositiveInt
        -rental_amount: Decimal
        -penalty_amount: Decimal
        -total_due: Decimal
        -balance: Decimal
        -status: CharField [Unpaid/Paid]
        +view_billing_statement() Dict
        +get_outstanding_balance() Decimal
    }

    class Payment_History {
        -id: BigAutoField [PK]
        -receipt_number: CharField [UQ]
        -amount_paid: Decimal
        -payment_date: DateField
        -official_receipt_no: CharField
        -status: CharField [Paid]
        +view_receipt() Dict
        +print_official_receipt() File
    }

    class TenantLedger_View {
        -id: BigAutoField [PK]
        -tenant_id: ForeignKey [FK]
        -transaction_date: DateField
        -debit: Decimal
        -credit: Decimal
        -balance: Decimal
        +view_account_ledger() QuerySet
        +download_statement_pdf() File
    }

    User_Tenant "1" -- "1" Tenant_Profile : 1:1 account link
    Tenant_Profile "1" -- "*" RentalContract_View : covered by
    Tenant_Profile "1" -- "*" Billing_View : receives
    Tenant_Profile "1" -- "*" Payment_History : view receipts
    Tenant_Profile "1" -- "*" TenantLedger_View : view ledger
```

---

## 7. Figure 3.5a: Use Case Diagram — Administrator Role

### PlantUML
```plantuml
@startuml
skinparam monochrome true
skinparam shadowing false
skinparam defaultFontName "Times New Roman"
skinparam defaultFontSize 11

left to right direction

actor "Administrator\n(Market Admin /\nSuperuser)" as Admin

rectangle "Public Market Rental System — Administrator Subsystem" {
  usecase "Manage User Accounts & RBAC Roles" as UC1
  usecase "Configure System Settings & Penalty Rules" as UC2
  usecase "Manage Market Sections & Stalls" as UC3
  usecase "Register Tenants & Approve Contracts" as UC4
  usecase "Monitor Overdue Accounts & Delinquencies" as UC5
  usecase "Generate Periodic Collection Reports" as UC6
  usecase "Inspect System-Wide Audit Logs" as UC7
}

Admin --> UC1
Admin --> UC2
Admin --> UC3
Admin --> UC4
Admin --> UC5
Admin --> UC6
Admin --> UC7
@enduml
```

### Mermaid
```mermaid
flowchart LR
    Admin(["Administrator<br>(Market Admin / Superuser)"])

    subgraph System["Public Market Rental System — Administrator Subsystem"]
        UC1(["Manage User Accounts & RBAC Roles"])
        UC2(["Configure System Settings & Penalty Rules"])
        UC3(["Manage Market Sections & Stalls"])
        UC4(["Register Tenants & Approve Contracts"])
        UC5(["Monitor Overdue Accounts & Delinquencies"])
        UC6(["Generate Periodic Collection Reports"])
        UC7(["Inspect System-Wide Audit Logs"])
    end

    Admin --> UC1
    Admin --> UC2
    Admin --> UC3
    Admin --> UC4
    Admin --> UC5
    Admin --> UC6
    Admin --> UC7
```

---

## 8. Figure 3.5b: Use Case Diagram — Market Collector Role

### PlantUML
```plantuml
@startuml
skinparam monochrome true
skinparam shadowing false
skinparam defaultFontName "Times New Roman"
skinparam defaultFontSize 11

left to right direction

actor "Market Collector\n(Collector / Cashier)" as Collector

rectangle "Public Market Rental System — Market Collector Subsystem" {
  usecase "Search & Verify Tenant Account" as UC1
  usecase "Check Outstanding Balance & Surcharges" as UC2
  usecase "Process Rental Payment (Full / Partial)" as UC3
  usecase "Issue Official Receipt (OR) Number" as UC4
  usecase "Post Transaction to Tenant Ledger" as UC5
  usecase "Generate Daily Collection Summary" as UC6
  usecase "Issue Payment Reminder Notices" as UC7
}

Collector --> UC1
Collector --> UC2
Collector --> UC3
Collector --> UC4
Collector --> UC5
Collector --> UC6
Collector --> UC7
@enduml
```

### Mermaid
```mermaid
flowchart LR
    Collector(["Market Collector<br>(Collector / Cashier)"])

    subgraph System["Public Market Rental System — Market Collector Subsystem"]
        UC1(["Search & Verify Tenant Account"])
        UC2(["Check Outstanding Balance & Surcharges"])
        UC3(["Process Rental Payment (Full / Partial)"])
        UC4(["Issue Official Receipt (OR) Number"])
        UC5(["Post Transaction to Tenant Ledger"])
        UC6(["Generate Daily Collection Summary"])
        UC7(["Issue Payment Reminder Notices"])
    end

    Collector --> UC1
    Collector --> UC2
    Collector --> UC3
    Collector --> UC4
    Collector --> UC5
    Collector --> UC6
    Collector --> UC7
```

---

## 9. Figure 3.5c: Use Case Diagram — Tenant / Stallholder Role

### PlantUML
```plantuml
@startuml
skinparam monochrome true
skinparam shadowing false
skinparam defaultFontName "Times New Roman"
skinparam defaultFontSize 11

left to right direction

actor "Tenant / Stallholder\n(Market Vendor)" as Tenant

rectangle "Public Market Rental System — Tenant Self-Service Portal" {
  usecase "Log In & Update Temporary Password" as UC1
  usecase "View Personal Profile & Stall Details" as UC2
  usecase "View Monthly Billing Statements" as UC3
  usecase "Check Real-Time Balance & Applicable Dues" as UC4
  usecase "Review Chronological Payment History" as UC5
  usecase "View Statement of Account (Tenant Ledger)" as UC6
  usecase "Receive & Acknowledge Municipal Notices" as UC7
}

Tenant --> UC1
Tenant --> UC2
Tenant --> UC3
Tenant --> UC4
Tenant --> UC5
Tenant --> UC6
Tenant --> UC7
@enduml
```

### Mermaid
```mermaid
flowchart LR
    Tenant(["Tenant / Stallholder<br>(Market Vendor)"])

    subgraph System["Public Market Rental System — Tenant Self-Service Portal"]
        UC1(["Log In & Update Temporary Password"])
        UC2(["View Personal Profile & Stall Details"])
        UC3(["View Monthly Billing Statements"])
        UC4(["Check Real-Time Balance & Applicable Dues"])
        UC5(["Review Chronological Payment History"])
        UC6(["View Statement of Account (Tenant Ledger)"])
        UC7(["Receive & Acknowledge Municipal Notices"])
    end

    Tenant --> UC1
    Tenant --> UC2
    Tenant --> UC3
    Tenant --> UC4
    Tenant --> UC5
    Tenant --> UC6
    Tenant --> UC7
```
