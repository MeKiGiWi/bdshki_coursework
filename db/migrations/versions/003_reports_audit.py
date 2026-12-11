"""Reports, audit and maintenance planning fields."""
from pathlib import Path
from alembic import op

revision = "003_reports_audit"
down_revision = "002_business"


def upgrade():
    op.execute((Path(__file__).parents[1] / "reports.sql").read_text())


def downgrade():
    op.execute("DROP TABLE IF EXISTS audit_log CASCADE")
