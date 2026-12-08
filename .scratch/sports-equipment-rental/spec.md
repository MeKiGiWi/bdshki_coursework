# Информационная система управления прокатом спортивного инвентаря

## Problem Statement

Команде необходимо разработать курсовой проект, который демонстрирует не только CRUD-операции, но и содержательную бизнес-логику проката спортивного инвентаря: бронирование на период, контроль доступности, тарификацию, комплекты, промокоды, залоги, выдачу, продление, замену, возврат, осмотры, повреждения, обслуживание, штрафы и финансовую аналитику.

Система должна соответствовать техническому заданию по PostgreSQL: нормализованная модель, ограничения целостности, серверные функции и триггеры, атомарные операции, защита от конкурентных аномалий, аудит, аналитические запросы, представления, индексы, миграции, реалистичные данные и исследование производительности.

При этом решение должно оставаться простым и понятным для индивидуальной защиты. Основной сценарий демонстрируется через небольшой React-интерфейс; Swagger используется для документации и ручной проверки API, а SQL-код, тесты и демонстрационные команды объясняют транзакции, конкурентность и оптимизацию.

## Solution

Создать полноценное веб-приложение с REST API и PostgreSQL. Клиент выбирает типы спортивного инвентаря и комплекты на определённый интервал, выбирает доступный промокод из списка, получает прозрачный расчёт стоимости и залога, подтверждает и отслеживает аренду. Конкретная физическая единица назначается сотрудником при выдаче.

Сотрудник управляет выдачей, продлением, заменой, возвратом, осмотрами и обслуживанием. При возврате система автоматически рассчитывает дополнительную аренду, штраф за просрочку и возмещение ущерба, фиксирует удержание и возврат залога. Повреждённая единица автоматически отправляется на обслуживание.

Все составные бизнес-операции выполняются функциями PostgreSQL атомарно. FastAPI обеспечивает HTTP-контракты, аутентификацию, авторизацию и проверку формы входных данных, но не дублирует расчёты и проверки доступности. React предоставляет наглядный интерфейс для клиента, сотрудника и аналитических отчётов.

Система разворачивается через Docker Compose вместе с миграциями и демонстрационными данными. Отдельные команды формируют масштабный набор данных, запускают тесты, моделируют конкурентные операции и исследуют производительность.

## User Stories

### Каталог и доступность

1. As a client, I want to browse equipment categories and types, so that I can find suitable sports equipment.
2. As a client, I want to filter the catalog by category and search text, so that I can narrow down the available options.
3. As a client, I want to sort and paginate catalog results, so that I can conveniently browse large collections.
4. As a client, I want to check availability for a specified period and quantity, so that I do not create an impossible reservation.
5. As a client, I want hourly and daily pricing options, so that I can choose an appropriate rental duration.
6. As a client, I want to see the composition and discount of a kit, so that I understand what I am ordering.
7. As an employee, I want to manage categories, equipment types and physical equipment items, so that the catalog reflects the actual rental inventory.
8. As an employee, I want to deactivate historical catalog records instead of deleting them, so that past rentals remain explainable.

### Аутентификация и права

9. As a client, I want to register and sign in, so that I can manage my own rentals.
10. As a user, I want my password to be stored only as a secure hash, so that credentials are not exposed in plain text.
11. As a client, I want access only to my own rentals, so that other customers' information remains private.
12. As an employee, I want access to operational and analytical functions, so that I can service all rentals.
13. As a system administrator, I want the application to connect through a minimally privileged database role, so that application access is limited to required operations.

### Черновик и расчёт аренды

14. As a client, I want to create a rental draft with an interval and pricing mode, so that I can prepare an order before payment.
15. As a client, I want to add individual equipment types and kits to a draft, so that I can combine the required inventory.
16. As a client, I want to edit the interval and composition of a draft, so that I can correct it before confirmation.
17. As a client, I want the entire draft to be recalculated after editing, so that availability, prices and discounts remain consistent.
18. As a client, I want the system to round a partial hour upward, so that the billing rule is deterministic.
19. As a client, I want a day to mean 24 hours rather than a calendar date, so that hourly boundaries are unambiguous.
20. As a client, I want tiered tariffs based on rental duration, so that longer rentals can use the intended pricing policy.
21. As a client, I want applied prices and tariffs to be fixed in the rental, so that later catalog changes do not rewrite history.
22. As a client, I want a detailed calculation of rental charges, kit discounts, promotional discounts and deposit, so that the final amount is explainable.
23. As a client, I want to select a promo code from available options rather than enter arbitrary text, so that I can easily choose an applicable promotion.
24. As a client, I want at most one promo code per rental, so that discount behavior remains predictable.
25. As a client, I want a fixed or percentage promotional discount not to exceed the rental amount, so that the charge never becomes negative.

