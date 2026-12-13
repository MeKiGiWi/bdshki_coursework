import os
import psycopg

with psycopg.connect(os.environ["ADMIN_DATABASE_URL"].replace("+psycopg", "")) as connection:
    expired = connection.execute("SELECT expire_rentals()").fetchone()[0]
print(f"Истекло аренд: {expired}")
