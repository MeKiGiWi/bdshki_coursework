import os

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from test_rentals import draft, login


def test_audit_and_immutable_ledger(client):
    auth = login(client)
    rental_id = client.post("/api/rentals", json=draft(), headers=auth).json()["id"]
    client.post(f"/api/rentals/{rental_id}/confirm", headers=auth)
    engine = create_engine(os.environ["ADMIN_DATABASE_URL"])
    with engine.connect() as connection:
        audit = connection.execute(text("SELECT entity_name,actor_id,old_data,new_data FROM audit_log WHERE entity_name='rentals' AND entity_id=:id ORDER BY id"), {"id": rental_id}).all()
        assert len(audit) >= 2
        assert audit[-1].actor_id == 1
        with pytest.raises(DBAPIError):
            with engine.begin() as write:
                write.execute(text("UPDATE financial_entries SET amount=amount WHERE rental_id=:id"), {"id": rental_id})


def test_rollback_does_not_leave_draft_changes(client):
    auth = login(client)
    invalid = draft()
    invalid["positions"] = [{"equipment_type_id": 99999, "quantity": 1}]
    engine = create_engine(os.environ["ADMIN_DATABASE_URL"])
    with engine.connect() as connection:
        before = connection.scalar(text("SELECT count(*) FROM rentals WHERE client_id=1 AND status='created'"))
    response = client.post("/api/rentals", json=invalid, headers=auth)
    assert response.status_code in (404, 409, 422)
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM rentals WHERE client_id=1 AND status='created'")) == before
