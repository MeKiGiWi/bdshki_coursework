"""Index active overdue rentals and other status/end date lookups."""

from alembic import op

revision = "008_rentals_status_end_index"
down_revision = "007_finish_maintenance"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index("rentals_status_end_idx", "rentals", ["status", "end_at"])


def downgrade():
    op.drop_index("rentals_status_end_idx", table_name="rentals")
