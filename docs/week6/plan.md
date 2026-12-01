# Week 6 — Advanced Queries and REST API Plan



## 1a. Questions the Application Must Answer

| Question | Who asks? | Requirement | Kind of query |
| --- | --- | --- | --- |
| Which passengers are waiting or called, including their names, flight numbers, baggage counts, and selected lanes? | Bea Bee (Ground Staff) | FR-08, FR-11 | INNER JOIN of tickets, users, and services |
| What is my position and how many passengers are waiting in my lane? | Ramon Santos (Passenger) | FR-05, FR-06 | ROW_NUMBER() and COUNT() window functions partitioned by service_id |
| How many passengers joined, were served, missed their turn, or left each day? | Ground Staff | FR-07, FR-10, FR-15 | GROUP BY, FILTER, and CTE |
| How many tickets were created today for each baggage drop-off lane, including empty lanes? | Ground Staff | FR-08, FR-12 | LEFT JOIN and GROUP BY |
| Which waiting passengers have exceeded the average waiting time? | Ground Staff | FR-08, FR-09 | Scalar subquery |
| How many passengers left before being served, grouped by lane? | Bea Bee (Ground Staff) | FR-15 | Conditional aggregation and JOIN |
| Who should be called next without two staff requests selecting the same passenger? | Ground Staff | FR-09 | FOR UPDATE SKIP LOCKED transaction |

## 1b. REST API Endpoint Plan

All endpoints use the `/api/v1` prefix and return JSON.

| Method and Path | Purpose | Success | Errors | Requirement |
| --- | --- | --- | --- | --- |
| `GET /api/v1/services` | List active baggage drop-off lanes | 200 | — | FR-03, FR-12 |
| `GET /api/v1/tickets` | List tickets with status, lane, and pagination filters | 200 | 400 | FR-08, FR-11 |
| `POST /api/v1/tickets` | Join the queue with passenger, flight, booking, and baggage information | 201 | 400, 422 | FR-01, FR-02, FR-03, FR-04 |
| `GET /api/v1/tickets/{id}` | Retrieve a ticket with its current queue position | 200 | 404 | FR-05, FR-06 |
| `PATCH /api/v1/tickets/{id}` | Change ticket status using allowed transitions | 200 | 404, 409, 422 | FR-07, FR-09, FR-10 |
| `DELETE /api/v1/tickets/{id}` | Delete an incorrectly created ticket | 204 | 404 | FR-13 |
| `POST /api/v1/services/{id}/call-next` | Safely call the next waiting passenger in a lane | 200 | 404, 409 | FR-09 |
| `PATCH /api/v1/services/{id}` | Update lane name, average service time, or active status | 200 | 404, 409, 422 | FR-12 |
