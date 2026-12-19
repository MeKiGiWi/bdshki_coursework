"""Align pickup and expiration with the reservation interval."""

from pathlib import Path

from alembic import op

revision = "010_issue_window"
down_revision = "009_promo_validity"


def upgrade():
    op.execute("""
        CREATE FUNCTION check_issue_window() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF now() < NEW.start_at OR now() >= NEW.end_at THEN
                RAISE EXCEPTION 'OUTSIDE_ISSUE_WINDOW';
            END IF;
            RETURN NEW;
        END $$;

        CREATE TRIGGER check_issue_window BEFORE UPDATE OF status ON rentals
        FOR EACH ROW WHEN (OLD.status = 'confirmed' AND NEW.status = 'active')
        EXECUTE FUNCTION check_issue_window();

        CREATE OR REPLACE FUNCTION expire_rentals() RETURNS integer LANGUAGE plpgsql AS $$
        DECLARE
            booking record;
            expired integer := 0;
        BEGIN
            FOR booking IN
                SELECT id, client_id FROM rentals
                WHERE status = 'confirmed' AND end_at <= now()
                ORDER BY id FOR UPDATE SKIP LOCKED
            LOOP
                PERFORM cancel_rental(booking.id, booking.client_id, true);
                expired := expired + 1;
            END LOOP;
            RETURN expired;
        END $$;
    """)


def downgrade():
    op.execute("DROP TRIGGER check_issue_window ON rentals")
    op.execute("DROP FUNCTION check_issue_window()")
    original = (Path(__file__).parents[1] / "reports.sql").read_text()
    start = original.index("CREATE FUNCTION expire_rentals()")
    end = original.index("$$;", start) + 3
    op.execute(
        original[start:end].replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1)
    )