### Подтверждение и жизненный цикл

26. As a client, I want to confirm a rental only if all requested inventory remains available, so that the reservation can be fulfilled.
27. As a client, I want confirmation to register rental payment and deposit hold atomically, so that partial financial states cannot appear.
28. As a client, I want to cancel a draft without financial movements, so that an unpaid reservation can be abandoned cleanly.
29. As a client, I want cancellation of a confirmed rental to reverse its charge and release its deposit, so that no money remains blocked.
30. As a system operator, I want unclaimed reservations to expire, so that inventory is not reserved indefinitely.
31. As a user, I want the rental state to be visible throughout its lifecycle, so that I know which actions are currently possible.
32. As a client, I want confirmed rental composition to be immutable, so that extensions and replacements do not silently rewrite the original order.

### Выдача, продление и замена

33. As an employee, I want the system to assign concrete physical items at issue, so that clients do not need to reserve serial numbers in advance.
34. As an employee, I want all rental positions to be issued atomically, so that a kit cannot be partially issued by accident.
35. As an employee, I want an issue inspection for every assigned item, so that its condition is documented.
36. As an employee, I want damaged or unavailable items to be rejected at issue, so that unsafe equipment is not rented.
37. As an employee, I want automatic selection of the lowest-ID suitable item with an option to choose explicitly, so that normal issue is fast and deterministic.
38. As a client, I want to extend an active rental when inventory is available, so that I can keep the equipment longer.
39. As a client, I want extension history and previous deadlines to be preserved, so that changes are auditable.
40. As a client, I want extension to recalculate the full new duration and charge only the unpaid difference, so that previous payments are credited.
41. As an employee, I want to replace a concrete issued item with another item of the same type, so that a damaged item can be exchanged without changing the rental terms.
42. As an employee, I want replacement to inspect and release or block the old item atomically, so that equipment state remains consistent.

### Возврат, залог и повреждения

43. As an employee, I want to record a return inspection as either OK or damaged, so that condition assessment remains simple.
44. As an employee, I want damage comments and damage charges to be mandatory only for damaged items, so that inspection data is valid.
45. As an employee, I want damaged returned items to enter maintenance automatically, so that they cannot be booked again.
46. As an employee, I want all items to be returned atomically, so that the rental reaches a consistent final state.
47. As a client, I want additional rental time and a late fee to be calculated for overdue returns, so that lateness is charged transparently.
48. As a client, I want the late-fee rate applied at return to be preserved, so that the charge can be explained later.
49. As a client, I want damage charges to be separate from late fees, so that different liabilities are not confused.
50. As a client, I want deposit withholdings and releases to cover liabilities up to the held amount, so that settlement is automatic.
51. As a client, I want any remaining deposit to be released, so that unused funds are not retained.
52. As a client, I want an unpaid balance to remain recorded when the deposit is insufficient, so that returning equipment is not blocked by debt.
53. As an employee, I want financial entries to be immutable, so that historical operations cannot be silently changed.

### Обслуживание

54. As an employee, I want to open a maintenance record with a reason and expected completion time, so that downtime can be planned.
55. As an employee, I want only one open maintenance record per equipment item, so that its operational state is unambiguous.
56. As an employee, I want maintenance to make an item unavailable for issue, so that unsafe equipment cannot be assigned.
57. As an employee, I want to finish maintenance only after a successful inspection, so that repaired equipment is returned to service safely.
58. As an employee, I want to see whether opening maintenance would invalidate confirmed reservations, so that availability conflicts are handled explicitly.
59. As an employee, I want to retire equipment with a reason, so that unusable inventory remains in historical records.

### Аналитика и отчёты

