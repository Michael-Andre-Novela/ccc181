
# Week 6 — Transaction and Concurrency Testing

## Project: NAIA ExpressPass

NAIA ExpressPass manages baggage-drop queues at NAIA Terminal 3.

The application supports three service lanes:
1. Virtual Slot Drop-off (Pre-booked)
2. Priority Lane (OFW / Senior / PWD / Infant)
3. Standby / Walk-in Bag Drop

This exercise tests how PostgreSQL transactions prevent two ground
staff operators from calling the same passenger simultaneously.

## 1. The Race Condition

In the original Call Next implementation, the application selected
the oldest waiting ticket and then updated its status.

If two staff members pressed Call Next simultaneously, both requests
could read the same waiting ticket before either request updated it.

This could cause both staff members to call the same passenger,
leaving the next passenger uncalled.

## 2. Test Environment

- Database: PostgreSQL 17
- Database name: naiaexpresspass
- Database user: naiaexpresspass
- Application: Flask and SQLAlchemy
- Service tested: Virtual Slot Drop-off (service_id = 1)
- Test tickets: #7 (Adrian Cruz) and #8 (Camille Garcia)

Two PostgreSQL terminal sessions were used to simulate concurrent
staff requests.

## 3. Test A: FOR UPDATE

The following query was executed inside a transaction in Terminal 1:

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

Terminal 1 selected Ticket #7 and kept its transaction open.

The same query was executed inside a transaction in Terminal 2.

### Observed behavior

Terminal 2 waited because Terminal 1 held a row lock on Ticket #7.

After executing COMMIT in Terminal 1, Terminal 2 continued and
was able to finish its query.

Both transactions were then committed.

### Result

Ordinary FOR UPDATE prevents simultaneous access to the locked row,
but the second staff request must wait.

## 4. Test B: FOR UPDATE SKIP LOCKED

Both terminals ran:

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

### Terminal 1 output

```text
BEGIN

 id
----
  7
(1 row)

COMMIT
```

### Terminal 2 output

```text
BEGIN

 id
----
  8
(1 row)

COMMIT
```

### Observed behavior

Terminal 1 selected and locked Ticket #7.

While Terminal 1 held that lock, Terminal 2 immediately selected
Ticket #8 instead of waiting for Ticket #7.

Both transactions committed successfully.

### Result

FOR UPDATE SKIP LOCKED allows concurrent staff requests to select
different available passengers.

Unlike ordinary FOR UPDATE, it skips rows currently locked by
another transaction.

## 5. Comparison

| Test | Terminal 1 | Terminal 2 | Behavior |
|---|---|---|---|
| FOR UPDATE | Ticket #7 | Waited for Ticket #7 | Blocking |
| FOR UPDATE SKIP LOCKED | Ticket #7 | Ticket #8 | No row-lock waiting |

The SKIP LOCKED approach is appropriate for queue processing,
where the next available passenger can be selected while
another staff member handles an already locked ticket.

## 6. Flask Implementation

The application now uses SQLAlchemy's:

```python
.with_for_update(skip_locked=True)
```

The transaction-safe call_next(service_id) function:

1. Filters tickets by the selected service and waiting status.
2. Orders tickets by created_at and id.
3. Selects the oldest available ticket.
4. Locks the selected ticket while skipping locked rows.
5. Updates its status to called.
6. Records its called_at timestamp.
7. Commits the transaction to release the lock.

If no waiting ticket is available, the function returns None.

The /staff/call-next route accepts a service_id, ensuring that
Call Next operates on a specific baggage-drop lane.

## 7. NAIA-Specific Concurrency Problem

### Scenario: Two staff members claiming the same passenger

Two ground staff members at NAIA Terminal 3 operate separate
computers and both press Call Next for the Virtual Slot lane.

Without concurrency protection, both requests might select
Ticket #7 and announce Adrian Cruz simultaneously.

This wastes staff time and could confuse passengers.

### Protection: Row Lock

NAIA ExpressPass uses FOR UPDATE SKIP LOCKED so that the first
transaction locks Ticket #7 while the second transaction
selects Ticket #8.

This prevents two concurrent Call Next requests from claiming
the same waiting ticket.

A row lock is the appropriate protection because the conflict
involves concurrent updates to an existing ticket.

A UNIQUE constraint alone would not prevent two staff requests
from reading and updating the same ticket.

## 8. Conclusion

The two-terminal tests demonstrated that ordinary FOR UPDATE
blocks a competing transaction, while FOR UPDATE SKIP LOCKED
allows another transaction to select a different available ticket.

The Call Next feature now uses a short transaction with row
locking, service-specific selection, and a commit that releases
the lock.

This improves the reliability of NAIA ExpressPass when multiple
ground staff operators manage passenger queues simultaneously.
