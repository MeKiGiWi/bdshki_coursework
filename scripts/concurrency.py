import os
import threading
import subprocess
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import psycopg
from psycopg import sql

ADMIN_DSN = os.environ["ADMIN_DATABASE_URL"].replace("+psycopg", "")
start = datetime.now(timezone.utc) + timedelta(days=30)
barrier = threading.Barrier(2)
marker = uuid.uuid4().hex
database_name = "race_" + marker
race_dsn = psycopg.conninfo.make_conninfo(ADMIN_DSN, dbname=database_name)


def confirm(client_id, type_id):
    with psycopg.connect(race_dsn) as connection:
        rental_id = connection.execute(
            "SELECT save_draft(%s,%s,%s,'hourly',jsonb_build_array(jsonb_build_object('equipment_type_id',%s,'quantity',1)),NULL,NULL)",
            (client_id, start, start + timedelta(hours=2), type_id),
        ).fetchone()[0]
        connection.commit()
        barrier.wait(timeout=10)
        try:
            connection.execute("SELECT confirm_rental(%s,%s)", (rental_id, client_id))
            connection.commit()
            result = "confirmed"
        except psycopg.Error as error:
            connection.rollback()
            result = error.diag.message_primary
        return result


with psycopg.connect(ADMIN_DSN, autocommit=True) as admin:
    admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database_name)))
try:
    migration_env = dict(os.environ)
    migration_env["ADMIN_DATABASE_URL"] = os.environ["ADMIN_DATABASE_URL"].rsplit("/", 1)[0] + "/" + database_name
    subprocess.run(["alembic", "upgrade", "head"], check=True, env=migration_env)
    with psycopg.connect(race_dsn) as connection:
        category_id = connection.execute(
            "INSERT INTO categories(name,is_active) VALUES('Race',true) RETURNING id"
        ).fetchone()[0]
        type_id = connection.execute(
            "INSERT INTO equipment_types(category_id,name,hourly_rate,daily_rate,late_fee_per_hour,deposit,is_active) "
            "VALUES(%s,'Race type',100,500,0,100,true) RETURNING id", (category_id,)
        ).fetchone()[0]
        connection.execute(
            "INSERT INTO equipment_items(equipment_type_id,inventory_number,status) VALUES(%s,'RACE-ONLY-ONE','available')",
            (type_id,),
        )
        connection.execute(
            "INSERT INTO tariff_rules(equipment_type_id,pricing_mode,min_hours,rate) VALUES(%s,'hourly',1,100)",
            (type_id,),
        )
        client_ids = [connection.execute(
            "INSERT INTO users(email,full_name,password_hash,role) VALUES(%s,'Race client','unused','client') RETURNING id",
            (f"race-{index}-{marker}@example.com",),
        ).fetchone()[0] for index in (1, 2)]

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda client_id: confirm(client_id, type_id), client_ids))
    assert sorted(results) == ["EQUIPMENT_NOT_AVAILABLE", "confirmed"], results
    with psycopg.connect(race_dsn) as connection:
        assert connection.execute("SELECT count(*) FROM rentals WHERE status='confirmed'").fetchone()[0] == 1
        assert connection.execute("SELECT count(*) FROM rentals WHERE status='created'").fetchone()[0] == 1
        assert connection.execute(
            "SELECT count(*) FROM equipment_items WHERE equipment_type_id=%s", (type_id,)
        ).fetchone()[0] == 1
        assert connection.execute(
            "SELECT available_quantity(%s,%s,%s)", (type_id, start, start + timedelta(hours=2))
        ).fetchone()[0] == 0
        assert connection.execute("SELECT count(*) FROM financial_entries").fetchone()[0] == 3
    print("Результаты двух одновременных подтверждений:", results)
    print("Одна подтверждённая аренда, одна отклонённая; ёмкость равна одной единице.")
finally:
    with psycopg.connect(ADMIN_DSN, autocommit=True) as admin:
        admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database_name)))
