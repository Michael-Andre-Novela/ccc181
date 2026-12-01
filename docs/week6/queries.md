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


---

# Part 4: Reports, Aggregates, CTEs, and Subqueries

## 4a. Daily Summary

The daily summary groups tickets by their Philippine calendar date.
It uses GROUP BY and FILTER to count ticket outcomes, and a CTE
to calculate the percentage served.

```sql
WITH daily AS (
    SELECT
        (created_at AT TIME ZONE 'Asia/Manila')::date AS day,
        COUNT(*) AS joined,
        COUNT(*) FILTER (WHERE status = 'served') AS served,
        COUNT(*) FILTER (WHERE status = 'no-show') AS no_show,
        COUNT(*) FILTER (WHERE status = 'left') AS left_queue
    FROM tickets
    GROUP BY 1
)
SELECT
    day,
    joined,
    served,
    no_show,
    left_queue,
    ROUND(100.0 * served / joined, 1) AS served_pct
FROM daily
ORDER BY day DESC
LIMIT 7;
```

## 4b. Today's Service Performance

This query uses LEFT JOIN to include all service lanes, even
those without tickets. AVG calculates the average time between
ticket creation and the passenger being called.

```sql
SELECT
    s.name,
    COUNT(t.id) AS tickets,
    AVG(t.called_at - t.created_at) AS avg_wait
FROM services s
LEFT JOIN tickets t
    ON t.service_id = s.id
   AND (t.created_at AT TIME ZONE 'Asia/Manila')::date
       = (now() AT TIME ZONE 'Asia/Manila')::date
GROUP BY s.name
ORDER BY tickets DESC, s.name;
```

## 4c. Waiting Long Subquery

The staff dashboard uses a scalar subquery to compare each
ticket's waiting time against the historical average time
between joining and being called.

The following expression is included in WAITING_LIST:

```sql
t.created_at < now() - (
    SELECT AVG(called_at - created_at)
    FROM tickets
    WHERE called_at IS NOT NULL
) AS waiting_long
```

A "Waiting long" badge appears when this expression returns
TRUE. If no ticket has been called, the average is NULL and
the badge is not displayed.

## 4d. Custom Report: Live Lane Backlog

Staff persona: Bea Bee, NAIA Terminal 3 ground operations.

Bea needs to monitor the number of waiting and called
passengers across baggage-drop lanes to identify where
staff attention is needed.

The report uses LEFT JOIN, GROUP BY, and FILTER to show
the current backlog of every service lane.

```sql
SELECT
    s.name AS service,
    COUNT(t.id) FILTER (
        WHERE t.status = 'waiting'
    ) AS waiting,
    COUNT(t.id) FILTER (
        WHERE t.status = 'called'
    ) AS called,
    COUNT(t.id) AS active_total
FROM services s
LEFT JOIN tickets t
    ON t.service_id = s.id
   AND t.status IN ('waiting', 'called')
GROUP BY s.id, s.name
ORDER BY active_total DESC, s.name;
```

The Reports page is available at /staff/reports.

## 4e. Manual Verification

Verification date: December 2, 2026 (Asia/Manila).

Test dataset:

| Ticket | Passenger | Service | Status |
|---|---|---|---|
| #4 | Maria Santos | Priority | served |
| #5 | Pedro Reyes | Priority | served |
| #6 | Sofia Mendoza | Standby | left |
| #7 | Adrian Cruz | Virtual Slot | waiting |
| #8 | Camille Garcia | Virtual Slot | waiting |

### Daily Summary Verification

| Query | Expected (by hand) | Actual | Match? |
|---|---|---|---|
| Daily summary, Dec 2 | Joined 5, served 2, no-show 0, left 1, 40.0% | Joined 5, served 2, no-show 0, left 1, 40.0% | Yes |

Manual calculation:

Served percentage = (2 / 5) * 100 = 40.0%

### Service Performance Verification

| Service | Expected tickets | Actual tickets | Match? |
|---|---|---|---|
| Priority Lane | 2 | 2 | Yes |
| Virtual Slot Drop-off | 2 | 2 | Yes |
| Standby / Walk-in | 1 | 1 | Yes |

The Priority Lane's average wait was 54 minutes and
approximately 16 seconds, calculated from the two recorded
call times. The other lanes returned NULL because no
passengers created today had been called in those lanes.

### Live Backlog Verification

| Service | Expected waiting | Actual waiting | Expected called | Actual called | Match? |
|---|---|---|---|---|---|
| Priority Lane | 0 | 0 | 0 | 0 | Yes |
| Virtual Slot Drop-off | 2 | 2 | 0 | 0 | Yes |
| Standby / Walk-in | 0 | 0 | 0 | 0 | Yes |

The live backlog excludes served, left, and no-show tickets.

### Conclusion

All report counts matched the manually calculated expectations.

The daily summary correctly groups tickets by Philippine
date, the service performance report includes all three
lanes, and the custom report correctly tracks active
passenger backlogs.


## 4f. FR-15: Daily Left-Queue Counts by Lane

The `/staff/reports` page now includes a table of tickets with final
status `left`, grouped by baggage-drop lane and Philippine local date.

```sql
SELECT
    (t.created_at AT TIME ZONE 'Asia/Manila')::date AS day,
    s.name AS service,
    COUNT(*) AS left_count
FROM tickets t
JOIN services s ON s.id = t.service_id
WHERE t.status = 'left'
GROUP BY 1, s.id, s.name
ORDER BY day DESC, s.name
LIMIT 100;
```

**Date limitation:** Tickets do not currently record the timestamp when
they changed to `left`. Therefore, the date denotes the day the passenger
joined the queue, not necessarily the day the passenger left.

For the Part 4 five-ticket verification dataset, the expected
`left_count` was 1 for Standby / Walk-in on December 2, 2026,
and 0 for the other lanes. This particular grouped query was added
after the original Part 4 verification, so those counts are an
expected result based on the recorded dataset, **not a separately
observed test run**.

