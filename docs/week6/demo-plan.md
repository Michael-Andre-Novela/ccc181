
# NAIA ExpressPass — Week 6 Demonstration Plan

**Course:** CCC181  
**Application:** NAIA ExpressPass  
**Setting:** NAIA Terminal 3 Departures Hall  
**Initial presentation:** December 2, 2026  
**Final demonstration:** December 16, 2026  
**Initial presentation duration:** 7 minutes  
**Branch:** `feature/week6-api`

## Initial Presentation — December 2, 2026

| Time | Part | What I Will Show |
|---|---|---|
| 0:00–1:00 | Problem | Introduce NAIA Terminal 3 baggage-drop queues, the passenger and ground staff personas, and the NAIA ExpressPass MVP. |
| 1:00–3:00 | User flow | Demonstrate the passenger joining a queue using a phone-width screen, viewing their ticket and queue position, and staff calling and serving the passenger. |
| 3:00–4:00 | Data | Show the database ERD, inspect a ticket in PostgreSQL using psql, and demonstrate the Reports page with daily summaries and lane backlog. |
| 4:00–6:00 | API | Run the Postman collection containing 17 requests and 45 assertions. Then demonstrate an invalid request returning HTTP 422 or an invalid status transition returning HTTP 409. |
| 6:00–7:00 | Code | Explain the `call_next()` query, focusing on `FOR UPDATE SKIP LOCKED`, and how it helps avoid two staff members calling the same ticket simultaneously. |

## 1. Problem — 1 Minute

NAIA ExpressPass is a baggage-drop queue management system designed for NAIA Terminal 3 Departures Hall.

Passengers can face uncertainty about when their baggage will be processed, while ground staff need a reliable way to manage multiple service lanes.

The application supports three service lanes:

1. Virtual Slot Drop-off (Pre-booked)
2. Priority Lane (OFW, Senior, PWD, Infant)
3. Standby / Walk-in Bag Drop

### Personas

**Passenger — Ramon Santos**

Ramon is an overseas Filipino worker who needs a convenient way to join the appropriate baggage-drop queue and monitor his position on his phone.

**Ground Staff — Bea Bee**

Bea manages passenger queues and needs to see waiting tickets, filter service lanes, call the next passenger, and record the outcome.

### MVP

The minimum viable product allows passengers to join a queue and monitor their position, while staff manage tickets through a dashboard.

Week 6 extends the application with advanced SQL queries, reports, concurrency protection, performance indexes, and a REST API.

## 2. User Flow — 2 Minutes

### Passenger demonstration

1. Open the application at `http://127.0.0.1:5000`.
2. Switch the browser to a phone-width viewport.
3. Select the option to join the queue.
4. Enter valid passenger, flight, and baggage information.
5. Choose one of the available service lanes.
6. Submit the form.
7. Show the ticket page, queue position, and number of passengers ahead.
8. Explain that the ticket status is refreshed periodically without requiring a full page reload.

### Staff demonstration

1. Open `/staff`.
2. Show the waiting-list table and lane filter.
3. Demonstrate calling the next passenger from a selected service lane.
4. Show the updated ticket status.
5. Mark the passenger as served.
6. Briefly explain how the same ticket is represented consistently in PostgreSQL.

**Main point:** The passenger and staff interfaces use the same database-backed queue information.

## 3. Data — 1 Minute

### ERD

Show the entity relationship diagram for:

- `users`
- `services`
- `tickets`

Explain that a ticket belongs to one user and one service through foreign keys.

### PostgreSQL demonstration

Open psql and run:

```sql
SELECT
    t.id,
    u.name,
    s.name AS service,
    t.status,
    t.created_at
FROM tickets AS t
JOIN users AS u ON u.id = t.user_id
JOIN services AS s ON s.id = t.service_id
ORDER BY t.created_at DESC
LIMIT 5;
```

Explain how JOIN combines passenger information, service information, and ticket information.

### Reports page

Open `/staff/reports`.

Show:

- Daily ticket counts and outcomes
- Served percentage
- Average waiting time
- Per-service backlog

Explain that these results are calculated using SQL aggregation instead of manually counting database rows.

## 4. API — 2 Minutes

### Postman collection

Open the NAIA ExpressPass API collection.

Run all 17 requests using the Collection Runner.

Expected verification:

- 17 requests executed
- 45 assertions passed
- 0 failed requests
- 0 failed assertions

### Successful API request

Show a successful `GET /api/v1/services` request.

Explain that the endpoint returns JSON containing the available services.

### Failed API request

Send:

```http
POST /api/v1/tickets
Content-Type: application/json
```

With this intentionally invalid JSON body:

```json
{
  "name": "John Doe",
  "email": "john.doe@example.com",
  "service_id": 1,
  "flight_number": "PR-123",
  "pnr": "ABC123",
  "bag_count": 0
}
```

Expected response:

**HTTP 422 Unprocessable Content**

Explain that the API rejects invalid baggage counts and returns structured validation errors.

Alternatively, demonstrate an invalid ticket status transition that returns HTTP 409 Conflict.

## 5. Code — 1 Minute

