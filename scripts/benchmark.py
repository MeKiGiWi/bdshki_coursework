import os
import statistics

import psycopg

QUERIES = {
    "availability": ("SELECT available_quantity(1,now()+interval '10 days',now()+interval '11 days')", ()),
    "overdue": ("SELECT * FROM rentals WHERE status='active' AND end_at<now() ORDER BY end_at LIMIT 100", ()),
    "revenue": ("SELECT created_at::date,sum(amount) FROM financial_entries WHERE entry_type='rental_charge' GROUP BY 1 ORDER BY 1", ()),
}


def measure(connection, query, params):
    times = []
    plan = None
    for _ in range(4):
        with connection.cursor() as cursor:
            cursor.execute("EXPLAIN (ANALYZE,BUFFERS,FORMAT JSON) " + query, params)
            result = cursor.fetchone()[0][0]
            times.append(result["Execution Time"])
            plan = result["Plan"]
    connection.rollback()
    return statistics.median(times[1:]), plan


with psycopg.connect(os.environ["ADMIN_DATABASE_URL"].replace("+psycopg", "")) as connection:
    connection.execute("DROP INDEX IF EXISTS benchmark_rentals_status_end")
    connection.execute("DROP INDEX IF EXISTS benchmark_ledger_type_created")
    before = {name: measure(connection, query, params) for name, (query, params) in QUERIES.items()}
    connection.execute("CREATE INDEX benchmark_rentals_status_end ON rentals(status,end_at)")
    connection.execute("CREATE INDEX benchmark_ledger_type_created ON financial_entries(entry_type,created_at)")
    connection.execute("ANALYZE rentals; ANALYZE financial_entries")
    after = {name: measure(connection, query, params) for name, (query, params) in QUERIES.items()}
    print("| Запрос | До, мс | После, мс | Изменение |")
    print("|---|---:|---:|---:|")
    for name in QUERIES:
        old, new = before[name][0], after[name][0]
        print(f"| {name} | {old:.3f} | {new:.3f} | {(1-new/old)*100:.1f}% |")
        print(f"План до: {before[name][1]['Node Type']}; после: {after[name][1]['Node Type']}")
