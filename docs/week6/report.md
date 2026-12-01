
# NAIA ExpressPass — CCC181 Week 6 Report

## 1. Title Details

| Field | Details |
|---|---|
| Application | **NAIA ExpressPass** |
| Setting | NAIA Terminal 3 Departures Hall — baggage drop-off counters |
| Student | Michael Andre L. Novela |
| Student ID | 2024-1328 |
| Section | CS3B |
| Date | December 2, 2026 |
| Branch | `feature/week6-api` |
| GitHub issue | [Issue #6](https://github.com/Michael-Andre-Novela/ccc181/issues/6) |
| Pull request | [PR #7](https://github.com/Michael-Andre-Novela/ccc181/pull/7) |

NAIA ExpressPass is a Flask and PostgreSQL baggage-drop queue management application. Passengers can join one of three service lanes—Virtual Slot Drop-off, Priority Lane, or Standby / Walk-in Bag Drop—and monitor their position. Ground staff can filter queues, call or serve passengers, and inspect operational reports.

Week 6 adds advanced SQL queries, reporting, concurrency protection, database indexes, and a versioned REST API.

## 2. Plan

The [Week 6 plan](plan.md) maps seven operational questions to queries and eight endpoints to requirements.

The questions cover the staff waiting list, per-lane queue positions, daily ticket outcomes, service performance, unusually long waits, live lane backlog, and the safe selection of the next passenger.

The API follows the `/api/v1` prefix so the existing web application and a future Flutter client can access the same queue data.

See the [REST API documentation](../api.md) and [requirements](../requirements.md).

## 3. Queries

### 3.1 Three-Table JOIN — Staff Waiting List

**Requirements:** FR-08, FR-11
**Location:** `/staff`

```sql
SELECT
    t.id,
    u.name AS person,
    u.email,
    s.name AS service,
    t.flight_number,
    t.pnr,
    t.bag_count,
    t.status,
    t.created_at,
    t.created_at < now() - (
        SELECT AVG(called_at - created_at)
        FROM tickets
        WHERE called_at IS NOT NULL
    ) AS waiting_long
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

This query combines each ticket with its passenger and selected service in one database call and supports an optional bound lane filter.

In the measured test, the older ORM/lazy-loading implementation issued **four SQL statements**, versus **two** for the optimized dashboard—a **50% reduction in statement count** for that test.

![Staff dashboard with joined ticket, passenger, and service data](screenshots/staff-dashboard.png)

### 3.2 Window Functions — Queue Position

**Requirements:** FR-05, FR-06
**Location:** Passenger ticket page and ticket status JSON/API

```sql
WITH line AS (
    SELECT
        id,
        ROW_NUMBER() OVER (
            PARTITION BY service_id
            ORDER BY created_at, id
        ) AS position,
        COUNT(*) OVER (
            PARTITION BY service_id
        ) AS in_line
    FROM tickets
    WHERE status = 'waiting'
)
SELECT position, in_line
FROM line
WHERE id = :ticket_id;
```

`ROW_NUMBER()` assigns a waiting ticket its place in line, while `COUNT(*)` returns the number of waiting tickets in the same service lane.

Both functions partition by `service_id`, ensuring tickets from one baggage-drop lane do not affect another lane's queue position.

The captured passenger view shows **Ticket #14**, waiting in Priority Lane, with the message **"You're next!"**

![Passenger ticket showing the next-in-line message](screenshots/queue-position.png)

### 3.3 Report One — Daily Operations Summary

**Requirements:** FR-07, FR-10, FR-15
**Location:** `/staff/reports`

```sql
WITH daily AS (
    SELECT
        (created_at AT TIME ZONE 'Asia/Manila')::date AS day,
        COUNT(*) AS joined,
        COUNT(*) FILTER (
            WHERE status = 'served'
        ) AS served,
        COUNT(*) FILTER (
            WHERE status = 'no-show'
        ) AS no_show,
        COUNT(*) FILTER (
            WHERE status = 'left'
        ) AS left_queue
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

The Common Table Expression (CTE) groups ticket outcomes by the **Philippine calendar date**.

Conditional aggregate `FILTER` clauses count different ticket statuses and calculate the percentage served.

The newer screenshot, captured after the controlled Part 4 experiment, shows:

- 6 tickets joined on December 2, 2026
- 0 served
- 0 no-show
- 0 left
- 0.0% served

The historical correctness test in Section 4 used a different dataset.

![Daily Operations Summary from the later development dataset](screenshots/daily-summary.png)

### 3.4 Report Two — Today's Service Performance

**Requirements:** FR-08, FR-12
**Location:** `/staff/reports`

```sql
SELECT
    s.name,
    COUNT(t.id) AS tickets,
    AVG(t.called_at - t.created_at) AS avg_wait
FROM services s
LEFT JOIN tickets t
    ON t.service_id = s.id
   AND (
       t.created_at AT TIME ZONE 'Asia/Manila'
   )::date = (
       now() AT TIME ZONE 'Asia/Manila'
   )::date
GROUP BY s.name
ORDER BY tickets DESC, s.name;
```

The `LEFT JOIN` retains service lanes even when they have **zero tickets**.

`AVG` calculates the interval between the time a passenger joins the queue and the time the passenger is called.

In the newer screenshot:

| Service Lane | Tickets Today | Average Wait |
|---|---:|---|
| Virtual Slot Drop-off | 6 | 2 minutes |
| Priority Lane | 0 | — |
| Standby / Walk-in Bag Drop | 0 | — |

![Today's Service Performance, including empty lanes](screenshots/service-performance.png)

### 3.5 Scalar Subquery — Waiting Long Indicator

**Requirements:** FR-08, FR-09
**Location:** `/staff`

The following expression is part of the staff waiting-list query:

```sql
t.created_at < now() - (
    SELECT AVG(called_at - created_at)
    FROM tickets
    WHERE called_at IS NOT NULL
) AS waiting_long
```

The scalar subquery calculates the historical average interval between ticket creation and being called.

The outer expression compares each ticket's creation time against this threshold.

When the comparison evaluates to true, the staff dashboard displays a **Waiting long** badge.

If no tickets have previously been called, the average is `NULL`, so the comparison does not evaluate to true.

The screenshot shows these badges in the staff dashboard.

![Waiting-long indicators in the staff dashboard](screenshots/waiting-long.png)

### 3.6 Persona Report — Live Lane Backlog

**Requirement:** FR-08 (operational backlog); complementary to FR-15
**Persona:** Bea Bee, Ground Staff
**Location:** `/staff/reports`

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

Bea needs a lane-by-lane overview of active passengers to identify which baggage-drop counters need attention.

The query counts waiting and called tickets separately while excluding served, no-show, and left tickets.

The newer screenshot shows:

| Service Lane | Waiting | Called | Total Active |
|---|---:|---:|---:|
| Virtual Slot Drop-off | 1 | 5 | 6 |
| Priority Lane | 0 | 0 | 0 |
| Standby / Walk-in Bag Drop | 0 | 0 | 0 |

![Live Lane Backlog report for ground operations](screenshots/lane-backlog.png)

The SQL statements and original verification results are documented in [queries.md](queries.md).

### 3.7 FR-15 — Daily Left-Queue Counts by Lane

**Requirement:** FR-15  
**Location:** `/staff/reports`

The additional report groups tickets whose final status is `left` by baggage-drop lane and Philippine calendar date.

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

This directly reports lane-grouped departures instead of confusing them with the live backlog of waiting and called tickets.

**Limitation:** There is no `left_at` column in the current schema, so the date indicates **when each ticket joined**, not necessarily when it left. A separate departure timestamp should be added for accurate departure-day reporting.

The earlier five-ticket dataset contained one Standby ticket with status `left`, so that dataset would produce a count of one for Standby on December 2. This newly added query has **not been separately tested against that historical dataset**.

The captured Reports screenshots predate this additional table. No screenshot of the new table is available yet.

## 4. Correctness

On December 2, 2026, the Part 4 SQL reports were manually checked against a **controlled five-ticket dataset**.

The expected values were calculated by hand before comparing them with the actual database query results.

### Test Dataset

| Ticket | Passenger | Service Lane | Status |
|---|---|---|---|
| #4 | Maria Santos | Priority | served |
| #5 | Pedro Reyes | Priority | served |
| #6 | Sofia Mendoza | Standby | left |
| #7 | Adrian Cruz | Virtual Slot | waiting |
| #8 | Camille Garcia | Virtual Slot | waiting |

### Daily Summary — Expected versus Actual

| Measurement | Expected | Actual | Match |
|---|---:|---:|---|
| Joined | 5 | 5 | Yes |
| Served | 2 | 2 | Yes |
| No-show | 0 | 0 | Yes |
| Left | 1 | 1 | Yes |
| Served percentage | 40.0% | 40.0% | Yes |

The manual served percentage was calculated as:

`(2 / 5) × 100 = 40.0%`

### Service Performance — Expected versus Actual

| Lane | Expected Tickets | Actual Tickets | Match |
|---|---:|---:|---|
| Priority | 2 | 2 | Yes |
| Virtual Slot | 2 | 2 | Yes |
| Standby | 1 | 1 | Yes |

For Priority Lane, the historical test recorded an average wait of approximately **54 minutes and 16 seconds**.

The other two lanes had no called tickets in that dataset, so their average wait was `NULL`.

### Live Lane Backlog — Expected versus Actual

| Lane | Expected Waiting | Actual Waiting | Expected Called | Actual Called | Match |
|---|---:|---:|---:|---:|---|
| Priority | 0 | 0 | 0 | 0 | Yes |
| Virtual Slot | 2 | 2 | 0 | 0 | Yes |
| Standby | 0 | 0 | 0 | 0 | Yes |

All manually calculated results matched the SQL output.

**Note:** The screenshots in Section 3 were captured later using the development database after additional API testing. Therefore, they legitimately show different ticket totals from the historical five-ticket test dataset.

The controlled verification results are preserved in [queries.md](queries.md).

## 5. Concurrency

### The Race Condition

At NAIA Terminal 3, two ground staff members might press **Call Next** simultaneously for the same service lane.

Without transaction protection, both requests could read the same oldest waiting ticket before either updates its status.

This could result in the same passenger being called twice, creating confusion and leaving the next passenger waiting unnecessarily.

### Two-Terminal PostgreSQL Test

The concurrency experiment used two PostgreSQL sessions and waiting tickets #7 and #8 in Virtual Slot Drop-off, service ID 1.

### Test A — Ordinary FOR UPDATE

```sql
BEGIN;

SELECT id
FROM tickets
WHERE service_id = 1
  AND status = 'waiting'
ORDER BY created_at, id
LIMIT 1
FOR UPDATE;
```

Terminal 1 selected and locked **Ticket #7**.

Terminal 2 attempted the same query but had to wait until Terminal 1 released the row lock.

This demonstrated that ordinary `FOR UPDATE` prevents simultaneous access to a locked row but can cause a competing transaction to block.

### Test B — FOR UPDATE SKIP LOCKED

```sql
BEGIN;

SELECT id
FROM tickets
WHERE service_id = 1
  AND status = 'waiting'
ORDER BY created_at, id
LIMIT 1
FOR UPDATE SKIP LOCKED;
```

The results were:

| Test | Terminal 1 | Terminal 2 | Observation |
|---|---|---|---|
| `FOR UPDATE` | Ticket #7 | Waited for #7 | Blocking |
| `FOR UPDATE SKIP LOCKED` | Ticket #7 | Ticket #8 | Skipped locked row |

With `SKIP LOCKED`, Terminal 2 selected Ticket #8 instead of waiting for Ticket #7.

### Flask Implementation

The application implements this behavior using SQLAlchemy:

```python
.with_for_update(skip_locked=True)
```

The `call_next(service_id)` function:

1. Filters tickets by service lane and waiting status.
2. Orders tickets by creation timestamp and ticket ID.
3. Selects the oldest available ticket.
4. Locks the row while skipping already locked tickets.
5. Updates its status to `called`.
6. Records the `called_at` timestamp.
7. Commits the database transaction.

This prevents concurrent staff requests from claiming the same waiting ticket.

The original two-terminal observations are documented in [concurrency.md](concurrency.md).

## 6. Performance

### Test Setup

The waiting-ticket query was measured using PostgreSQL's `EXPLAIN ANALYZE`.

The development database contained **200,007 tickets**, including **200,000 generated test records**.

The tested query retrieved waiting tickets for Priority Lane, service ID 2.

```sql
EXPLAIN ANALYZE
SELECT id
FROM tickets
WHERE service_id = 2
  AND status = 'waiting'
ORDER BY created_at, id;
```

### Before Indexing

The original execution plan used a sequential scan followed by sorting.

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

PostgreSQL examined the 200,007 ticket records and returned 6,489 matching rows.

### After Indexing

Three indexes were added using an Alembic migration:

- `ix_tickets_user_id`
- `ix_tickets_waiting`
- `ix_tickets_created_at`

The partial composite index `ix_tickets_waiting` indexes `service_id` and `created_at` for rows whose status is `waiting`.

After indexing, PostgreSQL used a Bitmap Index Scan followed by a Bitmap Heap Scan and Sort.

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

### Performance Comparison

| Measurement | Before Indexing | After Indexing |
|---|---|---|
| Access plan | Sequential Scan + Sort | Bitmap Index Scan + Sort |
| Matching tickets | 6,489 | 6,489 |
| Planning time | 0.088 ms | 0.401 ms |
| Execution time | **14.689 ms** | **4.146 ms** |

Execution time reduction:

`(14.689 - 4.146) / 14.689 × 100 = 71.8%`

The indexed query was approximately **3.54 times faster** in the recorded experiment.

PostgreSQL still performed sorting because the requested ordering included `id`.

These measurements demonstrate improvement for the tested workload, although actual performance can vary depending on database size, caching, and query conditions.

The complete recorded execution plans are available in [performance.md](performance.md).

## 7. REST API

NAIA ExpressPass provides a JSON REST API using the `/api/v1` prefix.

The API uses snake_case field names and standard HTTP status codes.

### Endpoint Reference

| Method | Endpoint | Purpose | Success |
|---|---|---|---|
| `GET` | `/api/v1/services` | List active service lanes | `200` |
| `GET` | `/api/v1/tickets` | List and filter tickets | `200` |
| `GET` | `/api/v1/tickets/{id}` | Retrieve a ticket and queue position | `200` |
| `POST` | `/api/v1/tickets` | Join a queue | `201` |
| `PATCH` | `/api/v1/tickets/{id}` | Update ticket status | `200` |
| `DELETE` | `/api/v1/tickets/{id}` | Delete a ticket | `204` |
| `POST` | `/api/v1/services/{id}/call-next` | Call the next waiting passenger | `200` |
| `PATCH` | `/api/v1/services/{id}` | Activate or deactivate a service | `200` |

### Successful API Request

A valid `POST /api/v1/tickets` creates a new queue ticket.

The API returns HTTP `201 Created`, a ticket object with status `waiting`, and a `Location` header pointing to the newly created resource.

A successful ticket retrieval returns HTTP `200 OK` with its service, status, creation timestamp, and queue information.

### Failed API Request

An invalid ticket creation request containing:

```json
{
  "bag_count": 0
}
```

is rejected because baggage count must be between one and five.

The API returns HTTP `422` with a field-specific JSON error:

```json
{
  "errors": {
    "bag_count": "Must be an integer from 1 to 5."
  },
  "status": 422,
  "title": "Invalid ticket."
}
```

Other error scenarios include:

- `404 Not Found` for missing resources.
- `409 Conflict` for invalid status transitions.
- `400 Bad Request` for invalid query parameters.
- `405 Method Not Allowed` for unsupported HTTP methods.

The API validates submitted data on the server, preventing clients from bypassing application rules by skipping the HTML form.

Separate screenshots of the successful and failed API responses were not preserved. The actual captured request and response examples remain documented in [REST API Documentation](../api.md).

### Current Security Limitation

The development API does not yet implement authentication or authorization.

Staff-changing endpoints should be restricted before public deployment.

## 8. Tests

The REST API was tested using a Postman collection containing **17 requests**.

These tests cover the eight API endpoints and include successful operations and expected failure scenarios.

Test cases include:

- Valid and invalid ticket creation
- Successful and missing-ticket retrieval
- Valid and invalid ticket status updates
- Successful Call Next operations
- Invalid service errors
- Ticket deletion and repeated deletion
- Valid and invalid service updates
- Service listing
- Unsupported HTTP methods
- Ticket filtering and pagination
- Invalid query parameters

### Postman Collection Runner

The complete collection passed in the Postman application with **17 requests, 45 assertions, and zero errors**.

### Exported Collection Verification

The exported Postman Collection v2.1 JSON was also executed using Newman.

The final Newman run confirmed:

| Newman Verification Metric | Executed | Failed |
|---|---:|---:|
| Iterations | 1 | 0 |
| Requests | 17 | **0** |
| Test scripts | 17 | **0** |
| Assertions | 45 | **0** |

![Newman verification showing 17 successful requests and 45 assertions](screenshots/newman-runner.png)

The screenshot is from an actual Newman execution of the exported collection JSON.

The original Postman Collection Runner screenshot was not preserved, but the results were confirmed during testing.

A fresh Newman run against the updated API again passed **17 requests and 45 assertions with zero failures** (1,598 ms total; 12 ms average response time). The new results are recorded in [test-output.txt](test-output.txt). The existing screenshot is from the earlier successful run.

The exported collection is available here:

[NAIA ExpressPass Postman Collection v2.1](naiaexpresspass.postman_collection.json)

## 9. Reflection

The most challenging part of Week 6 was coordinating correct queue behavior with advanced database operations.

The waiting list and position query must reflect distinct service lanes, while reporting must distinguish active backlogs from historical outcomes.

Staff operations also need to remain reliable when multiple people perform actions simultaneously.

Testing `FOR UPDATE` against `FOR UPDATE SKIP LOCKED` in two PostgreSQL terminals demonstrated the importance of database-level concurrency control.

The performance experiment was also valuable because it showed why database indexing should be evaluated using actual execution plans rather than assumptions.

Adding the waiting-ticket index significantly improved the measured execution time, although it did not eliminate every operation, such as sorting.

### Improvement Before Flutter Integration

Before connecting the Flutter application, I would prioritize implementing authentication and role-based authorization in the REST API.

Currently, the development API does not verify whether a caller is a passenger or ground staff.

Protecting staff-only operations would reduce the risk of unauthorized ticket updates and service management actions.

I would also improve how the Flutter client handles HTTP `422` validation errors and HTTP `409` conflict responses, ensuring users receive clear explanations when an operation cannot be completed.

## 10. Declaration

I used **ChatGPT (OpenAI)** as an AI-assisted development and documentation tool during Week 6.

It assisted with interpreting assignment instructions, discussing SQL query design, reviewing Flask and SQLAlchemy implementation changes, preparing REST API tests, troubleshooting Postman collection conversion, and drafting documentation.

I reviewed the implementation and verified its behavior using the local application and test runs.

Other tools used include:

- **PostgreSQL and psql** — database queries, transaction testing, and performance measurements.
- **Flask and SQLAlchemy** — web application, database models, and API implementation.
- **Docker** — PostgreSQL development environment.
- **Postman** — API request testing and collection execution.
- **Newman** — verification of the exported Postman collection.
- **Git and GitHub** — version control, issue tracking, and feature development.

The reported SQL execution times, concurrency observations, and API test results are based on recorded Week 6 experiments.

The application screenshots were captured later using the development database and are labeled separately from the original controlled verification dataset.
