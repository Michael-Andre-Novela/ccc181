
# NAIA ExpressPass — REST API Documentation

## Overview

NAIA ExpressPass is a baggage drop-off queue management system
for NAIA Terminal 3.

Its REST API allows external applications, such as a Flutter
passenger app or a ground staff dashboard, to read service
information, join queues, update tickets, and manage service lanes.

Base URL (local development):

`http://127.0.0.1:5000/api/v1`

The API uses JSON and snake_case field names.

For requests containing JSON, send the header:

`Content-Type: application/json`

## Endpoint Reference

| Method | Endpoint | Description |
|---|---|---|
| GET | /api/v1/services | List active service lanes |
| GET | /api/v1/tickets | List and filter tickets |
| GET | /api/v1/tickets/{id} | Retrieve one ticket |
| POST | /api/v1/tickets | Join a queue |
| PATCH | /api/v1/tickets/{id} | Update ticket status |
| DELETE | /api/v1/tickets/{id} | Delete a ticket |
| POST | /api/v1/services/{id}/call-next | Call next waiting passenger |
| PATCH | /api/v1/services/{id} | Activate or deactivate a service |

## Service Lanes

| ID | Service |
|---|---|
| 1 | Virtual Slot Drop-off (Pre-booked) |
| 2 | Priority Lane (OFW / Senior / PWD / Infant) |
| 3 | Standby / Walk-in Bag Drop |

These are the seeded service IDs in the development database.

---

## 1. GET /api/v1/services

Returns all active baggage-drop service lanes, ordered by name.

### Parameters

No path parameters, query parameters, or request body.

### Example Request

```http
GET /api/v1/services HTTP/1.1
Host: 127.0.0.1:5000
```

### Success — 200 OK

```json
[
  {
    "avg_minutes": 10,
    "id": 2,
    "name": "Priority Lane (OFW / Senior / PWD / Infant)"
  },
  {
    "avg_minutes": 10,
    "id": 3,
    "name": "Standby / Walk-in Bag Drop"
  },
  {
    "avg_minutes": 10,
    "id": 1,
    "name": "Virtual Slot Drop-off (Pre-booked)"
  }
]
```

### Error — 405 Method Not Allowed

Example request using an unsupported method:

```http
DELETE /api/v1/services HTTP/1.1
Host: 127.0.0.1:5000
```

Response:

```json
{
  "status": 405,
  "title": "Method Not Allowed"
}
```

---

## 2. GET /api/v1/tickets

Returns a paginated list of tickets.

By default, only tickets with waiting status are returned.

### Query Parameters

| Parameter | Type | Default | Description |
|---|---|---|---|
| status | string | waiting | Filter by ticket status |
| service_id | integer | None | Filter by service lane |
| limit | integer | 20 | Page size, clamped to 1–100 |
| offset | integer | 0 | Number of records to skip, minimum 0 |

Allowed statuses:

- waiting
- called
- served
- no-show
- left

Tickets are ordered by created_at and id.

### Example Request

```http
GET /api/v1/tickets?status=waiting&limit=5 HTTP/1.1
Host: 127.0.0.1:5000
```

### Success — 200 OK

The following response was captured when no waiting tickets existed:

```json
{
  "items": [],
  "limit": 5,
  "offset": 0,
  "total": 0
}
```

When matching tickets exist, items contains ticket objects.
The total field counts all matching tickets before pagination.

### Error — 400 Bad Request

Request:

```http
GET /api/v1/tickets?status=invalid HTTP/1.1
Host: 127.0.0.1:5000
```

Response:

```json
{
  "status": 400,
  "title": "Unknown status 'invalid'."
}
```

---

## 3. GET /api/v1/tickets/{id}

Returns one ticket, including its current status and
position within its service queue.

### Path Parameters

| Parameter | Type | Description |
|---|---|---|
| id | integer | Ticket ID |

### Example Request

```http
GET /api/v1/tickets/4 HTTP/1.1
Host: 127.0.0.1:5000
```

### Success — 200 OK

```json
{
  "called_at": null,
  "created_at": "2026-12-01T19:30:21.231218+00:00",
  "id": 4,
  "in_line": 1,
  "position": 1,
  "service": "Virtual Slot Drop-off (Pre-booked)",
  "service_id": 1,
  "status": "waiting"
}
```

The position and in_line fields are calculated using
the window-function query from Week 6 Part 3.

For a ticket that is not waiting, these fields are null.

Timestamps are ISO 8601 strings with time-zone information.

