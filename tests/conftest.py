import os
import secrets
import subprocess
import uuid

import psycopg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from psycopg import sql


def pytest_sessionstart(session):
    if os.environ.get("TEST_ISOLATED") != "1":
        raise RuntimeError("Запускайте тесты через make test: рабочая БД не должна очищаться")
    admin = make_url(os.environ["ADMIN_DATABASE_URL"])
    app_url = make_url(os.environ["DATABASE_URL"])
    main_name = os.environ["POSTGRES_DB"]
    if admin.database != main_name or app_url.database != main_name or "_test_" in main_name:
        raise RuntimeError("ADMIN_DATABASE_URL и DATABASE_URL должны указывать на рабочую БД")

    suffix = uuid.uuid4().hex
    test_name = "rental_test_" + suffix
    test_role = "app_test_" + suffix
    password = secrets.token_hex(24)
    main_dsn = os.environ["ADMIN_DATABASE_URL"].replace("+psycopg", "")
    with psycopg.connect(main_dsn, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(test_name)))
    session.config._test_admin_dsn = main_dsn
    session.config._test_database = test_name
    session.config._test_role = test_role
    os.environ["APP_DB_USER"] = test_role
    os.environ["APP_DB_PASSWORD"] = password
    os.environ["ADMIN_DATABASE_URL"] = admin.set(database=test_name).render_as_string(hide_password=False)
    os.environ["DATABASE_URL"] = app_url.set(database=test_name, username=test_role, password=password).render_as_string(hide_password=False)
    os.environ["POSTGRES_DB"] = test_name
    try:
        subprocess.run(["alembic", "upgrade", "head"], check=True)
        subprocess.run(["python", "db/bootstrap.py"], check=True)
    except BaseException:
        cleanup_test_database(session.config)
        raise


def cleanup_test_database(config):
    with psycopg.connect(config._test_admin_dsn, autocommit=True) as connection:
        connection.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(config._test_database)))
        connection.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(config._test_role)))
    del config._test_database


def pytest_sessionfinish(session, exitstatus):
    if hasattr(session.config, "_test_database"):
        cleanup_test_database(session.config)


@pytest.fixture()
def client(request):
    from app.main import app
    from db.seed.scale import generate

    engine = create_engine(os.environ["ADMIN_DATABASE_URL"])
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE equipment_items, equipment_types, categories, users, audit_log RESTART IDENTITY CASCADE"))
    generate(getattr(request, "param", 1200))
    with TestClient(app) as test_client:
        yield test_client
    engine.dispose()


@pytest.fixture()
def employee_token(client):
    response = client.post("/api/auth/login", json={"email": "employee@demo.ru", "password": os.environ["DEMO_EMPLOYEE_PASSWORD"]})
    return response.json()["access_token"]
