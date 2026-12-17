def test_availability_rejects_empty_reversed_and_mixed_intervals(client, employee_token):
    headers = {"Authorization": f"Bearer {employee_token}"}
    for path in ("/api/availability", "/api/reports/availability"):
        for end_at in ("2030-01-02T10:00:00Z", "2030-01-02T09:00:00Z", "2030-01-02T11:00:00"):
            params = {"equipment_type_id": 1, "start_at": "2030-01-02T10:00:00Z", "end_at": end_at}
            response = client.get(path, params=params, headers=headers)
            assert response.status_code == 422, response.text
            assert response.json()["detail"]["error"]["reason"] == "INVALID_INTERVAL"
