# Архитектура и модель данных

## Поток операции

React обращается к FastAPI. Маршрут проверяет JWT, роль и форму данных, после чего вызывает одну PL/pgSQL-функцию. Функция блокирует ресурсы, проверяет инварианты и изменяет все связанные таблицы одной транзакцией. Обычный CRUD каталога использует SQLAlchemy.

## ER-диаграмма

```mermaid
erDiagram
    USERS ||--o{ RENTALS : creates
    CATEGORIES ||--o{ EQUIPMENT_TYPES : groups
    EQUIPMENT_TYPES ||--o{ EQUIPMENT_ITEMS : instantiates
    EQUIPMENT_TYPES ||--o{ TARIFF_RULES : prices
    RENTALS ||--o{ RENTAL_POSITIONS : contains
    RENTAL_POSITIONS ||--o{ REQUIRED_EQUIPMENT : expands
    EQUIPMENT_TYPES ||--o{ REQUIRED_EQUIPMENT : reserves
    KITS ||--o{ KIT_ITEMS : defines
    EQUIPMENT_TYPES ||--o{ KIT_ITEMS : includes
    KITS ||--o{ RENTAL_POSITIONS : ordered_as
    PROMO_CODES ||--o{ RENTALS : discounts
    RENTALS ||--o{ FINANCIAL_ENTRIES : settles
    REQUIRED_EQUIPMENT ||--o{ EQUIPMENT_ASSIGNMENTS : issued_as
    EQUIPMENT_ITEMS ||--o{ EQUIPMENT_ASSIGNMENTS : assigned
    EQUIPMENT_ASSIGNMENTS ||--o{ INSPECTIONS : inspected
    EQUIPMENT_ITEMS ||--o{ MAINTENANCE : serviced
    RENTALS ||--o{ RENTAL_EXTENSIONS : extended
    EQUIPMENT_ASSIGNMENTS ||--o{ EQUIPMENT_REPLACEMENTS : old
    EQUIPMENT_ASSIGNMENTS ||--o{ EQUIPMENT_REPLACEMENTS : new
```

## Функциональные зависимости и 3НФ

- `users.id → email, full_name, password_hash, role`; email альтернативный ключ.
- `categories.id → name, description, is_active`.
- `equipment_types.id → category_id, name, rates, late_fee, deposit`.
- `equipment_items.id → equipment_type_id, inventory_number, status`; инвентарный номер уникален.
- `tariff_rules.id → equipment_type_id, pricing_mode, duration range, rate`.
- `rentals.id → client_id, interval, status, pricing_mode, promo, snapshots of totals`.
- `rental_positions.id → rental_id, equipment type or kit, quantity`.
- `required_equipment.id → position, equipment_type, quantity, applied tariff, amount`.
- Остальные исторические сущности имеют собственный суррогатный ключ и атрибуты только одного факта: назначения, осмотра, финансовой операции, обслуживания, продления или замены.

Атрибуты зависят от ключа, а не от других неключевых атрибутов. Снимки тарифов, состава комплекта и сумм — сознательная историческая фиксация, а не денормализация текущего справочника. Доступность не хранится, а вычисляется из мощности и интервалов.

## Целостность и конкурентность

- Положительные суммы и количества, корректные интервалы и осмотры проверяются CHECK.
- Тарифные диапазоны и пересекающиеся назначения единицы запрещены EXCLUDE на GiST.
- Частичный UNIQUE допускает только одно открытое обслуживание единицы.
- Подтверждение блокирует типы в порядке ID и повторно считает пиковую загрузку.
- Промокод блокируется при подтверждении; повторное использование и лимит проверяются внутри транзакции.
- Финансовый журнал append-only. Аудит аренд и единиц хранит OLD/NEW JSONB и актора.
- ON DELETE RESTRICT сохраняет историю; позиции черновика каскадно удаляются вместе с полным пересчётом.

## Демонстрационные сценарии

1. Клиент проверяет доступность, создаёт черновик с комплектом и промокодом.
2. Подтверждение показывает расчёт и залог, сотрудник выдаёт конкретные единицы.
3. Продление добавляет оплату, замена создаёт новое назначение и осмотры.
4. Возврат фиксирует просрочку/ущерб и распределяет залог.
5. Отчёты показывают операционную статистику, NS и GP.
6. Отдельная команда гонки доказывает, что два подтверждения не резервируют последнюю единицу дважды.
