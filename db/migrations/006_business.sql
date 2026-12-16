CREATE OR REPLACE FUNCTION extend_rental(
    p_rental_id bigint,
    p_client_id bigint,
    p_new_end timestamptz)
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

    IF NOT FOUND OR p_new_end <= v_rental.end_at THEN RAISE EXCEPTION 'RENTAL_NOT_EXTENDABLE'; END IF;

    PERFORM 1 FROM equipment_types
    WHERE id IN (
        SELECT re.equipment_type_id FROM required_equipment re
        JOIN rental_positions rp ON rp.id = re.rental_position_id
        WHERE rp.rental_id = p_rental_id
    ) ORDER BY id FOR UPDATE;

    FOR v_line IN
        SELECT re.equipment_type_id, sum(re.quantity)::int AS quantity
        FROM required_equipment re
        JOIN rental_positions rp ON rp.id = re.rental_position_id
        WHERE rp.rental_id = p_rental_id
        GROUP BY re.equipment_type_id
    LOOP
        IF available_quantity(v_line.equipment_type_id, v_rental.end_at, p_new_end, p_rental_id) < v_line.quantity THEN
            RAISE EXCEPTION 'EQUIPMENT_NOT_AVAILABLE';
        END IF;
    END LOOP;

    v_hours := extract(epoch FROM p_new_end - v_rental.start_at) / 3600;
    v_units := CASE WHEN v_rental.pricing_mode = 'hourly' THEN ceil(v_hours) ELSE ceil(v_hours / 24) END;
    
    FOR v_line IN
        SELECT re.unit_price, re.quantity, rp.kit_discount_percent
        FROM required_equipment re
        JOIN rental_positions rp ON rp.id = re.rental_position_id
        WHERE rp.rental_id = p_rental_id
    LOOP
        v_new_total := v_new_total + v_line.unit_price * v_units * v_line.quantity * (1 - v_line.kit_discount_percent / 100);
    END LOOP;

    v_new_total := round(v_new_total * (1 - COALESCE((SELECT CASE WHEN discount_type = 'percent'
                                                             THEN discount_value / 100
                                                             ELSE 0 END
                                                      FROM promo_codes
                                                      WHERE id = v_rental.promo_code_id), 0)), 2);

    IF v_rental.promo_code_id IS NOT NULL
        AND (SELECT discount_type FROM promo_codes WHERE id = v_rental.promo_code_id) = 'fixed'
    THEN
        v_new_total := greatest(0, v_new_total - (SELECT discount_value FROM promo_codes WHERE id = v_rental.promo_code_id));
    END IF;

    v_new_total := greatest(0, v_new_total - v_rental.total_amount);

    INSERT INTO rental_extensions(rental_id, old_end_at, new_end_at, additional_amount)
    VALUES (p_rental_id, v_rental.end_at, p_new_end, v_new_total);
    
    UPDATE rentals
    SET end_at = p_new_end,
        total_amount = total_amount + v_new_total,
        updated_at = now()
    WHERE id = p_rental_id;

    IF v_new_total > 0 THEN
        INSERT INTO financial_entries(rental_id, balance_type, entry_type, amount)
        VALUES (p_rental_id, 'rental', 'additional_charge', v_new_total),
               (p_rental_id, 'rental', 'payment', -v_new_total);
    END IF;

    RETURN p_rental_id;
END $$;

CREATE OR REPLACE FUNCTION return_rental(
    p_rental_id bigint,
    p_employee_id bigint,
    p_inspections jsonb)
RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE
    v_rental rentals%rowtype;
    v_assignment record;
    v_inspection jsonb;
    v_hours int;
    v_extra numeric := 0;
    v_late numeric := 0;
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
    
    IF NOT FOUND THEN RAISE EXCEPTION 'RENTAL_NOT_RETURNABLE'; END IF;

    v_hours := greatest(0, ceil(extract(epoch FROM now() - v_rental.end_at) / 3600));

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
        WHERE (value->>'assignment_id')::bigint = v_assignment.id;

        IF v_inspection IS NULL THEN RAISE EXCEPTION 'INSPECTION_REQUIRED'; END IF;

        INSERT INTO inspections(assignment_id, kind, outcome, comment, damage_amount, inspected_by)
        VALUES (v_assignment.id, 'return', v_inspection->>'outcome', v_inspection->>'comment',
                (v_inspection->>'damage_amount')::numeric, p_employee_id);
        
        v_damage := v_damage + COALESCE((v_inspection->>'damage_amount')::numeric, 0);
        
        UPDATE equipment_assignments
        SET assigned_to = now()
        WHERE id = v_assignment.id;

        UPDATE equipment_items
        SET status = CASE WHEN v_inspection->>'outcome' = 'damaged' THEN 'maintenance' ELSE 'available' END
        WHERE id = v_assignment.equipment_item_id;
        
        IF v_inspection->>'outcome' = 'damaged' THEN
            INSERT INTO maintenance(equipment_item_id, reason)
            VALUES (v_assignment.equipment_item_id, COALESCE(v_inspection->>'comment', 'Повреждение'));
        END IF;

        v_extra := v_extra + (CASE WHEN v_rental.pricing_mode = 'hourly' THEN v_hours
                              ELSE ceil(v_hours / 24.0) END) * v_assignment.unit_price;
        v_late := v_late + v_hours * (SELECT late_fee_per_hour FROM equipment_types
                                      WHERE id = v_assignment.equipment_type_id);
    END LOOP;

    IF v_extra > 0 THEN
        INSERT INTO financial_entries(rental_id, balance_type, entry_type, amount, comment)
        VALUES (p_rental_id, 'rental', 'additional_charge', v_extra, 'Дополнительное время');
    END IF;

    IF v_late > 0 THEN
        INSERT INTO financial_entries(rental_id, balance_type, entry_type, amount, comment)
        VALUES (p_rental_id, 'rental', 'late_fee', v_late, 'Штраф за просрочку');
    END IF;

    IF v_damage > 0 THEN
        INSERT INTO financial_entries(rental_id, balance_type, entry_type, amount)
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
        INSERT INTO financial_entries(rental_id, balance_type, entry_type, amount, comment)
        VALUES (p_rental_id, 'deposit', 'deposit_withhold', -v_withhold, 'Удержание залога'),
               (p_rental_id, 'rental', 'payment', -v_withhold, 'Оплата удержанным залогом');
    END IF;

    IF v_deposit - v_withhold > 0 THEN
        INSERT INTO financial_entries(rental_id, balance_type, entry_type, amount)
        VALUES (p_rental_id, 'deposit', 'deposit_release', -(v_deposit - v_withhold));
    END IF;

    UPDATE rentals
    SET status = 'completed',
        updated_at = now()
    WHERE id = p_rental_id;

    RETURN p_rental_id;
END $$;