60. As an employee, I want an availability report, so that I can plan future reservations.
61. As an employee, I want active and overdue rental reports, so that I can prioritize returns and client communication.
62. As an employee, I want revenue by category and period, so that I can compare commercial performance.
63. As an employee, I want equipment utilization by hours and days, so that I can identify heavily used inventory.
64. As an employee, I want equipment types ranked by revenue, so that I can identify the most valuable offers.
65. As an employee, I want revenue dynamics with previous-period comparison and running totals, so that I can analyze trends.
66. As an employee, I want clients with overdue rentals and outstanding balances, so that liabilities can be followed up.
67. As an employee, I want maintenance history, downtime and damage charges by item, so that I can assess operational condition.
68. As an employee, I want promo-code performance including discounts, revenue and repeat rentals, so that promotion effectiveness can be evaluated.
69. As an employee, I want kit popularity and comparison with separate rentals, so that kit pricing can be assessed.
70. As an employee, I want gross revenue, discounts, refunds and net sales, so that commercial results are reconciled.
71. As an employee, I want a simplified tax estimate, depreciation allowance, gross profit and gross-profit margin, so that basic financial metrics are available without a complex accounting system.
72. As an employee, I want daily revenue to be available through a materialized view, so that repeated analytical reads can use precomputed data.
73. As an employee, I want to refresh analytical data explicitly, so that the materialized report can be updated after demonstrations.

### Демонстрация и эксплуатация

74. As a presenter, I want demo client and employee credentials on the sign-in page, so that the system can be demonstrated immediately.
75. As a presenter, I want a complete UI flow from availability check to financial reports, so that business capabilities are visible without manual SQL.
76. As a presenter, I want Swagger documentation with request examples and errors, so that API contracts can be inspected and exercised.
77. As a presenter, I want reproducible concurrency demonstrations, so that the system can be shown preventing double booking and promo-limit overuse.
78. As a presenter, I want reproducible rollback demonstrations, so that atomicity is proven by inspecting all affected data.
79. As a presenter, I want before-and-after query plans on the same large dataset, so that optimization results are evidence-based.
80. As a developer, I want one Docker Compose startup command, so that PostgreSQL, migrations, seed data, API and frontend are reproducible.
81. As a developer, I want automated tests against real PostgreSQL, so that database-specific behavior is verified rather than mocked.

## Implementation Decisions

### Architecture and modules

- The system consists of a React single-page frontend, a FastAPI REST API, PostgreSQL and Docker Compose orchestration.
- Backend dependencies are Python 3.12, SQLAlchemy 2, Alembic and pytest.
- Frontend dependencies are React, TypeScript, Vite and React Router. HTTP access uses a small fetch wrapper; styling uses plain CSS. Redux and large UI frameworks are not introduced.
- Backend modules are divided only into HTTP routes and schemas, infrastructure configuration, database access and analytical SQL. No unnecessary domain/service/repository hierarchy is added where one route and one database operation suffice.
- Composite business operations live in explicitly named PL/pgSQL functions. FastAPI handles authentication, authorization, request shape and translation of database failures; it does not reimplement prices, availability or financial balances.
- SQLAlchemy is used for ordinary CRUD and database access. Important business operations and analytical reports use explicit SQL.
- Swagger remains available alongside the React UI. The UI covers the demonstration path; Swagger exposes the complete API, including less frequently demonstrated catalog CRUD.

### Inventory model

- Equipment is modeled as categories, equipment types and physical equipment items.
- Equipment types have hourly and daily tariff rules, late-fee rates and deposit values. Physical items have unique inventory numbers.
- Physical item states are `available`, `rented`, `maintenance` and `retired`.
- Reservations refer to equipment types and quantities, not concrete items. Concrete item assignments are created at issue.
- Future reservations do not change a physical item's current state.
- Catalog records with historical dependencies are deactivated rather than physically deleted. Physical items are retired. Related deletions are predominantly restricted.

### Rental and kit model

- A rental has a header, ordered positions and normalized required-equipment lines.
- A position refers either to an equipment type or a kit. Kit composition is copied into the rental so later kit edits do not alter historical orders.
- Required-equipment lines provide one common representation for availability checks and issue, regardless of whether the source was an individual item or kit.
- Draft editing replaces and recalculates the complete draft. After confirmation, composition cannot be edited; only extension and physical-item replacement are supported.
- Rental states are `created`, `confirmed`, `active`, `completed`, `cancelled` and `expired`.
- The normal lifecycle is `created → confirmed → active → completed`. Created and confirmed rentals may be cancelled; confirmed unclaimed rentals may expire. Active rentals must be returned rather than cancelled.
- Issue and return are all-or-nothing across the complete rental. Partial issue is not a supported business operation.
- Extensions retain previous intervals and pricing calculations. Replacement history retains both old and new physical assignments.

