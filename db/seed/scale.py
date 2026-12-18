import os

from sqlalchemy import select, text

from app.core.security import hash_password
from app.db import SessionLocal
from app.models import Category, EquipmentItem, EquipmentType, User


def generate(count=25000):
    with SessionLocal() as db:
        # Seed data assumes an empty catalog and fixed IDs. Serialize concurrent starts.
        db.execute(text("LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE"))
        if db.scalar(text("SELECT EXISTS (SELECT FROM users) OR EXISTS (SELECT FROM categories)")):
            print("Данные уже сформированы, повторная генерация не требуется")
            return

        db.add_all([
            User(email="client@demo.ru", full_name="Демо Клиент", password_hash=hash_password(os.environ["DEMO_CLIENT_PASSWORD"]), role="client"),
            User(email="employee@demo.ru", full_name="Демо Сотрудник", password_hash=hash_password(os.environ["DEMO_EMPLOYEE_PASSWORD"]), role="employee"),
            User(email="admin@demo.ru", full_name="Демо Администратор", password_hash=hash_password(os.environ["DEMO_ADMIN_PASSWORD"]), role="admin"),
        ])
        ski = Category(name="Зимний спорт", description="Лыжи и сноуборды")
        bike = Category(name="Велоспорт", description="Велосипеды и защита")
        hike = Category(name="Туризм", description="Снаряжение для походов")
        db.add_all([ski, bike, hike])
        db.flush()
        catalog = [
            (ski, "Горные лыжи 170 см", "Универсальные лыжи", 350, 1800, 200, 10000),
            (ski, "Сноуборд 155 см", "Для начинающих и любителей", 400, 2000, 250, 12000),
            (bike, "Горный велосипед", "27.5 дюймов", 300, 1500, 180, 8000),
            (ski, "Лыжные ботинки", "Жёсткая фиксация и тёплый внутренник", 180, 900, 100, 4000),
            (ski, "Лыжные палки", "Регулируемые алюминиевые палки", 60, 300, 100, 1000),
            (hike, "Горные ботинки", "Мембрана и нескользящая подошва", 220, 1100, 100, 5000),
            (hike, "Горный костюм", "Ветрозащитная куртка и брюки", 300, 1500, 100, 6000),
            (hike, "Трекинговые палки", "Складные палки с пробковой ручкой", 70, 350, 100, 1200),
            (hike, "Палатка 2-местная", "Двухслойная палатка с тамбуром", 400, 2000, 100, 8000),
            (bike, "Велосипедный шлем", "Регулируемый шлем с вентиляцией", 80, 400, 100, 1500),
            (bike, "Защита коленей", "Пара защитных наколенников", 90, 450, 100, 1800),
            (ski, "Сноубордические ботинки", "Быстрая шнуровка BOA", 200, 1000, 100, 4500),
        ]
        for index, (category, name, description, hourly, daily, late_fee, deposit) in enumerate(catalog, start=1):
            equipment_type = EquipmentType(category_id=category.id, name=name, description=description, hourly_rate=hourly, daily_rate=daily, late_fee_per_hour=late_fee, deposit=deposit)
            db.add(equipment_type)
            db.flush()
            db.add_all([EquipmentItem(equipment_type_id=equipment_type.id, inventory_number=f"EQ-{index:02}-{number:03}") for number in range(1, 6)])
        db.execute(text("""
            INSERT INTO users(email,full_name,password_hash,role)
            SELECT 'client'||g||'@demo.ru','Клиент '||g,'unused','client' FROM generate_series(1,100) g;
            INSERT INTO tariff_rules(equipment_type_id,pricing_mode,min_hours,max_hours,rate)
            SELECT id,mode,1,NULL,CASE WHEN mode='hourly' THEN hourly_rate ELSE daily_rate END
            FROM equipment_types CROSS JOIN (VALUES ('hourly'),('daily')) AS modes(mode);
            INSERT INTO kits(name,description,discount_percent) VALUES
              ('Первый снег','Всё для уверенного старта на лыжне',12),
              ('Горный трекинг','Обувь, одежда и ночлег для похода',10),
              ('Велодень','Велосипед и полная защита',8),
              ('Сноуборд PRO','Сноуборд, ботинки, костюм и защита',15)
            ON CONFLICT (name) DO NOTHING;
            INSERT INTO kit_items(kit_id,equipment_type_id,quantity)
            SELECT k.id,t.id,1 FROM kits k JOIN equipment_types t ON (
              (k.name='Первый снег' AND t.name IN ('Горные лыжи 170 см','Лыжные палки','Лыжные ботинки','Велосипедный шлем')) OR
              (k.name='Горный трекинг' AND t.name IN ('Горные ботинки','Горный костюм','Палатка 2-местная')) OR
              (k.name='Велодень' AND t.name IN ('Горный велосипед','Велосипедный шлем','Защита коленей')) OR
              (k.name='Сноуборд PRO' AND t.name IN ('Сноуборд 155 см','Сноубордические ботинки','Горный костюм','Защита коленей'))
            ) ON CONFLICT DO NOTHING;
            INSERT INTO promo_codes(code,description,discount_type,discount_value,valid_from,valid_until,usage_limit) VALUES
              ('SPORT10','Скидка 10% на аренду','percent',10,now()-interval '1 day',now()+interval '1 year',10000),
              ('FIRST500','500 рублей на аренду','fixed',500,now()-interval '1 day',now()+interval '1 year',10000)
            ON CONFLICT (code) DO UPDATE SET usage_limit=excluded.usage_limit,valid_from=excluded.valid_from,valid_until=excluded.valid_until;
        """))
        db.execute(text(f"""
            CREATE TEMP TABLE scale_rentals ON COMMIT DROP AS
            WITH source AS (
              SELECT g,1+(g%12) AS type_id,
                CASE WHEN g<=12 THEN 'active' WHEN g<=24 THEN 'confirmed' WHEN g<=36 THEN 'created'
                  WHEN g%20=0 THEN 'cancelled' WHEN g%20=1 THEN 'expired' ELSE 'completed' END AS status,
                CASE WHEN g%4=0 THEN 'hourly' ELSE 'daily' END AS mode,
                CASE WHEN g<=24 THEN now()-interval '1 day'
                  ELSE now()-((g%28+3)||' days')::interval-((g%12)||' hours')::interval END AS start_at,
                CASE WHEN g%4=0 THEN 2+g%6 ELSE 1+g%3 END AS units,
                et.hourly_rate,et.daily_rate,et.deposit
              FROM generate_series(1,{count}) g JOIN equipment_types et ON et.id=1+(g%12)
            ), calculated AS (
              SELECT *,start_at+units*CASE WHEN mode='hourly' THEN interval '1 hour' ELSE interval '1 day' END AS end_at,
                units*CASE WHEN mode='hourly' THEN hourly_rate ELSE daily_rate END AS subtotal
              FROM source
            ), priced AS (
              SELECT *,CASE WHEN g%11=0 THEN least(500,subtotal-1) WHEN g%7=0 THEN round(subtotal*.1,2) ELSE 0 END AS discount
              FROM calculated
            ), inserted AS (
              INSERT INTO rentals(client_id,status,start_at,end_at,pricing_mode,promo_code_id,subtotal,discount_amount,total_amount,deposit_amount,created_at,updated_at)
              SELECT CASE WHEN g<=36 THEN 3+g WHEN g%10=0 THEN 1 ELSE 3+((g/20)%100) END,status,start_at,end_at,mode,
                CASE WHEN g%11=0 THEN 2 WHEN g%7=0 THEN 1 END,subtotal,discount,subtotal-discount,deposit,start_at,end_at
              FROM priced RETURNING id
            ) SELECT i.id,p.* FROM inserted i JOIN priced p ON p.g=i.id;

            INSERT INTO rental_positions(rental_id,equipment_type_id,quantity)
              SELECT id,type_id,1 FROM scale_rentals WHERE g<=36 OR g%10<>0;
            INSERT INTO rental_positions(rental_id,kit_id,kit_name_snapshot,kit_discount_percent,quantity)
              SELECT sr.id,k.id,k.name,k.discount_percent,1 FROM scale_rentals sr
              JOIN kits k ON k.id=1+((sr.g/10)%4) WHERE sr.g>36 AND sr.g%10=0;
            INSERT INTO required_equipment(rental_position_id,equipment_type_id,quantity,unit_price,line_amount)
              SELECT rp.id,rp.equipment_type_id,1,sr.subtotal,sr.subtotal FROM rental_positions rp
              JOIN scale_rentals sr ON sr.id=rp.rental_id WHERE rp.equipment_type_id IS NOT NULL;
            INSERT INTO required_equipment(rental_position_id,equipment_type_id,quantity,unit_price,line_amount)
              SELECT rp.id,ki.equipment_type_id,1,sr.subtotal/4,sr.subtotal/4 FROM rental_positions rp
              JOIN scale_rentals sr ON sr.id=rp.rental_id JOIN kit_items ki ON ki.kit_id=rp.kit_id;

            INSERT INTO financial_entries(rental_id,balance_type,entry_type,amount,created_at)
              SELECT id,'rental','rental_charge',subtotal-discount,start_at FROM scale_rentals WHERE status<>'created'
              UNION ALL SELECT id,'rental','payment',CASE WHEN status='completed' AND g%13=0 THEN -round((subtotal-discount)*.7,2) ELSE -(subtotal-discount) END,start_at+interval '1 minute' FROM scale_rentals WHERE status<>'created'
              UNION ALL SELECT id,'deposit','deposit_hold',deposit,start_at+interval '2 minutes' FROM scale_rentals WHERE status<>'created'
              UNION ALL SELECT id,'deposit','deposit_release',-deposit,end_at FROM scale_rentals WHERE status IN ('completed','cancelled','expired')
              UNION ALL SELECT id,'rental','charge_reversal',-(subtotal-discount),end_at FROM scale_rentals WHERE status IN ('cancelled','expired')
              UNION ALL SELECT id,'rental','payment_refund',subtotal-discount,end_at FROM scale_rentals WHERE status IN ('cancelled','expired')
              UNION ALL SELECT id,'rental','late_fee',100+(g%4)*50,end_at FROM scale_rentals WHERE status='completed' AND g%9=0
              UNION ALL SELECT id,'rental','payment',-(100+(g%4)*50),end_at+interval '1 minute' FROM scale_rentals WHERE status='completed' AND g%9=0;

            INSERT INTO equipment_assignments(required_equipment_id,equipment_item_id,assigned_from,assigned_to)
              SELECT re.id,item.id,sr.start_at,CASE WHEN sr.status='completed' THEN sr.end_at END
              FROM scale_rentals sr JOIN rental_positions rp ON rp.rental_id=sr.id
              JOIN required_equipment re ON re.rental_position_id=rp.id
              JOIN LATERAL (SELECT ei.id FROM equipment_items ei WHERE ei.equipment_type_id=sr.type_id ORDER BY ei.id LIMIT 1) item ON true
              WHERE sr.g<=12 OR (sr.g BETWEEN 37 AND 60 AND sr.status='completed' AND rp.equipment_type_id IS NOT NULL);
            INSERT INTO inspections(assignment_id,kind,outcome,comment,damage_amount,inspected_by,created_at)
              SELECT ea.id,'issue','ok',NULL,NULL,2,ea.assigned_from FROM equipment_assignments ea;
            INSERT INTO inspections(assignment_id,kind,outcome,comment,damage_amount,inspected_by,created_at)
              SELECT ea.id,'return',CASE WHEN sr.g%5=0 THEN 'damaged' ELSE 'ok' END,
                CASE WHEN sr.g%5=0 THEN 'Царапины при эксплуатации' END,CASE WHEN sr.g%5=0 THEN 300 END,2,ea.assigned_to
              FROM equipment_assignments ea JOIN required_equipment re ON re.id=ea.required_equipment_id
              JOIN rental_positions rp ON rp.id=re.rental_position_id JOIN scale_rentals sr ON sr.id=rp.rental_id
              WHERE ea.assigned_to IS NOT NULL;
            UPDATE equipment_items SET status='rented' WHERE id IN (SELECT equipment_item_id FROM equipment_assignments WHERE assigned_to IS NULL);
            UPDATE equipment_items SET status='maintenance' WHERE (id-1)%5=4;
            INSERT INTO maintenance(equipment_item_id,reason,started_at)
              SELECT id,'Плановая проверка после сезона',now()-interval '2 days' FROM equipment_items WHERE status='maintenance';
            ANALYZE rentals; ANALYZE rental_positions; ANALYZE required_equipment; ANALYZE financial_entries;
        """))
        rentals, entries = db.execute(text("SELECT (SELECT count(*) FROM rentals),(SELECT count(*) FROM financial_entries)")).one()
        db.commit()
        db.execute(text("SELECT refresh_daily_revenue()"))
        db.commit()
    print(f"Сформирован набор: rentals={rentals}, financial_entries={entries}")


if __name__ == "__main__":
    generate(int(os.environ.get("SCALE_RENTALS") or "25000"))
