import os
from datetime import datetime, timedelta, timezone


def login(client, email="client@demo.ru", password=None):
    if password is None:
        password = os.environ["DEMO_CLIENT_PASSWORD"] if email == "client@demo.ru" else os.environ["DEMO_EMPLOYEE_PASSWORD"]
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def draft(hours=3, promo_code_id=None):
    start = datetime.now(timezone.utc) + timedelta(days=2)
    return {"start_at": start.isoformat(), "end_at": (start + timedelta(hours=hours)).isoformat(), "pricing_mode": "hourly", "positions": [{"equipment_type_id": 1, "quantity": 1}], "promo_code_id": promo_code_id}


def test_complete_rental_flow(client):
    client_auth = login(client)
    created = client.post("/api/rentals", json=draft(), headers=client_auth)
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


def test_return_without_late_fee_uses_deposit_for_damage(client):
    auth = login(client)
    employee = login(client, "employee@demo.ru")
    created = client.post("/api/rentals", json=draft(hours=2), headers=auth)
    assert created.status_code == 201, created.text
    rental_id = created.json()["id"]
    assert client.post(f"/api/rentals/{rental_id}/confirm", headers=auth).status_code == 200
    issued = client.post(f"/api/rentals/{rental_id}/issue", headers=employee)
    assert issued.status_code == 200, issued.text
    assignment = issued.json()["assignments"][0]["id"]
    returned = client.post(f"/api/rentals/{rental_id}/return", headers=employee,
        json={"inspections": [{"assignment_id": assignment, "outcome": "damaged",
                               "comment": "Повреждение", "damage_amount": 500}]})
    assert returned.status_code == 200, returned.text
    details = returned.json()
    assert details["status"] == "completed"
    assert details["rental_balance"] == 0
    assert details["deposit_balance"] == 0
    assert any(e["entry_type"] == "deposit_withhold" and e["amount"] == -500
               for e in details["financial_entries"])
    assert any(e["entry_type"] == "payment" and e["amount"] == -500
               for e in details["financial_entries"])
    assert not any(e["entry_type"] == "late_fee" for e in details["financial_entries"])


def test_extension_checks_total_quantity_of_same_type(client):
    from sqlalchemy import create_engine, text

    auth = login(client)
    employee = login(client, "employee@demo.ru")
    with create_engine(os.environ["ADMIN_DATABASE_URL"]).begin() as db:
        type_id = db.scalar(text("""INSERT INTO equipment_types(category_id,name,hourly_rate,daily_rate,late_fee_per_hour,deposit,is_active)
            VALUES (1,'Extension test type',100,500,0,100,true) RETURNING id"""))
        db.execute(text("""INSERT INTO tariff_rules(equipment_type_id,pricing_mode,min_hours,rate)
            VALUES (:type_id,'hourly',1,100)"""), {"type_id": type_id})
        for number in range(5):
            db.execute(text("""INSERT INTO equipment_items(equipment_type_id,inventory_number,status)
                VALUES (:type_id,:inventory,'available')"""),
                {"type_id": type_id, "inventory": f"EXTENSION-{number}"})
    first = draft(hours=2)
    first["positions"] = [{"equipment_type_id": type_id, "quantity": 3},
                          {"equipment_type_id": type_id, "quantity": 2}]
    created = client.post("/api/rentals", json=first, headers=auth)
    assert created.status_code == 201, created.text
    first_id = created.json()["id"]
    assert client.post(f"/api/rentals/{first_id}/confirm", headers=auth).status_code == 200
    assert client.post(f"/api/rentals/{first_id}/issue", headers=employee).status_code == 200

    start = datetime.fromisoformat(created.json()["start_at"])
    second = draft(hours=2)
    second["positions"] = [{"equipment_type_id": type_id, "quantity": 1}]
    second["start_at"] = (start + timedelta(hours=2)).isoformat()
    second["end_at"] = (start + timedelta(hours=4)).isoformat()
    other = client.post("/api/rentals", json=second, headers=auth)
    assert other.status_code == 201, other.text
    assert client.post(f"/api/rentals/{other.json()['id']}/confirm", headers=auth).status_code == 200

    result = client.post(f"/api/rentals/{first_id}/extend", headers=auth,
                         json={"new_end_at": (start + timedelta(hours=4)).isoformat()})
    assert result.status_code == 409, result.text
    assert result.json()["detail"]["error"]["reason"] == "EQUIPMENT_NOT_AVAILABLE"
    with create_engine(os.environ["ADMIN_DATABASE_URL"]).connect() as db:
        assert db.scalar(text("SELECT count(*) FROM rental_extensions WHERE rental_id=:id"), {"id": first_id}) == 0
        assert db.scalar(text("SELECT end_at FROM rentals WHERE id=:id"), {"id": first_id}) == start + timedelta(hours=2)


def test_overdue_return_with_zero_late_rate(client):
    from sqlalchemy import create_engine, text

    auth = login(client)
    employee = login(client, "employee@demo.ru")
    created = client.post("/api/rentals", json=draft(), headers=auth)
    assert created.status_code == 201, created.text
    rental_id = created.json()["id"]
    assert client.post(f"/api/rentals/{rental_id}/confirm", headers=auth).status_code == 200
    issued = client.post(f"/api/rentals/{rental_id}/issue", headers=employee)
    assert issued.status_code == 200, issued.text
    assignment_id = issued.json()["assignments"][0]["id"]

    with create_engine(os.environ["ADMIN_DATABASE_URL"]).begin() as db:
        db.execute(text("UPDATE equipment_types SET late_fee_per_hour=0 WHERE id=1"))
        db.execute(text("""UPDATE rentals SET start_at=now()-interval '4 hours',
            end_at=now()-interval '1 hour' WHERE id=:id"""), {"id": rental_id})

    returned = client.post(f"/api/rentals/{rental_id}/return", headers=employee,
                           json={"inspections": [{"assignment_id": assignment_id, "outcome": "ok"}]})
    assert returned.status_code == 200, returned.text
    details = returned.json()
    assert details["status"] == "completed"
    assert details["rental_balance"] == 0
    assert details["deposit_balance"] == 0
    assert any(e["entry_type"] == "additional_charge" for e in details["financial_entries"])
    assert not any(e["entry_type"] == "late_fee" for e in details["financial_entries"])
