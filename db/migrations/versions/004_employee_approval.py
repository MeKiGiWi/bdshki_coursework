"""Administrator role and employee approval workflow."""
from alembic import op

revision = "004_employee_approval"
down_revision = "003_reports_audit"


def upgrade():
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS approval_status text NOT NULL DEFAULT 'approved'")
    op.execute("ALTER TABLE users ADD CONSTRAINT users_approval_status_check CHECK (approval_status IN ('pending','approved','rejected'))")
    op.execute("ALTER TABLE users DROP CONSTRAINT users_role_check")
    op.execute("ALTER TABLE users ADD CONSTRAINT users_role_check CHECK (role IN ('client','employee','admin'))")
    op.execute("ALTER TABLE users ADD CONSTRAINT users_approval_role_check CHECK (role = 'employee' OR approval_status = 'approved')")


def downgrade():
    op.execute("ALTER TABLE users DROP CONSTRAINT users_role_check")
    op.execute("ALTER TABLE users ADD CONSTRAINT users_role_check CHECK (role IN ('client','employee'))")
    op.execute("ALTER TABLE users DROP COLUMN approval_status")