### Time and availability

- Timestamps use PostgreSQL `timestamptz`; API values use ISO 8601 with an explicit offset. Default presentation is Europe/Moscow, while calculations use absolute time.
- Rental intervals are half-open: `[start_at, end_at)`. One rental may end exactly when another begins.
- Hourly billing rounds every started hour upward. Daily billing treats one day as 24 hours and rounds every started 24-hour block upward. Minimum duration is one hour.
- Availability considers every interval boundary, not merely the total count of overlapping reservations. Peak concurrent demand plus unavailable maintenance capacity must not exceed usable physical inventory.
- Drafts do not reserve capacity. Availability is checked again at confirmation.
- Opening planned maintenance must not make confirmed reservations impossible. Conflicts are returned explicitly rather than silently changing another rental's equipment type.

### Tariffs and promotions

- Tariff rules depend on equipment type, pricing mode and duration range. Ranges for the same type and mode may not overlap.
- Applied tariff identifiers, rates, calculated charges, kit discounts and deposit values are snapshotted into the rental.
- Kit price is calculated from constituent tariffs followed by the configured kit discount. An independent kit price is not maintained.
- Kit and promotional discounts apply sequentially and are retained as separate calculation details.
- Promo codes support fixed and percentage discounts, validity periods, total usage limits and one use per client. Only one promo code applies to a rental.
- The UI lists promo codes available to the current client and rental context; arbitrary manual promo-code entry is not offered.
- Cancellation releases promo-code usage by changing the rental state, without deleting historical promotion data.

### Financial model

- Money uses fixed-precision decimal arithmetic, never floating point. Monetary results are rounded to kopecks in one shared calculation function.
- An append-only financial ledger distinguishes rental-balance and deposit-balance operations.
- Ledger operations cover rental charges, additional time, late fees, damage charges, payments, refunds, charge reversals, deposit holds, deposit withholdings and deposit releases.
- Charges and withholdings have positive amounts; payments, refunds, releases and reversals use the signed convention defined by the corresponding balance. Zero-amount entries are forbidden.
- Confirmation atomically rechecks availability and promotion eligibility, snapshots the calculation, records the charge and payment, and holds the deposit. Clients cannot submit authoritative amounts.
- Return atomically creates inspections, additional-time charges, late fees, damage charges, maintenance records and deposit settlement.
- Deposit withholdings and releases cannot exceed the remaining held amount.
- Insufficient deposit does not prevent physical return; outstanding debt remains visible.
- Cancellation of a confirmed rental uses compensating entries rather than modifying or deleting original entries.

### Inspections and maintenance

- Inspection outcomes are `ok` and `damaged` only.
- A damaged inspection requires a comment and damage amount; both are forbidden for an OK inspection.
- Inspections are mandatory at issue, replacement and return. Damage found at issue aborts the issue operation.
- Damage at replacement or return automatically opens maintenance.
- A physical item may have at most one open maintenance record.
- Maintenance completion requires a subsequent OK inspection.
- The later schema migration adds expected maintenance completion and equipment retirement reason while preserving existing records.

### Concurrency and database integrity

- Confirmation locks all required equipment-type rows in ascending identifier order before rechecking availability. This serializes competing claims for the same inventory and avoids inconsistent lock ordering for kits.
- Promo-code application locks the promotion row before rechecking validity and limits. Unique constraints provide an additional integrity barrier.
- Issue and replacement lock the rental and selected physical items before checking state and overlapping assignments.
- The primary isolation level is READ COMMITTED combined with resource-specific row locks.
- An exclusion constraint using range types and `btree_gist` prevents overlapping physical-item assignments even if a business function is bypassed.
- Important integrity rules include positive quantities and amounts, valid rental intervals, non-overlapping tariff ranges, valid inspection details, one open maintenance record, promotion uniqueness and bounded deposit settlement.
- Rules expressible declaratively use primary keys, foreign keys, CHECK, UNIQUE and EXCLUDE constraints. Cross-row and cross-table invariants use functions and triggers.
- Core rental operations use READ COMMITTED and return a conflict when another transaction acquired the resource first. Deadlocks and serialization conflicts, if encountered, are translated rather than exposed as internal failures.

