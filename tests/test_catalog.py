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
