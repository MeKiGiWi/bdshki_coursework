"""Fix return settlements and locking for rental extensions."""
from pathlib import Path

from alembic import op

revision = "006_fix_business_and_reports"
down_revision = "005_daily_revenue"
branch_labels = None
depends_on = None


def upgrade():
    op.execute((Path(__file__).parents[1] / "006_business.sql").read_text())


def downgrade():
    # Restore the two functions exactly as defined by revision 002.
    original = (Path(__file__).parents[1] / "business.sql").read_text()
    for name, next_name in (("extend_rental", "replace_equipment"), ("return_rental", "open_maintenance")):
        start = original.index(f"CREATE FUNCTION {name}(")
        end = original.index(f"CREATE FUNCTION {next_name}(", start)
        op.execute(original[start:end].strip().replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1))