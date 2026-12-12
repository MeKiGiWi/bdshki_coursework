import os

import psycopg
from psycopg import sql

role = os.environ.get("APP_DB_USER", "rental_app")
password = os.environ["APP_DB_PASSWORD"]
if not role.isidentifier():
    raise ValueError("Invalid application role")

with psycopg.connect(os.environ["ADMIN_DATABASE_URL"].replace("+psycopg", ""), autocommit=True) as connection:
    exists = connection.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone()
    statement = sql.SQL("ALTER ROLE {} PASSWORD {}") if exists else sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}")
    connection.execute(statement.format(sql.Identifier(role), sql.Literal(password)))
    connection.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(sql.Identifier(os.environ["POSTGRES_DB"]), sql.Identifier(role)))
    for statement in [
        "GRANT USAGE ON SCHEMA public TO {}",
        "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {}",
        "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {}",
        "REVOKE CREATE ON SCHEMA public FROM {}",
        "REVOKE ALL ON alembic_version FROM {}",
    ]:
        connection.execute(sql.SQL(statement).format(sql.Identifier(role)))