Open `queries.py` and locate the `call_next(service_id)` implementation.

Explain:

1. The query selects a waiting ticket from the requested service lane.
2. Tickets are considered in queue order.
3. `FOR UPDATE` locks a selected ticket during the transaction.
4. `SKIP LOCKED` avoids selecting a ticket already locked by another staff transaction.
5. The selected ticket is updated to `called`.
6. The transaction commits, making the change available to other requests.

**Main point:** Concurrency control helps ensure two ground staff members do not call the same waiting passenger.

## Failure and Backup Plan

### Before my presentation

1. Start Docker and verify that PostgreSQL is running.
2. Apply database migrations if necessary.
3. Seed the three baggage-drop services.
4. Prepare a small set of valid demonstration tickets.
5. Start the Flask application.
6. Confirm that `/staff`, `/staff/reports`, and the ticket page load correctly.
7. Open the Postman collection and check the `base_url` variable.
8. Prepare the ERD, psql terminal, source code, and browser tabs.
9. Keep screenshots of the passenger interface, staff dashboard, Reports page, successful API response, error response, and passing Postman tests.

### If something fails

- **Database unavailable:** Check Docker and PostgreSQL container status.
- **Flask unavailable:** Restart the Flask development server.
- **Postman fails:** Show the previously captured Collection Runner results and API response screenshots.
- **Internet unavailable:** Continue with the locally running application and saved screenshots.
- **Live demonstration takes too long:** Prioritize the passenger flow, Reports page, successful and failed API requests, and concurrency explanation.

## Anticipated Questions and Answers

### Data: Why these tables and keys?

The database separates users, services, and tickets because each represents a different entity.

A user may create multiple tickets, and a service may have multiple tickets. The `tickets` table connects them through `user_id` and `service_id` foreign keys.

This avoids repeatedly storing passenger and service details in every ticket.

### Data: What happens on delete?

The application distinguishes between leaving a queue and deleting a ticket.

Leaving the queue changes the ticket status to `left`, preserving its record for reporting.

Deleting a ticket through the API removes that ticket record. Service deletion is restricted by the application when tickets reference the service, protecting historical relationships.

### Queries: Walk me through this join.

The waiting-list query joins `tickets` with `users` and `services`.

The ticket record supplies the queue status and timestamps, the user record supplies passenger details, and the service record identifies the baggage-drop lane.

This allows staff to view complete queue information with one query instead of retrieving related records individually.

### Queries: Where is your index used?

The database includes a partial index on waiting tickets:

`ix_tickets_waiting`

It indexes `service_id` and `created_at` for tickets where `status = 'waiting'`.

In the performance experiment, PostgreSQL used this index through a Bitmap Index Scan when retrieving waiting tickets.

Execution time decreased from 14.689 ms to 4.146 ms for the tested query on a database with approximately 200,000 tickets.

### Concurrency: What if two users do this at the same moment?

If two staff members call the next passenger simultaneously, they could otherwise attempt to select the same waiting ticket.

The application uses `FOR UPDATE SKIP LOCKED` to prevent the second transaction from selecting a row already locked by the first.

A two-terminal PostgreSQL test demonstrated how the locking behavior works.

### API design: Why this status code?

The API uses different HTTP status codes to identify the outcome:

- `200 OK` for successful retrievals and updates.
- `201 Created` when a new ticket is created.
- `204 No Content` after successful deletion.
- `400 Bad Request` for invalid query parameters.
- `404 Not Found` for a missing resource.
- `405 Method Not Allowed` for an unsupported HTTP method.
- `409 Conflict` for an invalid ticket status transition or an empty call-next queue.
- `422 Unprocessable Content` for invalid submitted data.

### API design: Why PATCH and not PUT?

PATCH is appropriate because the client changes only selected fields, such as a ticket's status or a service's active state.

PUT conventionally represents replacing the resource's complete state.

### Validation: What stops bad data if someone skips the form?

Validation happens on the Flask server as well as in the web form.

The REST API checks submitted fields such as required values, valid service IDs, six-character PNRs, and baggage counts from one to four.

Database constraints and foreign keys provide additional protection against invalid stored data.

### Process: Show the issue, branch, and pull request.

Open GitHub and show:

- Week 6 issue: `#6`
- Feature branch: `feature/week6-api`
- The commits implementing advanced queries and REST API features
- The Week 6 pull request into `main`

Explain that the work was developed and committed on a feature branch before review and merging.

## Final Demonstration — December 16, 2026

The final presentation will reuse the web application and API demonstration, incorporate feedback received on December 2, and add approximately 2–3 minutes showing the Flutter application from the next activity.

The Flutter demonstration should show:

1. A relevant passenger-facing interaction using the mobile interface.
2. A request from Flutter to the Flask REST API.
3. The resulting data or status displayed in the Flutter app.
4. Any improvements implemented following the initial presentation.

## Rehearsal

Perform at least one complete rehearsal with a timer.

Target duration: **7 minutes**

Record the actual rehearsal duration and note which transitions need to be shortened.

**Rehearsal duration:** To be recorded after practice.  
**Adjustments:** To be recorded after practice.
