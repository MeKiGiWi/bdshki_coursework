"""Initial catalog and users."""
from alembic import op
from sqlalchemy import create_engine
from app.models import Base

revision = "001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    Base.metadata.create_all(op.get_bind())


def downgrade():
    Base.metadata.drop_all(op.get_bind())
