import os


def test_employee_registration_requires_admin_approval(client):
    credentials = {"email": "new-employee@example.com", "password": "secret123", "full_name": "Новый сотрудник", "requested_role": "employee"}
    registered = client.post("/api/auth/register", json=credentials)
    assert registered.status_code == 201
    assert registered.json()["user"]["approval_status"] == "pending"
    assert "access_token" not in registered.json()

    pending = client.post("/api/auth/login", json={"email": credentials["email"], "password": credentials["password"]})
    assert pending.status_code == 403
    assert pending.json()["detail"]["error"]["reason"] == "APPROVAL_PENDING"

    admin = client.post("/api/auth/login", json={"email": "admin@demo.ru", "password": os.environ["DEMO_ADMIN_PASSWORD"]})
    headers = {"Authorization": f"Bearer {admin.json()['access_token']}"}
    user_id = registered.json()["user"]["id"]
    approved = client.post(f"/api/admin/employee-applications/{user_id}", json={"status": "approved"}, headers=headers)
    assert approved.status_code == 200

    signed_in = client.post("/api/auth/login", json={"email": credentials["email"], "password": credentials["password"]})
    assert signed_in.status_code == 200
    assert signed_in.json()["user"]["role"] == "employee"


def test_catalog_has_twelve_types_and_four_creative_kits(client):
    types = client.get("/api/equipment-types?limit=100")
    assert types.json()["total"] == 12
    auth = client.post("/api/auth/login", json={"email": "client@demo.ru", "password": os.environ["DEMO_CLIENT_PASSWORD"]})
    kits = client.get("/api/kits", headers={"Authorization": f"Bearer {auth.json()['access_token']}"})
    assert {kit["name"] for kit in kits.json()} == {"Первый снег", "Горный трекинг", "Велодень", "Сноуборд PRO"}
