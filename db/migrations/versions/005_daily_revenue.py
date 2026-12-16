"""Daily revenue without duplicated entries; restricted refresh."""
from alembic import op

revision = "005_daily_revenue"
down_revision = "004_employee_approval"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("DROP MATERIALIZED VIEW public.mv_daily_revenue")
    op.execute("""
        CREATE MATERIALIZED VIEW public.mv_daily_revenue AS
        SELECT fe.created_at::date AS day, sum(fe.amount) AS revenue
        FROM public.financial_entries fe
        WHERE fe.entry_type IN ('rental_charge', 'additional_charge', 'late_fee',
                                'damage_charge', 'charge_reversal')
        GROUP BY fe.created_at::date
    """)
    op.execute("CREATE UNIQUE INDEX mv_daily_revenue_key ON public.mv_daily_revenue(day)")
    op.execute("""
        CREATE FUNCTION public.refresh_daily_revenue()
        RETURNS void LANGUAGE plpgsql SECURITY DEFINER
        SET search_path = pg_catalog, pg_temp AS $$
        BEGIN
            REFRESH MATERIALIZED VIEW public.mv_daily_revenue;
        END;
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION public.refresh_daily_revenue() FROM PUBLIC")
    op.execute("""
        CREATE OR REPLACE FUNCTION public.audit_change()
        RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
        SET search_path = pg_catalog, pg_temp AS $$
        BEGIN
            INSERT INTO public.audit_log (entity_name, entity_id, operation, actor_id, old_data, new_data)
            VALUES (TG_TABLE_NAME, COALESCE(NEW.id, OLD.id), TG_OP,
                    NULLIF(current_setting('app.user_id', true), '')::bigint,
                    to_jsonb(OLD), to_jsonb(NEW));
            RETURN COALESCE(NEW, OLD);
        END;
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION public.audit_change() FROM PUBLIC")


def downgrade():
    # Recreate the original view; the refresh function is no longer required.
    op.execute("""
        CREATE OR REPLACE FUNCTION public.audit_change()
        RETURNS trigger LANGUAGE plpgsql SECURITY INVOKER AS $$
        BEGIN
            INSERT INTO audit_log (entity_name, entity_id, operation, actor_id, old_data, new_data)
            VALUES (TG_TABLE_NAME, COALESCE(NEW.id, OLD.id), TG_OP,
                    NULLIF(current_setting('app.user_id', true), '')::bigint,
                    to_jsonb(OLD), to_jsonb(NEW));
            RETURN COALESCE(NEW, OLD);
        END;
        $$
    """)
    op.execute("ALTER FUNCTION public.audit_change() RESET search_path")
    op.execute("GRANT EXECUTE ON FUNCTION public.audit_change() TO PUBLIC")
    op.execute("DROP FUNCTION public.refresh_daily_revenue()")
    op.execute("DROP MATERIALIZED VIEW public.mv_daily_revenue")
    op.execute("""
        CREATE MATERIALIZED VIEW public.mv_daily_revenue AS
        SELECT date_trunc('day', fe.created_at)::date AS day,
               c.id AS category_id, c.name AS category_name,
               sum(fe.amount) FILTER (WHERE fe.entry_type IN
                   ('rental_charge', 'additional_charge', 'late_fee', 'damage_charge', 'charge_reversal')) AS net_sales
        FROM public.financial_entries fe
        JOIN public.rentals r ON r.id = fe.rental_id
        JOIN public.rental_positions rp ON rp.rental_id = r.id
        LEFT JOIN public.equipment_types et ON et.id = rp.equipment_type_id
        LEFT JOIN public.categories c ON c.id = et.category_id
        GROUP BY day, c.id, c.name
    """)
    op.execute("CREATE UNIQUE INDEX mv_daily_revenue_key ON public.mv_daily_revenue(day, category_id)")