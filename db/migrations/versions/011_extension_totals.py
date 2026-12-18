"""Update line amounts and discounts together with the extension charge."""
from pathlib import Path

from alembic import op

revision = "011_extension_totals"
down_revision = "010_issue_window"


def upgrade():
    op.execute("""
        CREATE OR REPLACE FUNCTION extend_rental(
            p_rental_id bigint, p_client_id bigint, p_new_end timestamptz
        ) RETURNS bigint LANGUAGE plpgsql AS $$
        DECLARE
            booking rentals%rowtype;
            demand record;
            units integer;
            gross numeric;
            discount numeric := 0;
            extra numeric;
        BEGIN
            SELECT * INTO booking FROM rentals
            WHERE id = p_rental_id AND client_id = p_client_id AND status = 'active'
            FOR UPDATE;
            IF NOT FOUND OR p_new_end <= booking.end_at THEN
                RAISE EXCEPTION 'RENTAL_NOT_EXTENDABLE';
            END IF;

            PERFORM 1 FROM equipment_types WHERE id IN (
                SELECT re.equipment_type_id FROM required_equipment re
                JOIN rental_positions rp ON rp.id = re.rental_position_id
                WHERE rp.rental_id = p_rental_id
            ) ORDER BY id FOR UPDATE;

            FOR demand IN
                SELECT re.equipment_type_id, sum(re.quantity) AS quantity
                FROM required_equipment re
                JOIN rental_positions rp ON rp.id = re.rental_position_id
                WHERE rp.rental_id = p_rental_id GROUP BY re.equipment_type_id
            LOOP
                IF available_quantity(demand.equipment_type_id, booking.end_at, p_new_end, p_rental_id)
                    < demand.quantity THEN
                    RAISE EXCEPTION 'EQUIPMENT_NOT_AVAILABLE';
                END IF;
            END LOOP;

            units := ceil(extract(epoch FROM p_new_end - booking.start_at) /
                          CASE WHEN booking.pricing_mode = 'hourly' THEN 3600 ELSE 86400 END);
            WITH updated AS (
                UPDATE required_equipment re
                SET line_amount = round(re.unit_price * units * re.quantity *
                                        (1 - rp.kit_discount_percent / 100), 2)
                FROM rental_positions rp
                WHERE rp.id = re.rental_position_id AND rp.rental_id = p_rental_id
                RETURNING re.line_amount
            )
            SELECT sum(line_amount) INTO gross FROM updated;

            IF booking.promo_code_id IS NOT NULL THEN
                SELECT least(gross, CASE WHEN discount_type = 'percent'
                                         THEN round(gross * discount_value / 100, 2)
                                         ELSE discount_value END)
                INTO discount FROM promo_codes WHERE id = booking.promo_code_id;
            END IF;
            extra := greatest(0, gross - discount - booking.total_amount);

            INSERT INTO rental_extensions(rental_id, old_end_at, new_end_at, additional_amount)
            VALUES (p_rental_id, booking.end_at, p_new_end, extra);
            UPDATE rentals SET end_at = p_new_end, subtotal = gross,
                discount_amount = gross - (booking.total_amount + extra),
                total_amount = booking.total_amount + extra, updated_at = now()
            WHERE id = p_rental_id;

            IF extra > 0 THEN
                INSERT INTO financial_entries(rental_id, balance_type, entry_type, amount)
                VALUES (p_rental_id, 'rental', 'additional_charge', extra),
                       (p_rental_id, 'rental', 'payment', -extra);
            END IF;
            RETURN p_rental_id;
        END $$;
    """)


def downgrade():
    original = (Path(__file__).parents[1] / "006_business.sql").read_text()
    op.execute(original[:original.index("CREATE OR REPLACE FUNCTION return_rental(")])
