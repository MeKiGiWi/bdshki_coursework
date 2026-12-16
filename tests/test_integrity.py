import os
from datetime import datetime, timedelta, timezone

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


def test_app_role_refreshes_daily_revenue_without_ledger_or_audit_write_access(client):
    employee = client.post("/api/auth/login", json={"email": "employee@demo.ru", "password": os.environ["DEMO_EMPLOYEE_PASSWORD"]})
    assert employee.status_code == 200
    headers = {"Authorization": f"Bearer {employee.json()['access_token']}"}
    assert client.post("/api/reports/refresh-materialized", headers=headers).status_code == 200
    response = client.get("/api/reports/revenue-dynamics", headers=headers)
    assert response.status_code == 200
    assert response.json()

    engine = create_engine(os.environ["ADMIN_DATABASE_URL"])
    with engine.connect() as connection:
        expected = connection.scalar(text("""SELECT sum(amount) FROM financial_entries WHERE entry_type IN
            ('rental_charge', 'additional_charge', 'late_fee', 'damage_charge', 'charge_reversal')"""))
        assert float(response.json()[-1]["running_total"]) == float(expected)
        for table in ("audit_log", "financial_entries"):
            for privilege in ("UPDATE", "DELETE"):
                assert not connection.scalar(text("SELECT has_table_privilege(:role, :table, :privilege)"),
                                             {"role": "rental_app", "table": table, "privilege": privilege})
        assert not connection.scalar(text("SELECT has_table_privilege('rental_app', 'audit_log', 'INSERT')"))


def test_issue_rolls_back_all_tables_when_second_item_is_unavailable(client):
    customer = login(client)
    employee = login(client, "employee@demo.ru")
    order = draft()
    order["positions"].append({"equipment_type_id": 2, "quantity": 1})
    created = client.post("/api/rentals", json=order, headers=customer)
    assert created.status_code == 201, created.text
    rental_id = created.json()["id"]
    assert client.post(f"/api/rentals/{rental_id}/confirm", headers=customer).status_code == 200

    engine = create_engine(os.environ["ADMIN_DATABASE_URL"])
    with engine.begin() as connection:
        connection.execute(text("UPDATE equipment_items SET status='maintenance' WHERE equipment_type_id=2 AND status='available'"))
        before = connection.execute(text("""SELECT
            (SELECT status FROM rentals WHERE id=:id),
            (SELECT count(*) FROM equipment_assignments),
            (SELECT count(*) FROM inspections),
            (SELECT count(*) FROM financial_entries),
            (SELECT count(*) FROM audit_log),
            (SELECT count(*) FROM equipment_items WHERE equipment_type_id=1 AND status='rented')"""), {"id": rental_id}).one()

    failed = client.post(f"/api/rentals/{rental_id}/issue", headers=employee)
    assert failed.status_code == 409, failed.text
    assert failed.json()["detail"]["error"]["reason"] == "EQUIPMENT_NOT_AVAILABLE"
    with engine.connect() as connection:
        after = connection.execute(text("""SELECT
            (SELECT status FROM rentals WHERE id=:id),
            (SELECT count(*) FROM equipment_assignments),
            (SELECT count(*) FROM inspections),
            (SELECT count(*) FROM financial_entries),
            (SELECT count(*) FROM audit_log),
            (SELECT count(*) FROM equipment_items WHERE equipment_type_id=1 AND status='rented')"""), {"id": rental_id}).one()
    assert before == after
    assert after[0] == "confirmed"


