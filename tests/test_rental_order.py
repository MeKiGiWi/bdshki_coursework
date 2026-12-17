from datetime import datetime


def test_rentals_sort_before_pagination(client, employee_token):
    headers = {"Authorization": f"Bearer {employee_token}"}
    params = {"sort": "end_at", "direction": "asc", "status": "completed", "limit": 2}
    pages = [client.get("/api/rentals", params={**params, "offset": offset}, headers=headers)
             for offset in (0, 2)]
    assert all(page.status_code == 200 for page in pages)
    rows = [row for page in pages for row in page.json()["items"]]
    keys = [(datetime.fromisoformat(row["end_at"]), row["id"]) for row in rows]
    assert len(set(keys)) == 4
    assert keys == sorted(keys)
    assert all(row["status"] == "completed" for row in rows)
    assert pages[0].json()["total"] == pages[1].json()["total"]
    invalid = client.get("/api/rentals", params={"sort": "unknown"}, headers=headers)
    assert invalid.status_code == 422
