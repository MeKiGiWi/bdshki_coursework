CREATE EXTENSION IF NOT EXISTS btree_gist;

CREATE TABLE tariff_rules (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    equipment_type_id bigint NOT NULL REFERENCES equipment_types(id) ON DELETE RESTRICT,
    pricing_mode text NOT NULL CHECK (pricing_mode IN ('hourly', 'daily')),
    min_hours integer NOT NULL CHECK (min_hours > 0),
    max_hours integer CHECK (max_hours IS NULL OR max_hours > min_hours),
    rate numeric(12,2) NOT NULL CHECK (rate > 0),
    EXCLUDE USING gist (equipment_type_id WITH =, pricing_mode WITH =, int4range(min_hours, max_hours) WITH &&)
);

CREATE TABLE kits (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text UNIQUE NOT NULL,
    description text,
    discount_percent numeric(5,2) NOT NULL DEFAULT 0 CHECK (discount_percent BETWEEN 0 AND 100),
    is_active boolean NOT NULL DEFAULT true
);

CREATE TABLE kit_items (
    kit_id bigint NOT NULL REFERENCES kits(id) ON DELETE CASCADE,
    equipment_type_id bigint NOT NULL REFERENCES equipment_types(id) ON DELETE RESTRICT,
    quantity integer NOT NULL CHECK (quantity > 0),
    PRIMARY KEY (kit_id, equipment_type_id)
);

CREATE TABLE promo_codes (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code text UNIQUE NOT NULL,
    description text NOT NULL,
    discount_type text NOT NULL CHECK (discount_type IN ('percent', 'fixed')),
    discount_value numeric(12,2) NOT NULL CHECK (discount_value > 0),
    valid_from timestamptz NOT NULL,
    valid_until timestamptz NOT NULL,
    usage_limit integer CHECK (usage_limit IS NULL OR usage_limit > 0),
    is_active boolean NOT NULL DEFAULT true,
    CHECK (valid_until > valid_from),
    CHECK (discount_type <> 'percent' OR discount_value <= 100)
);

