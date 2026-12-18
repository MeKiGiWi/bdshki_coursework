import os
from datetime import datetime, timedelta, timezone


def login(client, email="client@demo.ru", password=None):
    if password is None:
        password = os.environ["DEMO_CLIENT_PASSWORD"] if email == "client@demo.ru" else os.environ["DEMO_EMPLOYEE_PASSWORD"]
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def draft(hours=3, promo_code_id=None, *, start=None):
    start = start or datetime.now(timezone.utc) + timedelta(days=2)
    return {"start_at": start.isoformat(), "end_at": (start + timedelta(hours=hours)).isoformat(), "pricing_mode": "hourly", "positions": [{"equipment_type_id": 1, "quantity": 1}], "promo_code_id": promo_code_id}


def test_complete_rental_flow(client):
    client_auth = login(client)
    created = client.post("/api/rentals", json=draft(start=datetime.now(timezone.utc)), headers=client_auth)
    assert created.status_code == 201
    assert created.json()["total_amount"] == 1050.00
    rental_id = created.json()["id"]

    confirmed = client.post(f"/api/rentals/{rental_id}/confirm", headers=client_auth)
    assert confirmed.json()["status"] == "confirmed"
    assert confirmed.json()["deposit_balance"] == 10000.00

    employee_auth = login(client, "employee@demo.ru")
    issued = client.post(f"/api/rentals/{rental_id}/issue", headers=employee_auth)
    assert issued.json()["status"] == "active"
    assignment = issued.json()["assignments"][0]
    replaced = client.post(f"/api/rentals/{rental_id}/replace-equipment", json={"assignment_id": assignment["id"], "new_equipment_item_id": 3, "outcome": "ok", "reason": "Демонстрационная замена"}, headers=employee_auth)
    assert replaced.status_code == 200, replaced.json()
    assignment = next(a for a in replaced.json()["assignments"] if a["assigned_to"] is None)
    new_end = datetime.fromisoformat(created.json()["start_at"]) + timedelta(hours=4)
    extended = client.post(f"/api/rentals/{rental_id}/extend", json={"new_end_at": new_end.isoformat()}, headers=client_auth)
    assert extended.status_code == 200
    assert extended.json()["total_amount"] == 1400

    returned = client.post(f"/api/rentals/{rental_id}/return", json={"inspections": [{"assignment_id": assignment["id"], "outcome": "ok"}]}, headers=employee_auth)
    assert returned.status_code == 200
    assert returned.json()["status"] == "completed"
    assert returned.json()["rental_balance"] == 0.00
    assert returned.json()["deposit_balance"] == 0.00


def test_promo_and_availability(client):
    client.post("/api/auth/register", json={"email": "promo@example.com", "password": "secret123", "full_name": "Промо Клиент", "requested_role": "client"})
    auth = login(client, "promo@example.com", "secret123")
    promos = client.get("/api/promo-codes", headers=auth).json()
    sport = next(p for p in promos if p["code"] == "SPORT10")
    created = client.post("/api/rentals", json=draft(promo_code_id=sport["id"]), headers=auth)
    assert created.json()["total_amount"] == 945.00
    start = datetime.now(timezone.utc) + timedelta(days=2)
    available = client.get("/api/availability", params={"equipment_type_id": 1, "start_at": start.isoformat(), "end_at": (start + timedelta(hours=3)).isoformat()})
    assert available.json()["available"] == 4


def test_demo_dataset_and_reports(client):
    auth = login(client, "employee@demo.ru")
    report = client.get("/api/reports/financial", headers=auth)
    assert report.status_code == 200
    assert float(report.json()[0]["ns"]) > 0
    assert float(report.json()[0]["gross_profit"]) < float(report.json()[0]["ns"])
    rentals = client.get("/api/rentals?limit=1", headers=auth)
    assert rentals.json()["total"] >= 1000


