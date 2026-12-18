from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from app.db import SessionLocal
from test_rentals import draft


@pytest.mark.parametrize("code,discount", [("SPORT10", 140), ("FIRST500", 500)])
def test_extension_updates_pricing_and_charges_only_difference(client, employee_token, code, discount):
    registered = client.post("/api/auth/register", json={
        "email": "extend@example.com", "password": "secret123", "full_name": "Новый клиент",
    })
    auth = {"Authorization": f"Bearer {registered.json()['access_token']}"}
    promos = client.get("/api/promo-codes", headers=auth).json()
    promo_id = next(p["id"] for p in promos if p["code"] == code)
    start = datetime.now(timezone.utc)
    request = draft(promo_code_id=promo_id, start=start)
    rental = client.post("/api/rentals", headers=auth, json=request).json()
    url = f"/api/rentals/{rental['id']}"
    assert client.post(f"{url}/confirm", headers=auth).status_code == 200
    assert client.post(f"{url}/issue", headers={"Authorization": f"Bearer {employee_token}"}).status_code == 200
    response = client.post(f"{url}/extend", headers=auth, json={"new_end_at": (start + timedelta(hours=4)).isoformat()})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["subtotal"] == 1400
    assert result["discount_amount"] == discount
    assert result["total_amount"] == 1400 - discount
    assert result["rental_balance"] == 0
    charges = [e["amount"] for e in result["financial_entries"] if e["entry_type"] == "additional_charge"]
    assert charges == [result["total_amount"] - rental["total_amount"]]
    with SessionLocal() as db:
        assert db.scalar(text("SELECT line_amount FROM required_equipment WHERE rental_position_id = :id"),
                         {"id": rental["positions"][0]["id"]}) == 1400
