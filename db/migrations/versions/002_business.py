"""Rental business schema and functions."""
from pathlib import Path
from alembic import op

revision = "002_business"
down_revision = "001_initial"


def upgrade():
    op.execute((Path(__file__).parents[1] / "business.sql").read_text())


def downgrade():
    op.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
