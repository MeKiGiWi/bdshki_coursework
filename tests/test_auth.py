def test_client_can_register_and_sign_in(client):
    credentials = {"email": "new@example.com", "password": "secret123", "full_name": "Новый клиент"}

    registered = client.post("/api/auth/register", json=credentials)

    assert registered.status_code == 201
    assert registered.json()["user"] == {
        "id": registered.json()["user"]["id"],
        "email": "new@example.com",
        "full_name": "Новый клиент",
        "role": "client",
        "approval_status": "approved",
    }
    assert registered.json()["access_token"]
    assert "password" not in registered.text

    signed_in = client.post(
        "/api/auth/login",
        json={"email": credentials["email"], "password": credentials["password"]},
    )
    assert signed_in.status_code == 200
    assert signed_in.json()["user"]["role"] == "client"
    assert signed_in.json()["access_token"]
