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
    for _ in range(4):
        result = connection.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + query, params).fetchone()[0][0]
        times.append(result["Execution Time"])
    plan = "\n".join(row[0] for row in connection.execute("EXPLAIN (ANALYZE, BUFFERS) " + query, params))
    return statistics.median(times[1:]), plan


with psycopg.connect(os.environ["ADMIN_DATABASE_URL"].replace("+psycopg", ""), autocommit=True) as connection:
    rentals = connection.execute("SELECT count(*) FROM rentals").fetchone()[0]
    entries = connection.execute("SELECT count(*) FROM financial_entries").fetchone()[0]
    overdue = connection.execute("SELECT count(*) FROM rentals WHERE status='active' AND end_at<now()").fetchone()[0]
    print(f"PostgreSQL {connection.execute('SHOW server_version').fetchone()[0]}; rentals={rentals}; financial_entries={entries}; overdue={overdue}")
    with connection.transaction(force_rollback=True):
        connection.execute("DROP INDEX IF EXISTS rentals_status_end_idx")
        connection.execute("DROP INDEX IF EXISTS benchmark_rentals_status_end")
        connection.execute("DROP INDEX IF EXISTS benchmark_ledger_type_created")
        connection.execute("ANALYZE rentals")
        connection.execute("ANALYZE financial_entries")
        before = {name: measure(connection, query, params) for name, (query, params) in QUERIES.items()}
        connection.execute("CREATE INDEX benchmark_rentals_status_end ON rentals(status,end_at)")
        connection.execute("CREATE INDEX benchmark_ledger_type_created ON financial_entries(entry_type,created_at)")
        connection.execute("ANALYZE rentals")
        connection.execute("ANALYZE financial_entries")
        assert all(connection.execute("SELECT to_regclass(%s)", (index,)).fetchone()[0] is not None
                   for index in ("benchmark_rentals_status_end", "benchmark_ledger_type_created"))
        after = {name: measure(connection, query, params) for name, (query, params) in QUERIES.items()}
        print("| Запрос | До, мс | После, мс | Изменение |")
        print("|---|---:|---:|---:|")
        for name in QUERIES:
            old, new = before[name][0], after[name][0]
            change = f"{(1-new/old)*100:.1f}%" if old else "—"
            print(f"| {name} | {old:.3f} | {new:.3f} | {change} |")
        for name in QUERIES:
            print(f"\n### {name}: до\n```text\n{before[name][1]}\n```")
            print(f"\n### {name}: после\n```text\n{after[name][1]}\n```")