### Server logic, audit and reporting

- PostgreSQL functions implement confirmation, issue, return, cancellation, expiration, extension, replacement, draft calculation and maintenance operations. A shared pricing function is reused by initial calculation and extension.
- Triggers implement append-only financial-ledger enforcement, equipment-state changes related to maintenance, inspection validation and damage-driven maintenance.
- Audit records are kept for rentals and physical equipment items. Each audit entry records operation type, timestamp, actor and old/new JSONB values.
- Financial history and extension history are already immutable business records and are not redundantly copied into the audit log.
- Views expose rental financial status and equipment utilization. A materialized view stores daily revenue by category and is refreshed explicitly.
- Analytical queries cover availability, active and overdue rentals, category revenue, utilization, revenue ranking, revenue dynamics, client liabilities, maintenance, promotion effectiveness and kit performance.
- A financial report exposes gross revenue, discounts, refunds, net sales, estimated tax, depreciation allowance, gross profit and gross-profit margin.
- Net sales include rental, additional time, late fees and damage reimbursement, minus discounts, refunds and reversals. Deposit holds and releases are not revenue; a deposit withholding does not duplicate an already recognized charge.
- Estimated tax is 20% of net sales. Depreciation allowance is 1% of net rental charges after discounts, excluding late fees and damage reimbursement. Gross profit equals net sales minus estimated tax and depreciation allowance.
- The 20% and 1% rates are explicit educational assumptions, not a claim of complete tax or accounting compliance.

### API contracts and frontend behavior

- Resource endpoints provide CRUD and collections; action endpoints represent business commands such as confirm, issue, extend, replace, return and cancel.
- Collections support bounded limit/offset pagination, allow-listed sorting and domain filters. Responses include items and total count.
- Pydantic validates request shape and basic ranges. PostgreSQL remains authoritative for state-dependent business rules.
- Clients can access only their own rentals. Employees manage catalog data, operations, maintenance and global analytics.
- Access to another client's rental returns a not-found response to avoid disclosing its existence.
- Errors have a numeric HTTP status plus a structured body containing `code`, `reason`, `message` and optional `details`.
- General codes include `BAD_REQUEST`, `FORBIDDEN`, `NOT_FOUND`, `CONFLICT`, `VALIDATION_ERROR` and `INTERNAL_ERROR`. Specific reasons such as `EQUIPMENT_NOT_AVAILABLE` carry the business cause without duplicating numeric HTTP statuses.
- The client UI includes catalog and availability, draft creation with kits, a list of available promo codes, rental details and calculation, confirmation, cancellation and extension.
- The employee UI includes filtered rentals, issue, return, replacement, equipment and maintenance operations, and reports.
- The UI uses cards, tables and simple forms without animations or a separate mobile application. Demo credentials are visible on the sign-in page.

### Data, migrations, security and deployment

- Alembic manages the complete schema and at least one subsequent meaningful data-preserving migration.
- A deterministic base seed creates realistic clients, employees, equipment, tariffs, kits, promotions, rentals in different states, inspections, replacements, extensions, maintenance and financial events, exceeding 1,000 operational records in total.
- A separate parameterized generator creates at least 100,000 records for performance investigation without mixing that dataset into the ordinary demo.
- Docker Compose starts PostgreSQL, applies migrations, initializes the restricted application role, loads base data, starts the API and serves the frontend.
- Secrets are supplied through environment variables and are not committed to source control.
- The runtime application role cannot alter schema, functions or constraints and receives only required table, sequence, view and function privileges.
- One command refreshes the materialized report; separate commands run tests, large-scale generation, concurrency demonstrations and performance measurements.

## Testing Decisions

### Primary testing seam

- The primary seam is the public HTTP API backed by a real PostgreSQL instance. Tests exercise the same contracts used by React and Swagger and assert both responses and externally visible state.
- No SQLite substitution or mocking of business functions is used, because locking, exclusion constraints, PL/pgSQL, range behavior and query plans are PostgreSQL-specific.
- The React demonstration path receives a small number of end-to-end browser checks at the UI seam: sign-in, draft creation with kit and selected promo code, confirmation, employee issue/return and report display.
- Direct database tests are reserved for behavior that cannot be established reliably through HTTP alone: declarative constraint rejection, audit records, independent concurrent connections, complete rollback inspection and execution plans.
- This preserves one main functional seam while adding lower-level tests only where the database itself is the behavior under examination.

