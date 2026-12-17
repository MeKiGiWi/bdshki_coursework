"""Allow maintenance to finish without requiring a rental assignment."""

from pathlib import Path

from alembic import op

revision = "007_finish_maintenance"
down_revision = "006_fix_business_and_reports"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE OR REPLACE FUNCTION finish_maintenance(
            p_maintenance_id bigint,
            p_employee_id bigint,
            p_assignment_id bigint
        ) RETURNS bigint LANGUAGE plpgsql AS $$
        DECLARE v_item bigint;
        BEGIN
            SELECT equipment_item_id INTO v_item
            FROM maintenance
            WHERE id = p_maintenance_id AND ended_at IS NULL
            FOR UPDATE;

            IF NOT FOUND THEN RAISE EXCEPTION 'MAINTENANCE_NOT_FOUND'; END IF;

            IF p_assignment_id IS NOT NULL THEN
                IF NOT EXISTS (
                    SELECT 1 FROM equipment_assignments
                    WHERE id = p_assignment_id AND equipment_item_id = v_item
                ) THEN
                    RAISE EXCEPTION 'ASSIGNMENT_ITEM_MISMATCH';
                END IF;

                INSERT INTO inspections(assignment_id, kind, outcome, inspected_by)
                VALUES (p_assignment_id, 'maintenance', 'ok', p_employee_id);
            END IF;

            UPDATE maintenance SET ended_at = now() WHERE id = p_maintenance_id;
            UPDATE equipment_items SET status = 'available' WHERE id = v_item;
            RETURN p_maintenance_id;
        END $$;
    """)


def downgrade():
    original = (Path(__file__).parents[1] / "business.sql").read_text()
    start = original.index("CREATE FUNCTION finish_maintenance(")
    end = original.index("CREATE FUNCTION prevent_ledger_change(", start)
    op.execute(original[start:end].replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1))
