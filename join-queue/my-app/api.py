from flask import Blueprint, current_app, request, url_for
from sqlalchemy import func
from werkzeug.exceptions import HTTPException

from models import Service, Ticket, User, db
from queries import call_next, queue_position


api = Blueprint("api", __name__, url_prefix="/api/v1")


def problem(status, title, errors=None):
    """Return a consistent JSON error response."""
    body = {
        "title": title,
        "status": status,
    }

    if errors:
        body["errors"] = errors

    return body, status


@api.errorhandler(HTTPException)
def http_error(e):
    return problem(e.code, e.name)


@api.app_errorhandler(404)
@api.app_errorhandler(405)
def routing_error(e):
    # Routing errors occur before Flask selects a blueprint.
    # Only API routes should receive JSON errors.
    if request.path.startswith("/api/v1"):
        return problem(e.code, e.name)

    return e


@api.errorhandler(Exception)
def server_error(e):
    db.session.rollback()
    current_app.logger.exception(e)
    return problem(500, "Something went wrong.")



def service_json(s):
    return {
        "id": s.id,
        "name": s.name,
        "avg_minutes": s.avg_minutes,
    }


def ticket_json(t):
    position, in_line = queue_position(t.id)

    return {
        "id": t.id,
        "status": t.status,
        "service_id": t.service_id,
        "service": t.service.name,
        "position": position,
        "in_line": in_line,
        "created_at": t.created_at.isoformat(),
        "called_at": (
            t.called_at.isoformat()
            if t.called_at else None
        ),
    }



@api.get("/services")
def list_services():
    stmt = (
        db.select(Service)
        .filter_by(active=True)
        .order_by(Service.name)
    )

    return [
        service_json(s)
        for s in db.session.scalars(stmt)
    ]



STATUSES = {
    "waiting",
    "called",
    "served",
    "no-show",
    "left",
}

NEXT = {
    "waiting": {"called", "left"},
    "called": {"served", "no-show", "waiting"},
}

@api.get("/tickets")
def list_tickets():
    status = request.args.get("status", "waiting")

    if status not in STATUSES:
        return problem(
            400,
            f"Unknown status '{status}'."
        )

    limit = min(
        max(request.args.get("limit", 20, type=int), 1),
        100,
    )

    offset = max(
        request.args.get("offset", 0, type=int),
        0,
    )

    base = db.select(Ticket).filter_by(status=status)

    service_id = request.args.get("service_id", type=int)

    if service_id:
        base = base.filter_by(service_id=service_id)

    total = db.session.scalar(
        db.select(func.count()).select_from(base.subquery())
    )

    items = db.session.scalars(
        base.order_by(Ticket.created_at, Ticket.id)
        .limit(limit)
        .offset(offset)
    ).all()

    return {
        "items": [
            ticket_json(t)
            for t in items
        ],
        "total": total,
        "limit": limit,
        "offset": offset,
    }



@api.get("/tickets/<int:ticket_id>")
def get_ticket(ticket_id):
    ticket = db.get_or_404(Ticket, ticket_id)

    return ticket_json(ticket)


def validate_ticket(data):
    errors = {}

    name = data.get("name")
    if (
        not isinstance(name, str)
        or not name.strip()
        or len(name.strip()) > 80
    ):
        errors["name"] = "Required, up to 80 characters."

    email = data.get("email")
    if (
        not isinstance(email, str)
        or "@" not in email
        or len(email.strip()) > 120
        or not email.strip()
    ):
        errors["email"] = "Enter a valid email address."

    sid = data.get("service_id")
    if not isinstance(sid, int) or isinstance(sid, bool):
        errors["service_id"] = "Required integer."
    else:
        service = db.session.get(Service, sid)

        if service is None or not service.active:
            errors["service_id"] = "No such service."

    # NAIA ExpressPass-specific fields
    flight_number = data.get("flight_number")
    if (
        not isinstance(flight_number, str)
        or not flight_number.strip()
        or len(flight_number.strip()) > 12
    ):
        errors["flight_number"] = "Required, up to 12 characters."

    pnr = data.get("pnr")
    if (
        not isinstance(pnr, str)
        or len(pnr.strip()) != 6
    ):
        errors["pnr"] = "Must be exactly 6 characters."

    bag_count = data.get("bag_count")
    if (
        not isinstance(bag_count, int)
        or isinstance(bag_count, bool)
        or not 1 <= bag_count <= 4
    ):
        errors["bag_count"] = "Must be an integer from 1 to 4."

    return errors

@api.post("/tickets")
def create_ticket():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return problem(400, "Body must be a JSON object.")

    errors = validate_ticket(data)

    if errors:
        return problem(422, "Invalid ticket.", errors)

    email = data["email"].strip().lower()

    user = db.session.scalar(
        db.select(User).filter_by(email=email)
    )

    if user is None:
        user = User(
            name=data["name"].strip(),
            email=email,
        )

    ticket = Ticket(
        user=user,
        service_id=data["service_id"],
        flight_number=data["flight_number"].strip(),
        pnr=data["pnr"].strip(),
        bag_count=data["bag_count"],
    )

    db.session.add(ticket)
    db.session.commit()

    return (
        ticket_json(ticket),
        201,
        {
            "Location": url_for(
                "api.get_ticket",
                ticket_id=ticket.id,
            )
        },
    )



@api.patch("/tickets/<int:ticket_id>")
def update_ticket(ticket_id):
    ticket = db.get_or_404(Ticket, ticket_id)

    data = request.get_json(silent=True)

    if not isinstance(data, dict) or "status" not in data:
        return problem(
            422,
            "Invalid change.",
            {"status": "Required."},
        )

    new_status = data["status"]

    if not isinstance(new_status, str) or new_status not in STATUSES:
        return problem(
            422,
            "Invalid change.",
            {
                "status": (
                    f"Must be one of {sorted(STATUSES)}."
                )
            },
        )

    if new_status not in NEXT.get(ticket.status, set()):
        return problem(
            409,
            f"Cannot go from {ticket.status} to {new_status}.",
        )

    ticket.status = new_status

    if new_status == "called":
        ticket.called_at = func.now()
    elif new_status == "waiting":
        ticket.called_at = None

    db.session.commit()

    return ticket_json(ticket)



@api.delete("/tickets/<int:ticket_id>")
def delete_ticket(ticket_id):
    ticket = db.get_or_404(Ticket, ticket_id)

    db.session.delete(ticket)
    db.session.commit()

    return "", 204


@api.post("/services/<int:service_id>/call-next")
def api_call_next(service_id):
    db.get_or_404(Service, service_id)

    ticket = call_next(service_id)

    if ticket is None:
        return problem(
            409,
            "No one is waiting for this service.",
        )

    return ticket_json(ticket)


@api.patch("/services/<int:service_id>")
def update_service(service_id):
    service = db.get_or_404(Service, service_id)

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return problem(
            400,
            "Body must be a JSON object.",
        )

    errors = {}

    if "active" not in data:
        errors["active"] = "Required."
    elif not isinstance(data["active"], bool):
        errors["active"] = "Must be true or false."

    if errors:
        return problem(
            422,
            "Invalid service.",
            errors,
        )

    service.active = data["active"]
    db.session.commit()

    return {
        "id": service.id,
        "name": service.name,
        "avg_minutes": service.avg_minutes,
        "active": service.active,
    }