def test_three_reports_on_known_rows(client):
    engine = create_engine(os.environ["ADMIN_DATABASE_URL"])
    started = datetime.now(timezone.utc).replace(microsecond=0)
    with engine.begin() as db:
        category = db.scalar(text("INSERT INTO categories(name,is_active) VALUES('Контроль отчётов',true) RETURNING id"))
        types = []
        for name in ("Контроль А", "Контроль Б"):
            types.append(db.scalar(text("""INSERT INTO equipment_types
                (category_id,name,hourly_rate,daily_rate,late_fee_per_hour,deposit,is_active)
                VALUES (:category,:name,100,500,0,0,true) RETURNING id"""),
                {"category": category, "name": name}))
        kit = db.scalar(text("INSERT INTO kits(name,discount_percent,is_active) VALUES('Контрольный комплект',0,true) RETURNING id"))
        item = db.scalar(text("""INSERT INTO equipment_items(equipment_type_id,inventory_number,status)
            VALUES (:type,'REPORT-TEST-ITEM','maintenance') RETURNING id"""), {"type": types[0]})
        rental = db.scalar(text("""INSERT INTO rentals(client_id,status,start_at,end_at,pricing_mode)
            VALUES (1,'completed',:start,:finish,'hourly') RETURNING id"""),
            {"start": started - timedelta(days=2), "finish": started - timedelta(days=2) + timedelta(hours=2)})
        single = db.scalar(text("""INSERT INTO rental_positions(rental_id,equipment_type_id,quantity)
            VALUES (:rental,:type,1) RETURNING id"""), {"rental": rental, "type": types[0]})
        bundle = db.scalar(text("""INSERT INTO rental_positions(rental_id,kit_id,quantity)
            VALUES (:rental,:kit,1) RETURNING id"""), {"rental": rental, "kit": kit})
        for position, type_id, amount in ((single, types[0], 120), (bundle, types[0], 40), (bundle, types[1], 60)):
            db.execute(text("""INSERT INTO required_equipment
                (rental_position_id,equipment_type_id,quantity,unit_price,line_amount)
                VALUES (:position,:type,1,:amount,:amount)"""),
                {"position": position, "type": type_id, "amount": amount})
        cancelled = db.scalar(text("""INSERT INTO rentals(client_id,status,start_at,end_at,pricing_mode)
            VALUES (1,'cancelled',:start,:finish,'hourly') RETURNING id"""),
            {"start": started - timedelta(days=1), "finish": started - timedelta(days=1) + timedelta(hours=2)})
        cancelled_position = db.scalar(text("""INSERT INTO rental_positions(rental_id,equipment_type_id,quantity)
            VALUES (:rental,:type,1) RETURNING id"""), {"rental": cancelled, "type": types[0]})
        db.execute(text("""INSERT INTO required_equipment
            (rental_position_id,equipment_type_id,quantity,unit_price,line_amount)
            VALUES (:position,:type,1,900,900)"""), {"position": cancelled_position, "type": types[0]})
        required_id = db.scalar(text("SELECT id FROM required_equipment WHERE rental_position_id=:position"), {"position": single})
        assignment = db.scalar(text("""INSERT INTO equipment_assignments
            (required_equipment_id,equipment_item_id,assigned_from,assigned_to)
            VALUES (:required,:item,:from_at,:to_at) RETURNING id"""),
            {"required": required_id, "item": item, "from_at": started - timedelta(days=3), "to_at": started - timedelta(hours=1)})
        db.execute(text("""INSERT INTO inspections(assignment_id,kind,outcome,comment,damage_amount,inspected_by,created_at)
            VALUES (:assignment,'return','damaged','Старый ущерб',900,2,:time)"""),
            {"assignment": assignment, "time": started - timedelta(hours=1)})
        db.execute(text("""INSERT INTO inspections(assignment_id,kind,outcome,comment,damage_amount,inspected_by,created_at)
            VALUES (:assignment,'return','damaged','Новый ущерб',50,2,:time)"""),
            {"assignment": assignment, "time": started + timedelta(seconds=5)})
        db.execute(text("""INSERT INTO maintenance(equipment_item_id,reason,started_at)
            VALUES (:item,'Контрольный ремонт',:started)"""), {"item": item, "started": started})

    employee = login(client, "employee@demo.ru")
    ranking = client.get("/api/reports/revenue-ranking", headers=employee)
    kits = client.get("/api/reports/kits", headers=employee)
    maintenance = client.get("/api/reports/maintenance", headers=employee)
    assert ranking.status_code == kits.status_code == maintenance.status_code == 200
    assert {row["id"]: row["revenue"] for row in ranking.json() if row["id"] in types} == {
        types[0]: 160, types[1]: 60}
    assert [(row["ordered_count"], row["kit_revenue"]) for row in kits.json() if row["id"] == kit] == [(1, 100)]
    assert [row["estimated_inspection_damage"] for row in maintenance.json()
            if row["inventory_number"] == "REPORT-TEST-ITEM"] == [50]
