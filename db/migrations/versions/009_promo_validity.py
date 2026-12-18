"""Recheck promotion validity when confirming a draft."""
from alembic import op

revision = "009_promo_validity"
down_revision = "008_rentals_status_end_index"


def upgrade():
    op.execute("""
        CREATE FUNCTION check_promo_on_confirmation() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            PERFORM 1 FROM promo_codes
            WHERE id = NEW.promo_code_id AND is_active
                AND valid_from <= now() AND valid_until > now()
            FOR UPDATE;
            IF NOT FOUND THEN RAISE EXCEPTION 'PROMO_NOT_AVAILABLE'; END IF;
            RETURN NEW;
        END $$;

        CREATE TRIGGER check_promo_on_confirmation BEFORE UPDATE OF status ON rentals
        FOR EACH ROW WHEN (NEW.status = 'confirmed' AND OLD.status <> 'confirmed'
                            AND NEW.promo_code_id IS NOT NULL)
        EXECUTE FUNCTION check_promo_on_confirmation();
    """)


def downgrade():
    op.execute("DROP TRIGGER check_promo_on_confirmation ON rentals")
    op.execute("DROP FUNCTION check_promo_on_confirmation()")
