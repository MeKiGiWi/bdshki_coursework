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


def test_catalog_cannot_override_equipment_status(client, employee_token):
    headers = {"Authorization": f"Bearer {employee_token}"}
    url = "/api/equipment-items"
    item = {"equipment_type_id": 1, "inventory_number": "NEW-UNIT", "status": "rented"}
    assert client.post(url, headers=headers, json=item).status_code == 422
    rented = next(row for row in client.get(url, headers=headers).json() if row["status"] == "rented")
    path = f"{url}/{rented['id']}"
    assert client.put(path, headers=headers, json={**rented, "status": "available"}).status_code == 409
    assert client.put(path, headers=headers, json={**rented, "equipment_type_id": 99}).status_code == 409
    assert client.put(path, headers=headers, json={**rented, "inventory_number": "RENAMED"}).status_code == 200
