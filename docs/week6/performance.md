
# Week 6 — Database Performance and Indexes

## Project: NAIA ExpressPass

This experiment measures the performance of the waiting-line query before and after adding PostgreSQL indexes.

The development database contains 200,007 tickets, including 200,000 generated test tickets.

## 1. Query Being Tested

```sql
SELECT id
FROM tickets
WHERE service_id = 2
  AND status = 'waiting'
ORDER BY created_at, id;
```

This query supports the waiting queue for a specific baggage-drop lane.

## 2. Before Indexing

The following query was executed before adding the new indexes:

```sql
EXPLAIN ANALYZE
SELECT id
FROM tickets
WHERE service_id = 2
  AND status = 'waiting'
ORDER BY created_at, id;
```

### Actual PostgreSQL Output

```text
Sort  (cost=5516.99..5533.18 rows=6475 width=12) (actual time=13.980..14.430 rows=6489 loops=1)
  Sort Key: created_at, id
  Sort Method: quicksort  Memory: 395kB
  ->  Seq Scan on tickets  (cost=0.00..5107.10 rows=6475 width=12) (actual time=0.015..13.218 rows=6489 loops=1)
        Filter: ((service_id = 2) AND ((status)::text = 'waiting'::text))
        Rows Removed by Filter: 193518
Planning Time: 0.088 ms
Execution Time: 14.689 ms
```

### Observations

- PostgreSQL used a sequential scan.
- It examined 200,007 ticket records.
- Only 6,489 records matched the query.
- The matching records were sorted using quicksort.
- Total execution time was 14.689 ms.


## 3. After Indexing

Three indexes were added through an Alembic migration:

- `ix_tickets_user_id` — speeds up user-related ticket lookups.
- `ix_tickets_waiting` — partial composite index on service_id
  and created_at for tickets with waiting status.
- `ix_tickets_created_at` — supports created_at lookups.

PostgreSQL statistics were refreshed using ANALYZE tickets.

The same query was executed again:

```sql
EXPLAIN ANALYZE
SELECT id
FROM tickets
WHERE service_id = 2
  AND status = 'waiting'
ORDER BY created_at, id;
```

### Actual PostgreSQL Output

```text
Sort  (cost=2757.02..2772.90 rows=6352 width=12) (actual time=3.663..3.920 rows=6489 loops=1)
  Sort Key: created_at, id
  Sort Method: quicksort  Memory: 395kB
  ->  Bitmap Heap Scan on tickets  (cost=153.52..2355.80 rows=6352 width=12) (actual time=0.721..2.953 rows=6489 loops=1)
        Recheck Cond: ((service_id = 2) AND ((status)::text = 'waiting'::text))
        Heap Blocks: exact=2006
        ->  Bitmap Index Scan on ix_tickets_waiting  (cost=0.00..151.93 rows=6352 width=0) (actual time=0.546..0.546 rows=6489 loops=1)
              Index Cond: (service_id = 2)
Planning Time: 0.401 ms
Execution Time: 4.146 ms
```

### Observations

- PostgreSQL used `ix_tickets_waiting`.
- The execution plan changed from a sequential scan to a
  bitmap index scan followed by a bitmap heap scan.
- The query still returned 6,489 matching tickets.
- A sorting step remained because the query also orders by id.
- Total execution time was 4.146 ms.

## 4. Performance Comparison

| Measurement | Before Indexing | After Indexing |
|---|---|---|
| Execution plan | Sequential Scan + Sort | Bitmap Index Scan + Sort |
| Matching tickets | 6,489 | 6,489 |
| Planning time | 0.088 ms | 0.401 ms |
| Execution time | 14.689 ms | 4.146 ms |
| Uses ix_tickets_waiting | No | Yes |

### Improvement

Execution time reduction:

(14.689 - 4.146) / 14.689 * 100 = 71.8%

Speedup:

14.689 / 4.146 = 3.54 times faster

### Analysis

Before indexing, PostgreSQL scanned all 200,007 tickets
and filtered out 193,518 rows that did not match the query.

After adding the partial composite index, PostgreSQL used
ix_tickets_waiting to find matching waiting tickets more
efficiently. Execution time decreased from 14.689 ms to
4.146 ms, approximately a 71.8% reduction.

The index improved the query substantially in this test,
although performance may vary with database size, cache
state, and query workload. Indexes also introduce storage
and write-maintenance costs.

