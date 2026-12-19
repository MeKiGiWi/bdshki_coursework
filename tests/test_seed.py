import pytest
from sqlalchemy import text

from app.db import SessionLocal
from db.seed.scale import generate


@pytest.mark.parametrize("client", [12], indirect=True)
def test_small_seed_is_idempotent(client):
    generate(12)
    with SessionLocal() as db:
        assert db.scalar(text("SELECT count(*) FROM rentals")) == 12
