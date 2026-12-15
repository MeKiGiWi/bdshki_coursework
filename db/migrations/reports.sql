ALTER TABLE maintenance ADD COLUMN expected_end_at timestamptz;
ALTER TABLE equipment_items ADD COLUMN retirement_reason text;

CREATE TABLE audit_log (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    entity_name text NOT NULL,
    entity_id bigint NOT NULL,
    operation text NOT NULL,
    actor_id bigint,
    changed_at timestamptz NOT NULL DEFAULT now(),
    old_data jsonb,
    new_data jsonb
);

CREATE FUNCTION audit_change()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    INSERT INTO audit_log (entity_name, entity_id, operation, actor_id, old_data, new_data)
    VALUES (
        TG_TABLE_NAME,
        COALESCE(NEW.id, OLD.id),
        TG_OP,
        NULLIF(current_setting('app.user_id', true), '')::bigint,
        to_jsonb(OLD),
        to_jsonb(NEW)
    );

    RETURN COALESCE(NEW, OLD);
END;
$$;

CREATE TRIGGER rentals_audit
    AFTER INSERT OR UPDATE OR DELETE ON rentals
    FOR EACH ROW
    EXECUTE FUNCTION audit_change();

CREATE TRIGGER items_audit
    AFTER INSERT OR UPDATE OR DELETE ON equipment_items
    FOR EACH ROW
    EXECUTE FUNCTION audit_change();


CREATE VIEW v_rental_financial_status AS
SELECT
    r.id,
    r.client_id,
    r.status,
    r.total_amount,
    COALESCE(SUM(fe.amount) FILTER (WHERE fe.balance_type = 'rental'), 0) AS rental_balance,
    COALESCE(SUM(fe.amount) FILTER (WHERE fe.balance_type = 'deposit'), 0) AS deposit_balance
FROM rentals r
LEFT JOIN financial_entries fe ON fe.rental_id = r.id
GROUP BY r.id;


CREATE VIEW v_equipment_utilization AS
SELECT
    et.id AS equipment_type_id,
    et.name,
    COUNT(ea.id) AS assignments,
    COALESCE(
        SUM(EXTRACT(EPOCH FROM (COALESCE(ea.assigned_to, now()) - ea.assigned_from)) / 3600),
        0
    ) AS rental_hours
FROM equipment_types et
LEFT JOIN equipment_items ei ON ei.equipment_type_id = et.id
LEFT JOIN equipment_assignments ea ON ea.equipment_item_id = ei.id
GROUP BY et.id;


CREATE MATERIALIZED VIEW mv_daily_revenue AS
SELECT
    date_trunc('day', fe.created_at)::date AS day,
    c.id AS category_id,
    c.name AS category_name,
    SUM(fe.amount) FILTER (
        WHERE fe.entry_type IN (
            'rental_charge',
            'additional_charge',
            'late_fee',
            'damage_charge',
            'charge_reversal'
        )
    ) AS net_sales
FROM financial_entries fe
JOIN rentals r ON r.id = fe.rental_id
JOIN rental_positions rp ON rp.rental_id = r.id
LEFT JOIN equipment_types et ON et.id = rp.equipment_type_id
LEFT JOIN categories c ON c.id = et.category_id
GROUP BY day, c.id, c.name;

CREATE UNIQUE INDEX mv_daily_revenue_key
    ON mv_daily_revenue (day, category_id);


CREATE FUNCTION expire_rentals()
RETURNS integer
LANGUAGE plpgsql
AS $$
DECLARE
    v rentals%rowtype;
    n integer := 0;
BEGIN
    FOR v IN
        SELECT *
        FROM rentals
        WHERE status = 'confirmed'
            AND start_at < now()
        ORDER BY id
    LOOP
        PERFORM cancel_rental(v.id, v.client_id, true);
        n := n + 1;
    END LOOP;

    RETURN n;
END;
$$;