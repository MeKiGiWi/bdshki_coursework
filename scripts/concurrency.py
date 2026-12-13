import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import psycopg

DSN = os.environ["ADMIN_DATABASE_URL"].replace("+psycopg", "")
start = datetime.now(timezone.utc) + timedelta(days=30)


def confirm(arguments):
    client_id, type_id = arguments
    with psycopg.connect(DSN) as connection:
        rental_id = connection.execute("SELECT save_draft(%s,%s,%s,'hourly',jsonb_build_array(jsonb_build_object('equipment_type_id',%s,'quantity',1)),NULL,NULL)", (client_id, start, start + timedelta(hours=2), type_id)).fetchone()[0]
        connection.commit()
        try:
            connection.execute("SELECT confirm_rental(%s,%s)", (rental_id, client_id))
            connection.commit()
            return "confirmed"
        except psycopg.Error as error:
            connection.rollback()
            return error.diag.message_primary


with psycopg.connect(DSN) as connection:
    connection.execute("INSERT INTO categories(name,is_active) VALUES('Конкурентный тест',true) ON CONFLICT(name) DO NOTHING")
    category_id = connection.execute("SELECT id FROM categories WHERE name='Конкурентный тест'").fetchone()[0]
    connection.execute("INSERT INTO equipment_types(category_id,name,hourly_rate,daily_rate,late_fee_per_hour,deposit,is_active) VALUES(%s,'Единица для гонки',100,500,0,100,true) ON CONFLICT DO NOTHING", (category_id,))
    type_id = connection.execute("SELECT id FROM equipment_types WHERE name='Единица для гонки'").fetchone()[0]
    connection.execute("UPDATE equipment_types SET deposit=100 WHERE id=%s", (type_id,))
    connection.execute("INSERT INTO tariff_rules(equipment_type_id,pricing_mode,min_hours,rate) VALUES(%s,'hourly',1,100) ON CONFLICT DO NOTHING", (type_id,))
    connection.execute("INSERT INTO equipment_items(equipment_type_id,inventory_number,status) VALUES(%s,'RACE-ONLY-ONE','available') ON CONFLICT(inventory_number) DO NOTHING", (type_id,))
    connection.execute("INSERT INTO users(email,full_name,password_hash,role) VALUES('race@demo.ru','Конкурентный клиент','unused','client') ON CONFLICT(email) DO NOTHING")
    client_id = connection.execute("SELECT id FROM users WHERE email='race@demo.ru'").fetchone()[0]
with ThreadPoolExecutor(max_workers=2) as pool:
    results = list(pool.map(confirm, [(1, type_id), (client_id, type_id)]))
print("Результаты двух независимых подтверждений:", results)
assert sorted(results) == ["EQUIPMENT_NOT_AVAILABLE", "confirmed"]
print("Гонка обработана корректно: последняя единица зарезервирована только одной арендой.")
