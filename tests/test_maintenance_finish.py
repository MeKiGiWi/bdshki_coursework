from sqlalchemy import select, text

from app.db import SessionLocal
from app.models import EquipmentItem


def test_finish_maintenance_without_assignment_and_reject_wrong_item(client, employee_token):
    headers = {"Authorization": f"Bearer {employee_token}"}
    created = client.post("/api/equipment-items", headers=headers, json={
        "equipment_type_id": 1, "inventory_number": "NEW-MAINTENANCE-UNIT", "status": "available",
    })
    assert created.status_code == 201, created.text
    item_id = created.json()["id"]
    opened = client.post(f"/api/equipment-items/{item_id}/maintenance", headers=headers, json={
        "reason": "Плановое обслуживание",
    })
    assert opened.status_code == 201, opened.text
    maintenance_id = opened.json()["id"]
    with SessionLocal() as db:
        other_assignment = db.scalar(text("SELECT min(id) FROM equipment_assignments"))
        assert other_assignment is not None

    url = f"/api/maintenance/{maintenance_id}/finish"
    wrong = client.post(url, headers=headers, json={"assignment_id": other_assignment})
    assert wrong.status_code == 409, wrong.text
    assert wrong.json()["detail"]["error"]["reason"] == "ASSIGNMENT_ITEM_MISMATCH"
    finished = client.post(url, headers=headers, json={})
    assert finished.status_code == 200, finished.text
    assert client.post(url, headers=headers, json={}).status_code == 404
    with SessionLocal() as db:
        assert db.scalar(select(EquipmentItem.status).where(EquipmentItem.id == item_id)) == "available"