### Functional and integrity tests

- CRUD tests cover validation, filtering, sorting, pagination, ownership and role restrictions.
- Pricing tests use known timestamps and tariffs to verify started-hour rounding, 24-hour days, duration tiers, kit discounts, fixed and percentage promotions and historical snapshots.
- Availability tests cover adjacent intervals, overlapping intervals, peak concurrent demand, maintenance capacity and all-or-nothing kits.
- Lifecycle tests cover every allowed transition and reject invalid actions in each state.
- Financial tests reconcile each ledger entry, deposit settlement, cancellation compensation, insufficient deposit and outstanding balances.
- Inspection and maintenance tests cover both outcomes, required details, automatic maintenance, duplicate open maintenance and return to service after an OK inspection.
- Analytical tests use small control datasets with predetermined results. At minimum, revenue dynamics, client liabilities and financial NS/GP metrics are checked exactly; other reports receive representative assertions.
- Audit tests verify operation type, actor, timestamp and old/new values without requiring implementation-specific trigger calls.

### Atomicity and concurrency tests

- Failure is deliberately induced during issue, return and confirmation. Tests verify that no assignments, inspections, financial entries, maintenance records or state changes from the failed operation remain.
- Two independent connections compete to confirm the last available equipment capacity. Exactly one succeeds and the other receives a business conflict; no overbooking exists afterward.
- Two independent connections compete for the final promo-code use. Exactly one succeeds and the usage count never exceeds the limit.
- Competing issue/replacement operations verify that one physical item cannot receive overlapping assignments.
- Conflict responses are checked for structured API errors rather than generic internal failures.

### Performance tests

- The workload queries are type availability, active/overdue rentals and daily/category revenue.
- Each query is measured on the same generated dataset of at least 100,000 records before and after candidate indexes.
- Measurement uses EXPLAIN (ANALYZE, BUFFERS), database statistics updates, repeated runs and identical parameters.
- Results report actual execution plans, timings, buffer access and write-cost considerations. Missing speedups are retained and explained rather than replaced with invented figures.
- The repository contains reproducible measurement commands and resulting comparison tables, not hard-coded performance claims.

### Existing test conventions

- The repository currently contains no application code or test suite, so there is no prior test structure to reuse. Tests will follow pytest defaults for the backend and the Vite/React toolchain defaults for frontend checks.

## Out of Scope

- Real payment-gateway, banking or card-token integration.
- Full accounting, statutory tax calculation, fiscal receipts or jurisdiction-specific compliance.
- Actual maintenance-cost bookkeeping; depreciation and tax remain simplified report assumptions.
- Hourly calendar-date pricing, overnight calendar-day semantics or mixed hourly/daily pricing within one rental.
- Arbitrary promo-code text entry in the client UI, promo-code stacking or automatic best-promotion selection.
- Partial issue, partial return or silent substitution of an equipment type in an existing reservation.
- Independent kit prices that must be synchronized with constituent tariffs.
- Separate accountant and technician roles. A single administrator role approves employee registrations and can perform employee operations.
- A sophisticated admin CRUD frontend; complete CRUD remains available through Swagger while React prioritizes demonstration scenarios.
- Native mobile applications, complex animations, a design system, Redux or a large component framework.
- Automatic background database extensions beyond the standard PostgreSQL image; expiration is handled by an application command/worker and checked during rental actions.
- Invented benchmark results or claims of performance improvements unsupported by measured plans.

## Further Notes

- The main defense narrative is UI-first: client availability and draft, kit and promo selection, calculation, confirmation and deposit, employee issue, extension, replacement, return, damage, maintenance, settlement and reports.
- Swagger supports the explanation of individual API contracts. SQL functions are opened to explain what an endpoint does under the hood; the presenter does not need to execute a long sequence of manual SQL statements.
- Concurrency, rollback and query optimization are demonstrated through dedicated reproducible commands because Swagger cannot faithfully show simultaneous independent database sessions or before/after query plans.
- No implementation should begin until this specification has been reviewed and approved by the user.
