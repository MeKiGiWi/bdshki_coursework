import os

import psycopg

count = int(os.environ.get("SCALE_RENTALS", "25000"))
with psycopg.connect(os.environ["ADMIN_DATABASE_URL"].replace("+psycopg", "")) as connection:
    with connection.cursor() as cursor:
        cursor.execute(f"""
            CREATE TEMP TABLE scale_rentals ON COMMIT DROP AS
            WITH inserted AS (
              INSERT INTO rentals(client_id,status,start_at,end_at,pricing_mode,subtotal,total_amount,deposit_amount,created_at)
              SELECT 1,'completed',now()-((g%180+2)||' days')::interval,now()-((g%180+1)||' days')::interval,
                'daily',1800,1800,10000,now()-((g%180+2)||' days')::interval FROM generate_series(1,{count}) g RETURNING id
            ) SELECT id FROM inserted;
            INSERT INTO rental_positions(rental_id,equipment_type_id,quantity)
              SELECT id,1+(id%3),1 FROM scale_rentals;
            INSERT INTO required_equipment(rental_position_id,equipment_type_id,quantity,unit_price,line_amount)
              SELECT rp.id,rp.equipment_type_id,1,1800,1800 FROM rental_positions rp JOIN scale_rentals sr ON sr.id=rp.rental_id;
            INSERT INTO financial_entries(rental_id,balance_type,entry_type,amount,created_at)
              SELECT id,'rental','rental_charge',1800,now()-interval '1 day' FROM scale_rentals
              UNION ALL SELECT id,'rental','payment',-1800,now()-interval '1 day' FROM scale_rentals
              UNION ALL SELECT id,'deposit','deposit_hold',10000,now()-interval '1 day' FROM scale_rentals
              UNION ALL SELECT id,'deposit','deposit_release',-10000,now()-interval '1 day' FROM scale_rentals;
            ANALYZE rentals; ANALYZE rental_positions; ANALYZE required_equipment; ANALYZE financial_entries;
        """)
        cursor.execute("SELECT (SELECT count(*) FROM rentals),(SELECT count(*) FROM financial_entries)")
        rentals, entries = cursor.fetchone()
    connection.commit()
print(f"Масштабный набор: rentals={rentals}, financial_entries={entries}")