### Error — 404 Not Found

Request:

```http
GET /api/v1/tickets/99999 HTTP/1.1
Host: 127.0.0.1:5000
```

Response:

```json
{
  "status": 404,
  "title": "Not Found"
}
```

---

## 4. POST /api/v1/tickets

Creates a passenger ticket and joins a baggage-drop queue.

If the passenger's email already exists, the application
reuses the corresponding user record.

### Request Body

| Field | Type | Validation |
|---|---|---|
| name | string | Required, 1–80 characters after trimming |
| email | string | Required, must contain @, maximum 120 characters |
| service_id | integer | Required, must refer to an active service |
| flight_number | string | Required, maximum 12 characters |
| pnr | string | Exactly 6 characters after trimming |
| bag_count | integer | Between 1 and 4 |

### Example Request

```http
POST /api/v1/tickets HTTP/1.1
Host: 127.0.0.1:5000
Content-Type: application/json

{
  "name": "API Documentation Test",
  "email": "api.docs.test@example.com",
  "service_id": 1,
  "flight_number": "5J-501",
  "pnr": "DOC123",
  "bag_count": 2
}
```

### Success — 201 Created

Response header:

`Location: /api/v1/tickets/4`

Response body:

```json
{
  "called_at": null,
  "created_at": "2026-12-01T19:30:21.231218+00:00",
  "id": 4,
  "in_line": 1,
  "position": 1,
  "service": "Virtual Slot Drop-off (Pre-booked)",
  "service_id": 1,
  "status": "waiting"
}
```

The returned ticket ID and Location header can be used
to retrieve the newly created ticket.

### Error — 422 Unprocessable Entity

Request with invalid fields:

```http
POST /api/v1/tickets HTTP/1.1
Host: 127.0.0.1:5000
Content-Type: application/json

{
  "name": "",
  "email": "invalid",
  "service_id": 999,
  "flight_number": "",
  "pnr": "123",
  "bag_count": 0
}
```

Response:

```json
{
  "errors": {
    "bag_count": "Must be an integer from 1 to 4.",
    "email": "Enter a valid email address.",
    "flight_number": "Required, up to 12 characters.",
    "name": "Required, up to 80 characters.",
    "pnr": "Must be exactly 6 characters.",
    "service_id": "No such service."
  },
  "status": 422,
  "title": "Invalid ticket."
}
```

A request without a JSON object returns 400:

```json
{
  "status": 400,
  "title": "Body must be a JSON object."
}
```

---

## 5. PATCH /api/v1/tickets/{id}

Changes a ticket's status according to the allowed
state transitions.

### Path Parameters

| Parameter | Type | Description |
|---|---|---|
| id | integer | Existing ticket ID |

### Request Body

```json
{
  "status": "called"
}
```

### Allowed Status Transitions

| Current Status | Allowed Next Status |
|---|---|
| waiting | called, left |
| called | served, no-show, waiting |
| served | None |
| no-show | None |
| left | None |

A transition to called records called_at.

A transition from called back to waiting clears called_at.

### Example Request

```http
PATCH /api/v1/tickets/4 HTTP/1.1
Host: 127.0.0.1:5000
Content-Type: application/json

{
  "status": "called"
}
```

### Success — 200 OK

```json
{
  "called_at": "2026-12-01T19:30:21.250952+00:00",
  "created_at": "2026-12-01T19:30:21.231218+00:00",
  "id": 4,
  "in_line": null,
  "position": null,
  "service": "Virtual Slot Drop-off (Pre-booked)",
  "service_id": 1,
  "status": "called"
}
```

### Error — 409 Conflict

A called passenger cannot move directly to left.

Request:

```http
PATCH /api/v1/tickets/4 HTTP/1.1
Host: 127.0.0.1:5000
Content-Type: application/json

{
  "status": "left"
}
```

Response:

```json
{
  "status": 409,
  "title": "Cannot go from called to left."
}
```

Missing or invalid status values return 422 with
a status field error.

A nonexistent ticket returns 404.

---

## 6. DELETE /api/v1/tickets/{id}

Permanently deletes an existing ticket.

### Path Parameters

| Parameter | Type | Description |
|---|---|---|
| id | integer | Ticket ID to delete |

### Example Request

```http
DELETE /api/v1/tickets/4 HTTP/1.1
Host: 127.0.0.1:5000
```

### Success — 204 No Content

The server returns HTTP 204 with an empty response body.

No JSON object is returned on successful deletion.

### Error — 404 Not Found

