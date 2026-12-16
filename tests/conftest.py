import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.main import app
from db.seed.scale import generate


@pytest.fixture()
def client():
    engine = create_engine(os.environ["ADMIN_DATABASE_URL"])
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE equipment_items, equipment_types, categories, users RESTART IDENTITY CASCADE"))
    generate(1200)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def employee_token(client):
    response = client.post("/api/auth/login", json={"email": "employee@demo.ru", "password": os.environ["DEMO_EMPLOYEE_PASSWORD"]})
    return response.json()["access_token"]
