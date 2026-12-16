from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine, text

import os


def test_catalog_filters_pagination_and_employee_crud(client, employee_token):
    page = client.get("/api/equipment-types?search=лыжи&limit=1&offset=0")
    assert page.status_code == 200
    assert page.json()["total"] == 1
    assert len(page.json()["items"]) == 1

    forbidden = client.post("/api/categories", json={"name": "Скандинавия"})
    assert forbidden.status_code == 401

    created = client.post("/api/categories", json={"name": "Скандинавия"}, headers={"Authorization": f"Bearer {employee_token}"})
    assert created.status_code == 201
    assert created.json()["name"] == "Скандинавия"


def test_validation_error_shape(client):
    response = client.get("/api/equipment-types?limit=101")
    assert response.status_code == 422
    assert response.json()["detail"]["error"]["code"] == "VALIDATION_ERROR"


def test_archiving_categories_and_types_preserves_rows(client, employee_token):
    headers = {"Authorization": f"Bearer {employee_token}"}
    category = client.post("/api/categories", json={"name": "Архивируемая категория"}, headers=headers)
    assert category.status_code == 201
    category_id = category.json()["id"]
    data = {"category_id": category_id, "name": "Архивируемый тип", "hourly_rate": 100,
            "daily_rate": 500, "late_fee_per_hour": 0, "deposit": 0}
    equipment = client.post("/api/equipment-types", json=data, headers=headers)
    assert equipment.status_code == 201, equipment.text
    type_id = equipment.json()["id"]

    assert client.delete(f"/api/equipment-types/{type_id}", headers=headers).json() == {"id": type_id, "is_active": False}
    assert all(row["id"] != type_id for row in client.get("/api/equipment-types?limit=100").json()["items"])
    assert any(row["id"] == type_id for row in client.get("/api/equipment-types?include_inactive=true&limit=100").json()["items"])
    assert client.put(f"/api/equipment-types/{type_id}", json=data, headers=headers).status_code == 200
    assert client.delete(f"/api/categories/{category_id}", headers=headers).json() == {"id": category_id, "is_active": False}
    assert all(row["id"] != category_id for row in client.get("/api/categories").json())
    assert all(row["id"] != type_id for row in client.get("/api/equipment-types?limit=100").json()["items"])
    with create_engine(os.environ["ADMIN_DATABASE_URL"]).connect() as db:
        assert db.scalar(text("SELECT count(*) FROM equipment_types WHERE id=:id"), {"id": type_id}) == 1


def test_archiving_kits_and_promos_preserves_rows(client, employee_token):
    headers = {"Authorization": f"Bearer {employee_token}"}
    kit = client.post("/api/kits", json={"name": "Архивируемый комплект", "discount_percent": 0,
        "items": [{"equipment_type_id": 1, "quantity": 1}]}, headers=headers)
    assert kit.status_code == 201, kit.text
    kit_id = kit.json()["id"]
    start = datetime.now(timezone.utc)
    promo = client.post("/api/promo-codes", json={"code": "ARCHIVE2026", "description": "Проверка архива",
        "discount_type": "fixed", "discount_value": 10, "valid_from": start.isoformat(),
        "valid_until": (start + timedelta(days=1)).isoformat()}, headers=headers)
    assert promo.status_code == 201, promo.text
    promo_id = promo.json()["id"]

    assert client.delete(f"/api/kits/{kit_id}", headers=headers).json() == {"id": kit_id, "is_active": False}
    assert client.delete(f"/api/promo-codes/{promo_id}", headers=headers).json() == {"id": promo_id, "is_active": False}
    assert all(row["id"] != kit_id for row in client.get("/api/kits").json())
    assert all(row["id"] != promo_id for row in client.get("/api/promo-codes", headers=headers).json())
    with create_engine(os.environ["ADMIN_DATABASE_URL"]).connect() as db:
        assert db.scalar(text("SELECT count(*) FROM kits WHERE id=:id"), {"id": kit_id}) == 1
        assert db.scalar(text("SELECT count(*) FROM promo_codes WHERE id=:id"), {"id": promo_id}) == 1