Deleting the same ticket a second time:

```http
DELETE /api/v1/tickets/4 HTTP/1.1
Host: 127.0.0.1:5000
```

Response:

```json
{
  "status": 404,
  "title": "Not Found"
}
```

---

## 7. POST /api/v1/services/{id}/call-next

Calls the oldest available waiting passenger from
a specific baggage-drop service lane.

This endpoint uses PostgreSQL row locking through
FOR UPDATE SKIP LOCKED.

The locking logic is shared with the staff dashboard.

### Path Parameters

| Parameter | Type | Description |
|---|---|---|
| id | integer | Service lane ID |

No request body is required.

### Example Request

```http
POST /api/v1/services/1/call-next HTTP/1.1
Host: 127.0.0.1:5000
```

### Success — 200 OK

```json
{
  "called_at": "2026-12-01T19:30:21.268151+00:00",
  "created_at": "2026-12-01T19:30:21.231218+00:00",
  "id": 4,
  "in_line": null,
  "position": null,
  "service": "Virtual Slot Drop-off (Pre-booked)",
  "service_id": 1,
  "status": "called"
}
```

The selected ticket changes from waiting to called.

### Error — 404 Not Found

Request:

```http
POST /api/v1/services/99999/call-next HTTP/1.1
Host: 127.0.0.1:5000
```

Response:

```json
{
  "status": 404,
  "title": "Not Found"
}
```

### Additional Error — 409 Conflict

If the service exists but has no waiting passengers:

```json
{
  "status": 409,
  "title": "No one is waiting for this service."
}
```

---

## 8. PATCH /api/v1/services/{id}

Updates the active status of a baggage-drop lane.

This is NAIA ExpressPass's custom resource-management
endpoint for ground staff.

Inactive services are excluded from GET /services
and rejected during new-ticket validation.

### Path Parameters

| Parameter | Type | Description |
|---|---|---|
| id | integer | Existing service lane ID |

### Request Body

| Field | Type | Description |
|---|---|---|
| active | boolean | Required; true or false |

### Example Request

```http
PATCH /api/v1/services/3 HTTP/1.1
Host: 127.0.0.1:5000
Content-Type: application/json

{
  "active": true
}
```

### Success — 200 OK

```json
{
  "active": true,
  "avg_minutes": 10,
  "id": 3,
  "name": "Standby / Walk-in Bag Drop"
}
```

### Error — 422 Unprocessable Entity

Request:

```http
PATCH /api/v1/services/3 HTTP/1.1
Host: 127.0.0.1:5000
Content-Type: application/json

{
  "active": "yes"
}
```

Response:

```json
{
  "errors": {
    "active": "Must be true or false."
  },
  "status": 422,
  "title": "Invalid service."
}
```

A nonexistent service returns 404.

---

## Standard Error Format

All handled API errors use this structure:

```json
{
  "title": "Invalid ticket.",
  "status": 422,
  "errors": {
    "email": "Enter a valid email address."
  }
}
```

The errors field appears when field-specific validation
information is available.

Common HTTP status codes:

| Code | Meaning |
|---|---|
| 200 | Request succeeded |
| 201 | Resource created |
| 204 | Resource deleted successfully |
| 400 | Invalid request or query parameter |
| 404 | Resource or API path not found |
| 405 | HTTP method not allowed |
| 409 | Requested operation conflicts with current state |
| 422 | JSON values failed validation |
| 500 | Unexpected server error |

Unexpected server errors return a short JSON message
without exposing internal exception details.

## Notes for Client Applications

- Store the ID returned after creating a ticket.
- Use GET /tickets/{id} to retrieve the latest status.
- Use position and in_line for the passenger queue display.
- Treat null position values as a ticket not currently waiting.
- Use ISO 8601 timestamps when displaying ticket times.
- Handle HTTP errors by reading title, status, and errors.
- Do not assume ticket IDs or queue positions are permanent.
- The server controls allowed status transitions.
- Call Next is service-specific and uses transaction locking.

## Development and Testing

Start the Flask development server:

```powershell
.\.venv\Scripts\python.exe -m flask --app app run --debug
```

Local API base URL:

`http://127.0.0.1:5000/api/v1`

API responses documented above were captured from
the NAIA ExpressPass Flask application during Week 6 testing.

The example ticket was created and later deleted during
the API documentation test. Actual IDs, timestamps, and
queue positions depend on the current database state.

The development API does not currently implement
authentication or authorization. Staff-changing endpoints
should be protected before any public deployment.