CREATE TABLE rentals (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    client_id bigint NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    status text NOT NULL DEFAULT 'created' CHECK (status IN ('created', 'confirmed', 'active',
                                                             'completed', 'cancelled', 'expired')),
    start_at timestamptz NOT NULL,
    end_at timestamptz NOT NULL,
    pricing_mode text NOT NULL CHECK (pricing_mode IN ('hourly', 'daily')),
    promo_code_id bigint REFERENCES promo_codes(id) ON DELETE RESTRICT,
    subtotal numeric(12,2) NOT NULL DEFAULT 0 CHECK (subtotal >= 0),
    discount_amount numeric(12,2) NOT NULL DEFAULT 0 CHECK (discount_amount >= 0),
    total_amount numeric(12,2) NOT NULL DEFAULT 0 CHECK (total_amount >= 0),
    deposit_amount numeric(12,2) NOT NULL DEFAULT 0 CHECK (deposit_amount >= 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK (end_at > start_at)
);

CREATE TABLE rental_positions (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    rental_id bigint NOT NULL REFERENCES rentals(id) ON DELETE CASCADE,
    equipment_type_id bigint REFERENCES equipment_types(id) ON DELETE RESTRICT,
    kit_id bigint REFERENCES kits(id) ON DELETE RESTRICT,
    kit_name_snapshot text,
    kit_discount_percent numeric(5,2) NOT NULL DEFAULT 0,
    quantity integer NOT NULL CHECK (quantity > 0),
    CHECK ((equipment_type_id IS NULL) <> (kit_id IS NULL))
);

CREATE TABLE required_equipment (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    rental_position_id bigint NOT NULL REFERENCES rental_positions(id) ON DELETE CASCADE,
    equipment_type_id bigint NOT NULL REFERENCES equipment_types(id) ON DELETE RESTRICT,
    quantity integer NOT NULL CHECK (quantity > 0),
    tariff_rule_id bigint REFERENCES tariff_rules(id) ON DELETE RESTRICT,
    unit_price numeric(12,2) NOT NULL CHECK (unit_price >= 0),
    line_amount numeric(12,2) NOT NULL CHECK (line_amount >= 0)
);

CREATE INDEX required_equipment_type_idx ON required_equipment(equipment_type_id);
CREATE INDEX rentals_client_status_idx ON rentals(client_id, status);
CREATE INDEX rentals_interval_idx ON rentals USING gist(tstzrange(start_at, end_at, '[)'));

CREATE TABLE financial_entries (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    rental_id bigint NOT NULL REFERENCES rentals(id) ON DELETE RESTRICT,
    balance_type text NOT NULL CHECK (balance_type IN ('rental', 'deposit')),
    entry_type text NOT NULL CHECK (entry_type IN ('rental_charge', 'additional_charge', 'late_fee',
                                                   'damage_charge', 'payment', 'payment_refund',
                                                   'charge_reversal', 'deposit_hold', 'deposit_withhold',
                                                   'deposit_release')),
    amount numeric(12,2) NOT NULL CHECK (amount <> 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    comment text
);

CREATE INDEX financial_entries_rental_idx ON financial_entries(rental_id, balance_type);

CREATE TABLE equipment_assignments (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    required_equipment_id bigint NOT NULL REFERENCES required_equipment(id) ON DELETE RESTRICT,
    equipment_item_id bigint NOT NULL REFERENCES equipment_items(id) ON DELETE RESTRICT,
    assigned_from timestamptz NOT NULL DEFAULT now(),
    assigned_to timestamptz,
    CHECK (assigned_to IS NULL OR assigned_to > assigned_from),
    EXCLUDE USING gist (equipment_item_id WITH =, tstzrange(assigned_from, assigned_to, '[)') WITH &&)
);

CREATE INDEX assignments_item_idx ON equipment_assignments(equipment_item_id, assigned_to);

CREATE TABLE inspections (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    assignment_id bigint NOT NULL REFERENCES equipment_assignments(id) ON DELETE RESTRICT,
    kind text NOT NULL CHECK (kind IN ('issue', 'replacement', 'return', 'maintenance')),
    outcome text NOT NULL CHECK (outcome IN ('ok', 'damaged')),
    comment text,
    damage_amount numeric(12,2),
    inspected_by bigint NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK ((outcome = 'damaged' AND comment IS NOT NULL AND damage_amount >= 0)
           OR (outcome = 'ok' AND comment IS NULL AND damage_amount IS NULL))
);

CREATE TABLE maintenance (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    equipment_item_id bigint NOT NULL REFERENCES equipment_items(id) ON DELETE RESTRICT,
    reason text NOT NULL,
    started_at timestamptz NOT NULL DEFAULT now(),
    ended_at timestamptz
);

CREATE UNIQUE INDEX one_open_maintenance ON maintenance(equipment_item_id) WHERE ended_at IS NULL;

CREATE TABLE rental_extensions (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    rental_id bigint NOT NULL REFERENCES rentals(id) ON DELETE RESTRICT,
    old_end_at timestamptz NOT NULL,
    new_end_at timestamptz NOT NULL,
    additional_amount numeric(12,2) NOT NULL CHECK (additional_amount >= 0),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE equipment_replacements (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    old_assignment_id bigint NOT NULL REFERENCES equipment_assignments(id) ON DELETE RESTRICT,
    new_assignment_id bigint NOT NULL REFERENCES equipment_assignments(id) ON DELETE RESTRICT,
    reason text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

-- Рассчитывает доступное количество оборудования на заданный период.
CREATE FUNCTION available_quantity(
    p_type_id bigint,
    p_start timestamptz,
    p_end timestamptz,
    p_exclude_rental bigint DEFAULT NULL
)
RETURNS integer LANGUAGE sql STABLE AS $$
    WITH boundaries AS (
        SELECT r.start_at AS point
        FROM rentals r
        JOIN rental_positions rp ON rp.rental_id = r.id
        JOIN required_equipment re ON re.rental_position_id = rp.id
        WHERE re.equipment_type_id = p_type_id
            AND r.status IN ('confirmed', 'active')
            AND r.id IS DISTINCT FROM p_exclude_rental
            AND r.start_at < p_end
            AND r.end_at > p_start
        UNION
        SELECT p_start
    ),
    demand AS (
        SELECT
            b.point,
            COALESCE(
                sum(CASE
                    WHEN r.start_at <= b.point AND r.end_at > b.point THEN re.quantity
                    ELSE 0
                END),
                0
            ) AS used
        FROM boundaries b
        LEFT JOIN rentals r ON r.status IN ('confirmed', 'active')
                               AND r.id IS DISTINCT FROM p_exclude_rental
        LEFT JOIN rental_positions rp ON rp.rental_id = r.id
        LEFT JOIN required_equipment re ON re.rental_position_id = rp.id
                                           AND re.equipment_type_id = p_type_id
        GROUP BY b.point
    )
    SELECT (
        SELECT count(*)
        FROM equipment_items
        WHERE equipment_type_id = p_type_id
            AND status IN ('available', 'rented')
    )::int
        - COALESCE((SELECT max(used)::int FROM demand), 0)
$$;

-- Создаёт или обновляет черновик аренды, рассчитывает стоимость и залог.
CREATE FUNCTION save_draft(
    p_client_id bigint,
    p_start timestamptz,
    p_end timestamptz,
    p_mode text,
    p_positions jsonb,
    p_promo_code_id bigint DEFAULT NULL,
    p_rental_id bigint DEFAULT NULL
)
RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE
    v_rental_id bigint;
    v_position jsonb;
    v_position_id bigint;
    v_item jsonb;
    v_type_id bigint;
    v_quantity integer;
    v_kit record;
    v_tariff tariff_rules%rowtype;
    v_hours numeric;
    v_units integer;
    v_line numeric(12,2);
    v_subtotal numeric(12,2) := 0;
    v_deposit numeric(12,2) := 0;
    v_discount numeric(12,2) := 0;
    v_promo promo_codes%rowtype;
BEGIN
    IF p_end <= p_start OR p_start < now() - interval '5 minutes' THEN
        RAISE EXCEPTION 'INVALID_INTERVAL';
    END IF;
    IF p_mode NOT IN ('hourly', 'daily') OR jsonb_array_length(p_positions) = 0 THEN
        RAISE EXCEPTION 'INVALID_DRAFT';
    END IF;

    v_hours := extract(epoch FROM p_end - p_start) / 3600;
    v_units := CASE
        WHEN p_mode = 'hourly' THEN ceil(v_hours)
        ELSE ceil(v_hours / 24)
    END;

    IF p_rental_id IS NULL THEN
        INSERT INTO rentals (client_id, start_at, end_at, pricing_mode, promo_code_id)
        VALUES (p_client_id, p_start, p_end, p_mode, p_promo_code_id)
        RETURNING id INTO v_rental_id;
    ELSE
        UPDATE rentals
        SET start_at = p_start,
            end_at = p_end,
            pricing_mode = p_mode,
            promo_code_id = p_promo_code_id,
            updated_at = now()
        WHERE id = p_rental_id
            AND client_id = p_client_id
            AND status = 'created'
        RETURNING id INTO v_rental_id;

        IF v_rental_id IS NULL THEN
            RAISE EXCEPTION 'RENTAL_NOT_EDITABLE';
        END IF;

        DELETE FROM rental_positions
        WHERE rental_id = v_rental_id;
    END IF;

    FOR v_position IN
        SELECT *
        FROM jsonb_array_elements(p_positions)
    LOOP
        v_quantity := (v_position ->> 'quantity')::int;

        IF v_quantity <= 0 THEN
            RAISE EXCEPTION 'INVALID_QUANTITY';
        END IF;

        IF v_position ? 'kit_id' THEN
            SELECT * INTO v_kit
            FROM kits
            WHERE id = (v_position ->> 'kit_id')::bigint
                AND is_active;

            IF NOT FOUND THEN
                RAISE EXCEPTION 'KIT_NOT_FOUND';
            END IF;

            INSERT INTO rental_positions (
                rental_id,
                kit_id,
                kit_name_snapshot,
                kit_discount_percent,
                quantity
            )
            VALUES (v_rental_id, v_kit.id, v_kit.name, v_kit.discount_percent, v_quantity)
            RETURNING id INTO v_position_id;

            FOR v_item IN
                SELECT jsonb_build_object(
                    'equipment_type_id',
                    ki.equipment_type_id,
                    'quantity',
                    ki.quantity * v_quantity
                )
                FROM kit_items ki
                WHERE ki.kit_id = v_kit.id
            LOOP
                v_type_id := (v_item ->> 'equipment_type_id')::bigint;
                v_quantity := (v_item ->> 'quantity')::int;

                SELECT * INTO v_tariff
                FROM tariff_rules
                WHERE equipment_type_id = v_type_id
                    AND pricing_mode = p_mode
                    AND v_hours >= min_hours
                    AND (max_hours IS NULL OR v_hours < max_hours);

                IF NOT FOUND THEN
                    RAISE EXCEPTION 'TARIFF_NOT_FOUND';
                END IF;

                v_line := round(
                    v_tariff.rate * v_units * v_quantity * (1 - v_kit.discount_percent / 100),
                    2
                );

                INSERT INTO required_equipment
                VALUES (
                    DEFAULT,
                    v_position_id,
                    v_type_id,
                    v_quantity,
                    v_tariff.id,
                    v_tariff.rate,
                    v_line
                );

                v_subtotal := v_subtotal + v_line;
                v_deposit := v_deposit + v_quantity * (
                    SELECT deposit
                    FROM equipment_types
                    WHERE id = v_type_id
                );
            END LOOP;
        ELSE
            v_type_id := (v_position ->> 'equipment_type_id')::bigint;

            SELECT * INTO v_tariff
            FROM tariff_rules
            WHERE equipment_type_id = v_type_id
                AND pricing_mode = p_mode
                AND v_hours >= min_hours
                AND (max_hours IS NULL OR v_hours < max_hours);

            IF NOT FOUND THEN
                RAISE EXCEPTION 'TARIFF_NOT_FOUND';
            END IF;

            v_line := v_tariff.rate * v_units * v_quantity;

            INSERT INTO rental_positions (rental_id, equipment_type_id, quantity)
            VALUES (v_rental_id, v_type_id, v_quantity)
            RETURNING id INTO v_position_id;

            INSERT INTO required_equipment
            VALUES (
                DEFAULT,
                v_position_id,
                v_type_id,
                v_quantity,
                v_tariff.id,
                v_tariff.rate,
                v_line
            );

            v_subtotal := v_subtotal + v_line;
            v_deposit := v_deposit + v_quantity * (
                SELECT deposit
                FROM equipment_types
                WHERE id = v_type_id
            );
        END IF;
    END LOOP;

    IF p_promo_code_id IS NOT NULL THEN
        SELECT * INTO v_promo
        FROM promo_codes
        WHERE id = p_promo_code_id
            AND is_active
            AND valid_from <= now()
            AND valid_until > now();

        IF NOT FOUND THEN
            RAISE EXCEPTION 'PROMO_NOT_AVAILABLE';
        END IF;

        IF EXISTS (
            SELECT 1
            FROM rentals
            WHERE client_id = p_client_id
                AND promo_code_id = p_promo_code_id
                AND status IN ('confirmed', 'active', 'completed')
                AND id <> v_rental_id
        ) THEN
            RAISE EXCEPTION 'PROMO_ALREADY_USED';
        END IF;

        v_discount := least(
            v_subtotal,
            CASE
                WHEN v_promo.discount_type = 'percent'
                    THEN round(v_subtotal * v_promo.discount_value / 100, 2)
                ELSE v_promo.discount_value
            END
        );
    END IF;

    UPDATE rentals
    SET subtotal = v_subtotal,
        discount_amount = v_discount,
        total_amount = v_subtotal - v_discount,
        deposit_amount = v_deposit,
        updated_at = now()
    WHERE id = v_rental_id;

    RETURN v_rental_id;
END
$$;

-- Подтверждает аренду после проверки наличия оборудования и промокода.
CREATE FUNCTION confirm_rental(
    p_rental_id bigint,
    p_client_id bigint
)
RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE
    v_rental rentals%rowtype;
    v_line record;
    v_usage integer;
    v_balance numeric;
BEGIN
    SELECT * INTO v_rental
    FROM rentals
    WHERE id = p_rental_id
        AND client_id = p_client_id
        AND status = 'created'
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'RENTAL_NOT_EDITABLE';
    END IF;

    PERFORM 1
    FROM equipment_types
    WHERE id IN (SELECT re.equipment_type_id
                 FROM required_equipment re
                 JOIN rental_positions rp ON rp.id = re.rental_position_id
                 WHERE rp.rental_id = p_rental_id)
    ORDER BY id
    FOR UPDATE;

    IF v_rental.promo_code_id IS NOT NULL THEN
        PERFORM 1
        FROM promo_codes
        WHERE id = v_rental.promo_code_id
        FOR UPDATE;
    END IF;

    FOR v_line IN
        SELECT
            re.equipment_type_id,
            sum(re.quantity)::int AS quantity
        FROM required_equipment re
        JOIN rental_positions rp ON rp.id = re.rental_position_id
        WHERE rp.rental_id = p_rental_id
        GROUP BY re.equipment_type_id
    LOOP
        v_usage := available_quantity(
            v_line.equipment_type_id,
            v_rental.start_at,
            v_rental.end_at,
            p_rental_id
        );

        IF v_usage < v_line.quantity THEN
            RAISE EXCEPTION 'EQUIPMENT_NOT_AVAILABLE';
        END IF;
    END LOOP;

    IF v_rental.promo_code_id IS NOT NULL THEN
        SELECT count(*) INTO v_usage
        FROM rentals
        WHERE promo_code_id = v_rental.promo_code_id
            AND status IN ('confirmed', 'active', 'completed');

        IF (SELECT usage_limit
            FROM promo_codes
            WHERE id = v_rental.promo_code_id) <= v_usage
            OR EXISTS (
                SELECT 1
                FROM rentals
                WHERE client_id = p_client_id
                    AND promo_code_id = v_rental.promo_code_id
                    AND status IN ('confirmed', 'active', 'completed')
            )
        THEN
            RAISE EXCEPTION 'PROMO_NOT_AVAILABLE';
        END IF;
    END IF;

    UPDATE rentals
    SET status = 'confirmed',
        updated_at = now()
    WHERE id = p_rental_id;

    IF v_rental.total_amount > 0 THEN
        INSERT INTO financial_entries (rental_id, balance_type, entry_type, amount)
        VALUES
            (p_rental_id, 'rental', 'rental_charge', v_rental.total_amount),
            (p_rental_id, 'rental', 'payment', -v_rental.total_amount);
    END IF;

    IF v_rental.deposit_amount > 0 THEN
        INSERT INTO financial_entries (rental_id, balance_type, entry_type, amount)
        VALUES (p_rental_id, 'deposit', 'deposit_hold', v_rental.deposit_amount);
    END IF;

    RETURN p_rental_id;
END
$$;

-- Отменяет аренду или отмечает её просроченной, оформляет возврат средств.
CREATE FUNCTION cancel_rental(
    p_rental_id bigint,
    p_client_id bigint,
    p_expired boolean DEFAULT false
)
RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE
    v_rental rentals%rowtype;
    v_deposit numeric;
BEGIN
    SELECT * INTO v_rental
    FROM rentals
    WHERE id = p_rental_id
        AND client_id = p_client_id
        AND status IN ('created', 'confirmed')
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'RENTAL_NOT_CANCELLABLE';
    END IF;

    IF v_rental.status = 'confirmed' THEN
        IF v_rental.total_amount > 0 THEN
            INSERT INTO financial_entries (rental_id, balance_type, entry_type, amount)
            VALUES
                (p_rental_id, 'rental', 'charge_reversal', -v_rental.total_amount),
                (p_rental_id, 'rental', 'payment_refund', v_rental.total_amount);
        END IF;

        SELECT COALESCE(sum(amount), 0) INTO v_deposit
        FROM financial_entries
        WHERE rental_id = p_rental_id AND balance_type = 'deposit';

        IF v_deposit > 0 THEN
            INSERT INTO financial_entries (rental_id, balance_type, entry_type, amount)
            VALUES (p_rental_id, 'deposit', 'deposit_release', -v_deposit);
        END IF;
    END IF;

    UPDATE rentals
    SET status = CASE
            WHEN p_expired THEN 'expired'
            ELSE 'cancelled'
        END,
        updated_at = now()
    WHERE id = p_rental_id;

    RETURN p_rental_id;
END
$$;

-- Назначает конкретные экземпляры оборудования и переводит аренду в активную.
CREATE FUNCTION issue_rental(
    p_rental_id bigint,
    p_employee_id bigint
)
RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE
    v_required record;
    v_item bigint;
    v_assignment bigint;
    n integer;
BEGIN
    PERFORM 1
    FROM rentals
    WHERE id = p_rental_id
        AND status = 'confirmed'
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'RENTAL_NOT_ISSUABLE';
    END IF;

    FOR v_required IN
        SELECT re.*
        FROM required_equipment re
        JOIN rental_positions rp ON rp.id = re.rental_position_id
        WHERE rp.rental_id = p_rental_id
        ORDER BY re.id
    LOOP
        FOR n IN 1..v_required.quantity LOOP
            SELECT id INTO v_item
            FROM equipment_items
            WHERE equipment_type_id = v_required.equipment_type_id
                AND status = 'available'
            ORDER BY id
            FOR UPDATE
            SKIP LOCKED
            LIMIT 1;

            IF v_item IS NULL THEN
                RAISE EXCEPTION 'EQUIPMENT_NOT_AVAILABLE';
            END IF;

            INSERT INTO equipment_assignments (required_equipment_id, equipment_item_id)
            VALUES (v_required.id, v_item)
            RETURNING id INTO v_assignment;

            INSERT INTO inspections (assignment_id, kind, outcome, inspected_by)
            VALUES (v_assignment, 'issue', 'ok', p_employee_id);

            UPDATE equipment_items
            SET status = 'rented'
            WHERE id = v_item;
        END LOOP;
    END LOOP;

    UPDATE rentals
    SET status = 'active',
        updated_at = now()
    WHERE id = p_rental_id;

    RETURN p_rental_id;
END
$$;

-- Продлевает активную аренду и рассчитывает доплату.
CREATE FUNCTION extend_rental(
    p_rental_id bigint,
    p_client_id bigint,
    p_new_end timestamptz
)
RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE
    v_rental rentals%rowtype;
    v_line record;
    v_new_total numeric := 0;
    v_hours numeric;
    v_units int;
BEGIN
    SELECT * INTO v_rental
    FROM rentals
    WHERE id = p_rental_id
        AND client_id = p_client_id
        AND status = 'active'
    FOR UPDATE;

    IF NOT FOUND OR p_new_end <= v_rental.end_at THEN
        RAISE EXCEPTION 'RENTAL_NOT_EXTENDABLE';
    END IF;

    v_hours := extract(epoch FROM p_new_end - v_rental.start_at) / 3600;
    v_units := CASE
        WHEN v_rental.pricing_mode = 'hourly' THEN ceil(v_hours)
        ELSE ceil(v_hours / 24)
    END;

    FOR v_line IN
        SELECT *
        FROM required_equipment re
        JOIN rental_positions rp ON rp.id = re.rental_position_id
        WHERE rp.rental_id = p_rental_id
    LOOP
        IF available_quantity(
            v_line.equipment_type_id,
            v_rental.end_at,
            p_new_end,
            p_rental_id
        ) < v_line.quantity THEN
            RAISE EXCEPTION 'EQUIPMENT_NOT_AVAILABLE';
        END IF;

        v_new_total := v_new_total
            + v_line.unit_price * v_units * v_line.quantity
                * (1 - v_line.kit_discount_percent / 100);
    END LOOP;

    v_new_total := round(
        v_new_total * (1 - COALESCE((
            SELECT CASE
                WHEN discount_type = 'percent' THEN discount_value / 100
                ELSE 0
            END
            FROM promo_codes
            WHERE id = v_rental.promo_code_id
        ), 0)),
        2
    );

    IF v_rental.promo_code_id IS NOT NULL
        AND (SELECT discount_type FROM promo_codes WHERE id = v_rental.promo_code_id) = 'fixed'
    THEN
        v_new_total := greatest(
            0,
            v_new_total - (
                SELECT discount_value
                FROM promo_codes
                WHERE id = v_rental.promo_code_id
            )
        );
    END IF;

    v_new_total := greatest(0, v_new_total - v_rental.total_amount);

    INSERT INTO rental_extensions (rental_id, old_end_at, new_end_at, additional_amount)
    VALUES (p_rental_id, v_rental.end_at, p_new_end, v_new_total);

    UPDATE rentals
    SET end_at = p_new_end,
        total_amount = total_amount + v_new_total,
        updated_at = now()
    WHERE id = p_rental_id;

    IF v_new_total > 0 THEN
        INSERT INTO financial_entries (rental_id, balance_type, entry_type, amount)
        VALUES
            (p_rental_id, 'rental', 'additional_charge', v_new_total),
            (p_rental_id, 'rental', 'payment', -v_new_total);
    END IF;

    RETURN p_rental_id;
END
$$;

-- Заменяет выданное оборудование, фиксирует осмотр и возможный ущерб.
CREATE FUNCTION replace_equipment(
    p_assignment_id bigint,
    p_new_item_id bigint,
    p_employee_id bigint,
    p_outcome text,
    p_comment text,
    p_damage numeric,
    p_reason text
)
RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE
    v_old equipment_assignments%rowtype;
    v_type bigint;
    v_new_assignment bigint;
BEGIN
    SELECT * INTO v_old
    FROM equipment_assignments
    WHERE id = p_assignment_id
        AND assigned_to IS NULL
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'ASSIGNMENT_NOT_FOUND';
    END IF;

    SELECT equipment_type_id INTO v_type
    FROM equipment_items
    WHERE id = v_old.equipment_item_id;

    PERFORM 1
    FROM equipment_items
    WHERE id = p_new_item_id
        AND equipment_type_id = v_type
        AND status = 'available'
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'EQUIPMENT_NOT_AVAILABLE';
    END IF;

    UPDATE equipment_assignments
    SET assigned_to = now()
    WHERE id = p_assignment_id;

    INSERT INTO equipment_assignments (required_equipment_id, equipment_item_id)
    VALUES (v_old.required_equipment_id, p_new_item_id)
    RETURNING id INTO v_new_assignment;

    INSERT INTO inspections (assignment_id, kind, outcome, comment, damage_amount, inspected_by)
    VALUES
        (p_assignment_id, 'replacement', p_outcome, p_comment, p_damage, p_employee_id),
        (v_new_assignment, 'issue', 'ok', NULL, NULL, p_employee_id);

    UPDATE equipment_items
    SET status = CASE
        WHEN p_outcome = 'damaged' THEN 'maintenance'
        ELSE 'available'
    END
    WHERE id = v_old.equipment_item_id;

    UPDATE equipment_items
    SET status = 'rented'
    WHERE id = p_new_item_id;

    IF p_outcome = 'damaged' THEN
        INSERT INTO maintenance (equipment_item_id, reason)
        VALUES (v_old.equipment_item_id, p_reason);

        IF p_damage > 0 THEN
            INSERT INTO financial_entries (rental_id, balance_type, entry_type, amount, comment)
            SELECT rp.rental_id, 'rental', 'damage_charge', p_damage, 'Ущерб при замене'
            FROM required_equipment re
            JOIN rental_positions rp ON rp.id = re.rental_position_id
            WHERE re.id = v_old.required_equipment_id;
        END IF;
    END IF;

    INSERT INTO equipment_replacements (old_assignment_id, new_assignment_id, reason)
    VALUES (p_assignment_id, v_new_assignment, p_reason);

    RETURN v_new_assignment;
END
$$;

-- Оформляет возврат, начисляет штрафы и ущерб, рассчитывает возврат залога.
CREATE FUNCTION return_rental(
    p_rental_id bigint,
    p_employee_id bigint,
    p_inspections jsonb
)
RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE
    v_rental rentals%rowtype;
    v_assignment record;
    v_inspection jsonb;
    v_hours int;
    v_extra numeric := 0;
    v_late numeric;
    v_damage numeric := 0;
    v_debt numeric;
    v_deposit numeric;
    v_withhold numeric;
BEGIN
    SELECT * INTO v_rental
    FROM rentals
    WHERE id = p_rental_id
        AND status = 'active'
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'RENTAL_NOT_RETURNABLE';
    END IF;

    v_hours := greatest(0, ceil(extract(epoch FROM now() - v_rental.end_at) / 3600));
    v_late := 0;

    FOR v_assignment IN
        SELECT ea.*, re.equipment_type_id, re.unit_price
        FROM equipment_assignments ea
        JOIN required_equipment re ON re.id = ea.required_equipment_id
        JOIN rental_positions rp ON rp.id = re.rental_position_id
        WHERE rp.rental_id = p_rental_id
            AND ea.assigned_to IS NULL
        ORDER BY ea.id
    LOOP
        SELECT value INTO v_inspection
        FROM jsonb_array_elements(p_inspections)
        WHERE (value ->> 'assignment_id')::bigint = v_assignment.id;

        IF v_inspection IS NULL THEN
            RAISE EXCEPTION 'INSPECTION_REQUIRED';
        END IF;

        INSERT INTO inspections (assignment_id, kind, outcome, comment, damage_amount, inspected_by)
        VALUES (
            v_assignment.id,
            'return',
            v_inspection ->> 'outcome',
            v_inspection ->> 'comment',
            (v_inspection ->> 'damage_amount')::numeric,
            p_employee_id
        );

        v_damage := v_damage + COALESCE((v_inspection ->> 'damage_amount')::numeric, 0);

        UPDATE equipment_assignments
        SET assigned_to = now()
        WHERE id = v_assignment.id;

        UPDATE equipment_items
        SET status = CASE
            WHEN v_inspection ->> 'outcome' = 'damaged' THEN 'maintenance'
            ELSE 'available'
        END
        WHERE id = v_assignment.equipment_item_id;

        IF v_inspection ->> 'outcome' = 'damaged' THEN
            INSERT INTO maintenance (equipment_item_id, reason)
            VALUES (
                v_assignment.equipment_item_id,
                COALESCE(v_inspection ->> 'comment', 'Повреждение')
            );
        END IF;

        v_extra := v_extra + (CASE
            WHEN v_rental.pricing_mode = 'hourly' THEN v_hours
            ELSE ceil(v_hours / 24.0)
        END) * v_assignment.unit_price;

        v_late := v_late + v_hours * (
            SELECT late_fee_per_hour
            FROM equipment_types
            WHERE id = v_assignment.equipment_type_id
        );
    END LOOP;

    IF v_hours > 0 THEN
        INSERT INTO financial_entries (rental_id, balance_type, entry_type, amount, comment)
        VALUES
            (p_rental_id, 'rental', 'additional_charge', v_extra, 'Дополнительное время'),
            (p_rental_id, 'rental', 'late_fee', v_late, 'Штраф за просрочку');
    END IF;

    IF v_damage > 0 THEN
        INSERT INTO financial_entries (rental_id, balance_type, entry_type, amount)
        VALUES (p_rental_id, 'rental', 'damage_charge', v_damage);
    END IF;

    SELECT COALESCE(sum(amount), 0) INTO v_debt
    FROM financial_entries
    WHERE rental_id = p_rental_id
        AND balance_type = 'rental';

    SELECT COALESCE(sum(amount), 0) INTO v_deposit
    FROM financial_entries
    WHERE rental_id = p_rental_id
        AND balance_type = 'deposit';

    v_withhold := least(greatest(v_debt, 0), v_deposit);

    IF v_withhold > 0 THEN
        INSERT INTO financial_entries (rental_id, balance_type, entry_type, amount)
        VALUES (p_rental_id, 'deposit', 'deposit_withhold', -v_withhold);
    END IF;

    IF v_deposit - v_withhold > 0 THEN
        INSERT INTO financial_entries (rental_id, balance_type, entry_type, amount)
        VALUES (p_rental_id, 'deposit', 'deposit_release', -(v_deposit - v_withhold));
    END IF;

    UPDATE rentals
    SET status = 'completed',
        updated_at = now()
    WHERE id = p_rental_id;

    RETURN p_rental_id;
END
$$;

-- Отправляет доступное оборудование на обслуживание с проверкой бронирований.
CREATE FUNCTION open_maintenance(
    p_item_id bigint,
    p_reason text,
    p_expected timestamptz DEFAULT NULL
)
RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE
    v_id bigint;
    v_type bigint;
BEGIN
    SELECT equipment_type_id INTO v_type
    FROM equipment_items
    WHERE id = p_item_id;

    IF EXISTS (
        SELECT 1
        FROM rentals r
        JOIN rental_positions rp ON rp.rental_id = r.id
        JOIN required_equipment re ON re.rental_position_id = rp.id
        WHERE re.equipment_type_id = v_type
            AND r.status = 'confirmed'
            AND r.start_at < COALESCE(p_expected, now() + interval '1 day')
            AND r.end_at > now()
            AND available_quantity(v_type, greatest(r.start_at, now()), r.end_at) < 1
    ) THEN
        RAISE EXCEPTION 'MAINTENANCE_BLOCKS_CONFIRMED_RENTAL';
    END IF;

    UPDATE equipment_items
    SET status = 'maintenance'
    WHERE id = p_item_id
        AND status = 'available';

    IF NOT FOUND THEN
        RAISE EXCEPTION 'EQUIPMENT_NOT_AVAILABLE';
    END IF;

    INSERT INTO maintenance (equipment_item_id, reason, expected_end_at)
    VALUES (p_item_id, p_reason, p_expected)
    RETURNING id INTO v_id;

    RETURN v_id;
END
$$;

-- Завершает обслуживание, фиксирует осмотр и возвращает оборудование в прокат.
CREATE FUNCTION finish_maintenance(
    p_maintenance_id bigint,
    p_employee_id bigint,
    p_assignment_id bigint
)
RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE
    v_item bigint;
BEGIN
    UPDATE maintenance
    SET ended_at = now()
    WHERE id = p_maintenance_id
        AND ended_at IS NULL
    RETURNING equipment_item_id INTO v_item;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'MAINTENANCE_NOT_FOUND';
    END IF;

    INSERT INTO inspections (assignment_id, kind, outcome, inspected_by)
    VALUES (p_assignment_id, 'maintenance', 'ok', p_employee_id);

    UPDATE equipment_items
    SET status = 'available'
    WHERE id = v_item;

    RETURN p_maintenance_id;
END
$$;

-- Запрещает изменение и удаление финансовых записей.
CREATE FUNCTION prevent_ledger_change()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'FINANCIAL_LEDGER_IMMUTABLE';
END
$$;

CREATE TRIGGER financial_entries_immutable
BEFORE UPDATE OR DELETE ON financial_entries
FOR EACH ROW
EXECUTE FUNCTION prevent_ledger_change();