def test_admin_can_list_and_issue_client_rental(client):
    customer = login(client)
    rental_id = client.post("/api/rentals", json=draft(start=datetime.now(timezone.utc)), headers=customer).json()["id"]
    url = f"/api/rentals/{rental_id}"
    assert client.post(f"{url}/confirm", headers=customer).status_code == 200
    admin = login(client, "admin@demo.ru", os.environ["DEMO_ADMIN_PASSWORD"])
    listing = client.get("/api/rentals?status=confirmed", headers=admin).json()
    assert rental_id in [row["id"] for row in listing["items"]]
    issued = client.post(f"{url}/issue", headers=admin)
    assert issued.status_code == 200
    assert issued.json()["status"] == "active"


def test_replacement_requires_assignment_from_requested_rental(client, employee_token):
    customer = login(client)
    staff = {"Authorization": f"Bearer {employee_token}"}
    rental_id = client.post("/api/rentals", json=draft(start=datetime.now(timezone.utc)), headers=customer).json()["id"]
    url = f"/api/rentals/{rental_id}"
    assert client.post(f"{url}/confirm", headers=customer).status_code == 200
    issued = client.post(f"{url}/issue", headers=staff).json()
    other = client.post("/api/rentals", json=draft(), headers=customer).json()["id"]
    response = client.post(f"/api/rentals/{other}/replace-equipment", headers=staff, json={
        "assignment_id": issued["assignments"][0]["id"],
        "new_equipment_item_id": 3, "outcome": "ok", "reason": "Замена",
    })
    assert response.status_code == 404
    assert client.get(url, headers=staff).json()["assignments"] == issued["assignments"]


def test_confirmation_rechecks_promo_validity(client):
    from sqlalchemy import text
    from app.db import SessionLocal

    registered = client.post("/api/auth/register", json={
        "email": "expired@example.com", "password": "secret123", "full_name": "Новый клиент",
    })
    auth = {"Authorization": f"Bearer {registered.json()['access_token']}"}
    promo_id = client.get("/api/promo-codes", headers=auth).json()[0]["id"]
    rental_id = client.post("/api/rentals", headers=auth, json=draft(promo_code_id=promo_id)).json()["id"]
    url = f"/api/rentals/{rental_id}"
    with SessionLocal.begin() as db:
        db.execute(text("UPDATE promo_codes SET valid_until = now() WHERE id = :id"), {"id": promo_id})
    result = client.post(f"{url}/confirm", headers=auth)
    assert result.status_code == 409
    assert result.json()["detail"]["error"]["reason"] == "PROMO_NOT_AVAILABLE"
    detail = client.get(url, headers=auth).json()
    assert detail["status"] == "created"
    assert detail["financial_entries"] == []


def test_pickup_and_expiration_share_the_same_window(client, employee_token):
    from sqlalchemy import text
    from app.db import SessionLocal

    auth = login(client)
    staff = {"Authorization": f"Bearer {employee_token}"}
    rental_id = client.post("/api/rentals", json=draft(), headers=auth).json()["id"]
    url = f"/api/rentals/{rental_id}"
    assert client.post(f"{url}/confirm", headers=auth).status_code == 200
    for ended in (False, True):
        if ended:
            with SessionLocal.begin() as db:
                db.execute(text("""
                    UPDATE rentals SET start_at = now() - interval '1 hour', end_at = now()
                    WHERE id = :id
                """), {"id": rental_id})
        result = client.post(f"{url}/issue", headers=staff)
        assert result.status_code == 409
        assert result.json()["detail"]["error"]["reason"] == "OUTSIDE_ISSUE_WINDOW"
        with SessionLocal.begin() as db:
            db.execute(text("SELECT expire_rentals()"))
        detail = client.get(url, headers=auth).json()
        assert detail["assignments"] == []
        assert detail["status"] == ("expired" if ended else "confirmed")
    assert detail["deposit_balance"] == 0
    assert detail["rental_balance"] == 0
