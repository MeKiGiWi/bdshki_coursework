# Исследование производительности

Изолированный PostgreSQL 16.16 (Docker), 25 000 аренд, 109 914 финансовых записей, 6 активных просроченных аренд. Один и тот же набор данных в обеих сериях. Для медианы — прогрев и три измерения `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)`; текстовые планы ниже получены отдельным `EXPLAIN (ANALYZE, BUFFERS)` в тех же условиях, поэтому их `Execution Time` может отличаться от медианы. Индексы и `ANALYZE` существуют **до** замеров «после» и удаляются только по окончании. Воспроизведение: чистая БД с `SCALE_RENTALS=25000`, затем `make benchmark`.

Начиная с миграции `008`, индекс `rentals_status_end_idx` постоянно используется приложением. В `make benchmark` сравнение с пробными индексами выполняется внутри транзакции с откатом, который восстанавливает постоянный индекс. Запускайте замеры на отдельной демо-БД, поскольку временное удаление индекса блокирует обращения к таблице аренд до отката.

Пробные индексы: `benchmark_rentals_status_end ON rentals(status,end_at)` и `benchmark_ledger_type_created ON financial_entries(entry_type,created_at)`.

| Запрос | До, медиана мс | После, медиана мс | Ускорение |
|---|---:|---:|---:|
| Доступность `available_quantity(1,now()+10 days,now()+11 days)` | 2.753 | 2.635 | 4.3% |
| Просроченные активные аренды | 0.065 | 0.026 | 60.0% |
| Дневные начисления `rental_charge` | 10.421 | 6.265 | 39.9% |

### Доступность: до
```text
Result  (cost=0.00..0.27 rows=1 width=4) (actual time=2.634..2.634 rows=1 loops=1)
  Buffers: shared hit=603
Planning Time: 0.133 ms
Execution Time: 2.685 ms
```

### Доступность: после
```text
Result  (cost=0.00..0.27 rows=1 width=4) (actual time=2.747..2.747 rows=1 loops=1)
  Buffers: shared hit=498
Planning Time: 0.156 ms
Execution Time: 2.801 ms
```

`Result` описывает внешний вызов функции, а не её внутренний запрос. Пробные индексы не рассчитаны на расчёт доступности. Разница мала; на отдельном текстовом прогоне «после» даже медленнее. Ускорение внутреннего SQL этими планами не доказано.

### Просроченные аренды: до
```text
Limit  (cost=345.91..345.94 rows=12 width=89) (actual time=0.034..0.035 rows=6 loops=1)
  Buffers: shared hit=29
  ->  Sort  (cost=345.91..345.94 rows=12 width=89) (actual time=0.033..0.034 rows=6 loops=1)
        Sort Key: end_at
        Sort Method: quicksort  Memory: 25kB
        Buffers: shared hit=29
        ->  Bitmap Heap Scan on rentals  (cost=303.79..345.69 rows=12 width=89) (actual time=0.026..0.027 rows=6 loops=1)
              Recheck Cond: (status = 'active'::text)
              Filter: (end_at < now())
              Rows Removed by Filter: 6
              Heap Blocks: exact=1
              Buffers: shared hit=29
              ->  Bitmap Index Scan on rentals_client_status_idx  (cost=0.00..303.79 rows=12 width=0) (actual time=0.024..0.024 rows=12 loops=1)
                    Index Cond: (status = 'active'::text)
                    Buffers: shared hit=28
Planning Time: 0.041 ms
Execution Time: 0.064 ms
```

### Просроченные аренды: после
```text
Limit  (cost=0.29..36.28 rows=12 width=89) (actual time=0.014..0.015 rows=6 loops=1)
  Buffers: shared hit=3
  ->  Index Scan using benchmark_rentals_status_end on rentals  (cost=0.29..36.28 rows=12 width=89) (actual time=0.014..0.015 rows=6 loops=1)
        Index Cond: ((status = 'active'::text) AND (end_at < now()))
        Buffers: shared hit=3
Planning Time: 0.031 ms
Execution Time: 0.027 ms
```

До нового индекса существующий индекс по клиенту/статусу отбирает 12 активных строк, затем PostgreSQL фильтрует время и сортирует 6 результатов. Индекс `(status,end_at)` сразу отбирает и упорядочивает строки, число прочитанных буферов уменьшается с 29 до 3. Абсолютный выигрыш невелик из-за малого числа просрочек.

### Выручка по дням: до
```text
Sort  (cost=2690.00..2690.88 rows=353 width=36) (actual time=10.411..10.412 rows=29 loops=1)
  Sort Key: ((created_at)::date)
  Sort Method: quicksort  Memory: 26kB
  Buffers: shared hit=1105
  ->  HashAggregate  (cost=2669.76..2675.06 rows=353 width=36) (actual time=10.395..10.401 rows=29 loops=1)
        Group Key: (created_at)::date
        Batches: 1  Memory Usage: 45kB
        Buffers: shared hit=1105
        ->  Seq Scan on financial_entries  (cost=0.00..2542.54 rows=25445 width=9) (actual time=0.004..7.612 rows=24988 loops=1)
              Filter: (entry_type = 'rental_charge'::text)
              Rows Removed by Filter: 84926
              Buffers: shared hit=1105
Planning Time: 0.032 ms
Execution Time: 10.457 ms
```

### Выручка по дням: после
```text
Sort  (cost=1920.57..1921.45 rows=353 width=36) (actual time=6.155..6.157 rows=29 loops=1)
  Sort Key: ((created_at)::date)
  Sort Method: quicksort  Memory: 26kB
  Buffers: shared hit=281
  ->  HashAggregate  (cost=1900.34..1905.63 rows=353 width=36) (actual time=6.140..6.146 rows=29 loops=1)
        Group Key: (created_at)::date
        Batches: 1  Memory Usage: 45kB
        Buffers: shared hit=281
        ->  Bitmap Heap Scan on financial_entries  (cost=288.64..1773.66 rows=25335 width=9) (actual time=0.334..3.434 rows=24988 loops=1)
              Recheck Cond: (entry_type = 'rental_charge'::text)
              Heap Blocks: exact=258
              Buffers: shared hit=281
              ->  Bitmap Index Scan on benchmark_ledger_type_created  (cost=0.00..282.31 rows=25335 width=0) (actual time=0.317..0.317 rows=24988 loops=1)
                    Index Cond: (entry_type = 'rental_charge'::text)
                    Buffers: shared hit=23
Planning Time: 0.043 ms
Execution Time: 6.197 ms
```

До индексирования планировщик выбрал `Seq Scan` для всех 109 914 проводок (84 926 отброшены). После он применил `Bitmap Index Scan`, читая только страницы с нужным типом: 1105 → 281 буфер. Агрегация и сортировка остались. Это один тип начисления, не весь NS приложения.

Оба индекса увеличивают объём записи при каждом изменении статуса/срока аренды и добавлении финансового события. На меньшем наборе или при другой доле совпадений планировщик вправе выбрать `Seq Scan` и после создания индекса; это не ошибка. Скрипт удаляет экспериментальные индексы после замера. Результаты на другой машине могут отличаться.
