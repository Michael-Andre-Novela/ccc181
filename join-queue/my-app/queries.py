"""SQL queries for the queue, using bound parameters."""

from sqlalchemy import text

from models import db
from models import Ticket

WAITING_LIST = text("""
    SELECT t.id,
           u.name AS person,
           u.email AS email,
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
      AND (CAST(:service_id AS integer) IS NULL OR t.service_id = :service_id)
    ORDER BY t.created_at, t.id
""")


def waiting_list(service_id=None):
    return db.session.execute(
        WAITING_LIST,
        {"service_id": service_id},
    ).mappings().all()


POSITION = text("""
    WITH line AS (
        SELECT id,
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
    WHERE id = :ticket_id
""")


def queue_position(ticket_id):
    """Return (position, in_line) for a waiting ticket, or (None, None) if it is not waiting."""
    row = db.session.execute(
        POSITION,
        {"ticket_id": ticket_id}
    ).first()

    return (row.position, row.in_line) if row else (None, None)

DAILY_SUMMARY = text("""
    WITH daily AS (
        SELECT (created_at AT TIME ZONE 'Asia/Manila')::date AS day,
               COUNT(*) AS joined,
               COUNT(*) FILTER (WHERE status = 'served') AS served,
               COUNT(*) FILTER (WHERE status = 'no-show') AS no_show,
               COUNT(*) FILTER (WHERE status = 'left') AS left_queue
        FROM tickets
        GROUP BY 1
    )
    SELECT day, joined, served, no_show, left_queue,
           ROUND(100.0 * served / joined, 1) AS served_pct
    FROM daily
    ORDER BY day DESC
    LIMIT 7
""")


def daily_summary():
    return db.session.execute(DAILY_SUMMARY).mappings().all()


SERVICES_TODAY = text("""
    SELECT s.name,
           COUNT(t.id) AS tickets,
           AVG(t.called_at - t.created_at) AS avg_wait
    FROM services s
    LEFT JOIN tickets t
           ON t.service_id = s.id
          AND (t.created_at AT TIME ZONE 'Asia/Manila')::date
              = (now() AT TIME ZONE 'Asia/Manila')::date
    GROUP BY s.name
    ORDER BY tickets DESC, s.name
""")


def services_today():
    return db.session.execute(SERVICES_TODAY).mappings().all()

LANE_BACKLOG = text("""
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
    ORDER BY active_total DESC, s.name
""")


def lane_backlog():
    return db.session.execute(
        LANE_BACKLOG
    ).mappings().all()



# FR-15: daily counts of queue departures, broken down by service lane.
# Ticket records have created_at but not a dedicated left_at timestamp;
# dates therefore represent when the ticket was joined, not when it left.
DAILY_LEFT_BY_LANE = text("""
    SELECT
        (t.created_at AT TIME ZONE 'Asia/Manila')::date AS day,
        s.name AS service,
        COUNT(*) AS left_count
    FROM tickets t
    JOIN services s ON s.id = t.service_id
    WHERE t.status = 'left'
    GROUP BY 1, s.id, s.name
    ORDER BY day DESC, s.name
    LIMIT 100
""")


def daily_left_by_lane():
    return db.session.execute(DAILY_LEFT_BY_LANE).mappings().all()


def call_next(service_id):
    """Call the oldest waiting ticket without selecting a locked ticket."""

    stmt = (
        db.select(Ticket)
        .filter_by(service_id=service_id, status="waiting")
        .order_by(Ticket.created_at, Ticket.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )

    try:
        ticket = db.session.scalars(stmt).first()

        if ticket is None:
            db.session.rollback()
            return None

        ticket.status = "called"
        ticket.called_at = db.func.now()

        db.session.commit()
        return ticket

    except Exception:
        db.session.rollback()
        raise
