from sqlalchemy import select, text

from app.core.security import hash_password
from app.db import SessionLocal
from app.models import Category, EquipmentItem, EquipmentType, User


def seed():
    with SessionLocal() as db:
        if not db.scalar(select(User).where(User.email == "client@demo.ru")):
            db.add_all([
                User(email="client@demo.ru", full_name="Демо Клиент", password_hash=hash_password("client123"), role="client"),
                User(email="employee@demo.ru", full_name="Демо Сотрудник", password_hash=hash_password("employee123"), role="employee"),
                User(email="admin@demo.ru", full_name="Демо Администратор", password_hash=hash_password("admin123"), role="admin"),
            ])
        if not db.scalar(select(Category).limit(1)):
            ski = Category(name="Зимний спорт", description="Лыжи и сноуборды")
            bike = Category(name="Велоспорт", description="Велосипеды и защита")
            db.add_all([ski, bike])
            db.flush()
            skis = EquipmentType(category_id=ski.id, name="Горные лыжи 170 см", description="Универсальные лыжи", hourly_rate=350, daily_rate=1800, late_fee_per_hour=200, deposit=10000)
            snowboard = EquipmentType(category_id=ski.id, name="Сноуборд 155 см", description="Для начинающих и любителей", hourly_rate=400, daily_rate=2000, late_fee_per_hour=250, deposit=12000)
            bicycle = EquipmentType(category_id=bike.id, name="Горный велосипед", description="27.5 дюймов", hourly_rate=300, daily_rate=1500, late_fee_per_hour=180, deposit=8000)
            db.add_all([skis, snowboard, bicycle])
            db.flush()
            for equipment_type, prefix in [(skis, "SKI"), (snowboard, "SNOW"), (bicycle, "BIKE")]:
                db.add_all([EquipmentItem(equipment_type_id=equipment_type.id, inventory_number=f"{prefix}-{number:03}") for number in range(1, 6)])
        if db.scalar(select(EquipmentType).limit(1)) and db.scalar(text("SELECT count(*) FROM equipment_types")) < 12:
            ski = db.scalar(select(Category).where(Category.name == "Зимний спорт"))
            bike = db.scalar(select(Category).where(Category.name == "Велоспорт"))
            hike = db.scalar(select(Category).where(Category.name == "Туризм"))
            if hike is None:
                hike = Category(name="Туризм", description="Снаряжение для походов")
                db.add(hike)
                db.flush()
            extra = [
                (ski, "Лыжные ботинки 42", "Жёсткая фиксация и тёплый внутренник", 180, 900, 4000),
                (ski, "Лыжные палки", "Регулируемые алюминиевые палки", 60, 300, 1000),
                (hike, "Горные ботинки", "Мембрана и нескользящая подошва", 220, 1100, 5000),
                (hike, "Горный костюм", "Ветрозащитная куртка и брюки", 300, 1500, 6000),
                (hike, "Трекинговые палки", "Складные палки с пробковой ручкой", 70, 350, 1200),
                (hike, "Палатка 2-местная", "Двухслойная палатка с тамбуром", 400, 2000, 8000),
                (bike, "Велосипедный шлем", "Регулируемый шлем с вентиляцией", 80, 400, 1500),
                (bike, "Защита коленей", "Пара защитных наколенников", 90, 450, 1800),
                (ski, "Сноубордические ботинки", "Быстрая шнуровка BOA", 200, 1000, 4500),
            ]
            for index, (category, name, description, hourly, daily, deposit) in enumerate(extra, start=1):
                if not db.scalar(select(EquipmentType).where(EquipmentType.name == name)):
                    equipment_type = EquipmentType(category_id=category.id, name=name, description=description, hourly_rate=hourly, daily_rate=daily, late_fee_per_hour=100, deposit=deposit)
                    db.add(equipment_type)
                    db.flush()
                    db.add_all([EquipmentItem(equipment_type_id=equipment_type.id, inventory_number=f"EQ-{index:02}-{number:03}") for number in range(1, 5)])
        db.commit()
        db.execute(text("""
            INSERT INTO tariff_rules(equipment_type_id,pricing_mode,min_hours,max_hours,rate)
            SELECT id,mode,1,NULL,CASE WHEN mode='hourly' THEN hourly_rate ELSE daily_rate END
            FROM equipment_types CROSS JOIN (VALUES ('hourly'),('daily')) AS modes(mode)
            ON CONFLICT DO NOTHING;
            INSERT INTO kits(name,description,discount_percent) VALUES
              ('Первый снег','Всё для уверенного старта на лыжне',12),
              ('Горный трекинг','Обувь, одежда и ночлег для похода',10),
              ('Велодень','Велосипед и полная защита',8),
              ('Сноуборд PRO','Сноуборд, ботинки, костюм и защита',15)
            ON CONFLICT (name) DO NOTHING;
            INSERT INTO kit_items(kit_id,equipment_type_id,quantity)
            SELECT k.id,t.id,1 FROM kits k JOIN equipment_types t ON (
              (k.name='Первый снег' AND t.name IN ('Горные лыжи 170 см','Лыжные палки','Лыжные ботинки 42','Велосипедный шлем')) OR
              (k.name='Горный трекинг' AND t.name IN ('Горные ботинки','Горный костюм','Палатка 2-местная')) OR
              (k.name='Велодень' AND t.name IN ('Горный велосипед','Велосипедный шлем','Защита коленей')) OR
              (k.name='Сноуборд PRO' AND t.name IN ('Сноуборд 155 см','Сноубордические ботинки','Горный костюм','Защита коленей'))
            ) ON CONFLICT DO NOTHING;
            INSERT INTO promo_codes(code,description,discount_type,discount_value,valid_from,valid_until,usage_limit) VALUES
              ('SPORT10','Скидка 10% на аренду','percent',10,now()-interval '1 day',now()+interval '1 year',100),
              ('FIRST500','500 рублей на первую аренду','fixed',500,now()-interval '1 day',now()+interval '1 year',1)
            ON CONFLICT (code) DO NOTHING;
        """))
        if db.scalar(text("SELECT count(*) FROM rentals")) < 1000:
            db.execute(text("""
            WITH generated AS (
              INSERT INTO rentals(client_id,status,start_at,end_at,pricing_mode,subtotal,total_amount,deposit_amount,created_at,updated_at)
              SELECT 1,'completed',now()-((g%120+1)||' days')::interval,now()-((g%120)||' days')::interval,
                'daily',1800+(g%4)*200,1800+(g%4)*200,10000,now()-((g%120+1)||' days')::interval,now()-((g%120)||' days')::interval
              FROM generate_series(1,1200) g
              ON CONFLICT DO NOTHING RETURNING id,total_amount,deposit_amount
            ), positions AS (
              INSERT INTO rental_positions(rental_id,equipment_type_id,quantity)
              SELECT id,1+(id%3),1 FROM generated RETURNING id,rental_id
            ), requirements AS (
              INSERT INTO required_equipment(rental_position_id,equipment_type_id,quantity,tariff_rule_id,unit_price,line_amount)
              SELECT p.id,rp.equipment_type_id,1,
                (SELECT min(tr.id) FROM tariff_rules tr WHERE tr.equipment_type_id=rp.equipment_type_id AND tr.pricing_mode='daily'),
                1800,1800 FROM positions p JOIN rental_positions rp ON rp.id=p.id RETURNING id
            ), charges AS (
              INSERT INTO financial_entries(rental_id,balance_type,entry_type,amount,created_at)
              SELECT id,'rental','rental_charge',total_amount,now() FROM generated
              UNION ALL SELECT id,'rental','payment',-total_amount,now() FROM generated
              UNION ALL SELECT id,'deposit','deposit_hold',deposit_amount,now() FROM generated
              UNION ALL SELECT id,'deposit','deposit_release',-deposit_amount,now() FROM generated
              RETURNING id
            ) SELECT count(*) FROM charges;
        """))
        db.commit()


if __name__ == "__main__":
    seed()
