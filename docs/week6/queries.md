# Week 6 — Advanced SQL Queries

## Part 2: Three-Table JOIN for Staff Dashboard

### Objective

Optimize the staff dashboard by retrieving ticket, passenger, and service information using a single SQL query with JOINs.

### Previous Implementation (Week 4)

The original dashboard retrieved tickets using SQLAlchemy ORM:

```python
stmt = (
    db.select(Ticket)
    .where(Ticket.status.in_(["waiting", "called"]))
    .order_by(Ticket.created_at)
)
queue = db.session.scalars(stmt).all()
```

The staff template accessed related records through `t.user.name`, `t.user.email`, and `t.service.name`. These relationships could trigger additional SQL statements through lazy loading.

### Optimized Implementation (Week 6)

The dashboard now uses a parameterized SQL query with `sqlalchemy.text()`:

```sql
SELECT t.id,
       u.name AS person,
       u.email AS email,
       s.name AS service,
       t.flight_number,
       t.pnr,
       t.bag_count,
       t.status,
       t.created_at
FROM tickets t
JOIN users u ON u.id = t.user_id
JOIN services s ON s.id = t.service_id
WHERE t.status IN ('waiting', 'called')
  AND (
      CAST(:service_id AS integer) IS NULL
      OR t.service_id = :service_id
  )
ORDER BY t.created_at, t.id;
```

The `service_id` parameter allows the staff dashboard to filter tickets by service lane. When no lane is selected, all waiting and called tickets are included.

### Before-and-After SQL Statement Counts

Measurements were performed against the current PostgreSQL database using SQLAlchemy's `before_cursor_execute` event listener.

| Measurement | Week 4 Baseline | Week 6 Optimized |
|---|---:|---:|
| Active tickets rendered | 1 | 1 |
| Ticket retrieval | 1 SELECT | 1 JOIN SELECT |
| Additional passenger lookup | 1 SELECT | 0 |
| Additional service lookup | 1 SELECT | 0 |
| Service filter list | 1 SELECT | 1 SELECT |
| **Total SQL statements** | **4** | **2** |

**Result:** SQL statement count decreased from 4 to 2, a **50% reduction** for the tested dataset.

The Week 4 baseline was reproduced using its historical ORM query and template relationship accesses. The Week 6 result was measured through a test-client request to `GET /staff`, which returned HTTP 200.

### Explanation

The original implementation loaded ticket records first, then fetched related user and service records when the template accessed those relationships.

The optimized implementation uses INNER JOINs to retrieve the required information from `tickets`, `users`, and `services` in one SQL statement. A second statement retrieves the service list used for filtering.

This avoids additional relationship lookups when rendering the queue. The measured reduction applies to the tested dataset of one active ticket; the number of lazy-loading queries in the original implementation depends on the number of distinct related records.

### Validation

- The staff dashboard returned HTTP 200.
- Passenger name, email, flight number, PNR, bag count, service lane, and ticket status were retrieved by the JOIN.
- The dashboard displayed the retrieved information correctly.
- The query uses bound parameters for optional service filtering.
- Both implementations were evaluated against the current database without modifying its records.