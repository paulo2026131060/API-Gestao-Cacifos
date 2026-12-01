# Locker Management API (FastAPI + Neon/PostgreSQL + TTN over MQTT)
#
# Start:
#   python -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
#
#   .\.venv\Scripts\python.exe -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
# Simulate a TTN uplink to test the API without the XIAO (needs UPLINK_API_KEY from .env):
#   Invoke-RestMethod -Uri http://localhost:8000/uplink -Method Post -ContentType "application/json" -Headers @{ "X-Uplink-Key" = "<UPLINK_API_KEY>" } -Body '{"end_device_ids":{"device_id":"cacifo-01-abp","dev_eui":"70B3D57ED0079EC6"},"uplink_message":{"decoded_payload":{"porta":"ABERTA","trinco":"DESTRANCADO","alerta":false,"ocupado":false}}}'
#
# Request lifecycle:
#   Pending -> Approved -> Deposited -> Collected
#   Pending -> Rejected
#   (only Approved requests get a locker; Collected frees the locker)

import hashlib
import html
import os
import secrets
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Security
from fastapi.responses import FileResponse
from fastapi.security import APIKeyHeader
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from database import engine
from email_brevo import EmailError, email_do_aluno, enviar_email
from mqtt_chirpstack import (DownlinkError, enviar_downlink, iniciar_mqtt_chirpstack,
                             parar_mqtt_chirpstack)
from mqtt_ttn import iniciar_mqtt, parar_mqtt


RequestStatus = Literal["Pending", "Approved", "Rejected", "Deposited", "Collected"]
LockerFilter = Literal["free", "occupied", "alert"]
EventType = Literal[
    "request_created", "status_changed", "request_deleted",
    "locker_assigned", "locker_unassigned", "locker_activated", "locker_deactivated",
    "door_opened", "door_closed", "alert",
    "unlock_requested", "lock_requested",
    "pin_sent", "pin_email_failed", "rejection_sent", "rejection_email_failed",
]
EventSource = Literal["student_form", "manager", "sensor"]


@asynccontextmanager
async def lifespan(app):
    iniciar_mqtt(process_uplink)              # connects to TTN when the API starts
    iniciar_mqtt_chirpstack(process_uplink)   # and to the IPS ChirpStack (if configured in .env)
    yield
    parar_mqtt()                              # disconnects when the API stops
    parar_mqtt_chirpstack()


app = FastAPI(title="Locker Management API", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")


@app.get("/", include_in_schema=False)
def form_page():
    """Single page with the student form."""
    return FileResponse(Path(__file__).parent / "static" / "index.html")


# ---------------------------------------------------------------------------
# Manager authentication (API key)
# The Android app sends the header "X-API-Key: <MANAGER_API_KEY from .env>".
# Open routes (no key): the form page, POST /api/requests and /uplink.
# ---------------------------------------------------------------------------

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def require_api_key(key: str | None = Security(api_key_header)):
    expected = os.environ.get("MANAGER_API_KEY")
    if not expected:
        raise HTTPException(status_code=503, detail="MANAGER_API_KEY is not configured on the server")
    if key is None or not secrets.compare_digest(key, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


manager_only = [Depends(require_api_key)]


class NewRequest(BaseModel):
    student: str = Field(min_length=1, max_length=100, pattern=r"^\D+$")   # no digits
    student_number: str = Field(pattern=r"^[0-9]{10}$")   # YYYYXXXXXX, e.g. 2026100001
    material: str = Field(min_length=1, max_length=500)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def get_request(conn, request_id: int):
    """Returns the request or answers 404 if it does not exist."""
    row = conn.execute(
        text("""
            SELECT id, student, student_number, material, status, locker_id, created_at
            FROM requests
            WHERE id = :id
        """),
        {"id": request_id},
    ).mappings().first()

    if row is None:
        raise HTTPException(status_code=404, detail="Request not found")
    return row


def require_status(request, *allowed: str):
    """Answers 409 if the request is not in one of the allowed statuses."""
    if request["status"] not in allowed:
        raise HTTPException(
            status_code=409,
            detail=(f"Action not possible: the request is '{request['status']}' "
                    f"(expected: {' or '.join(allowed)})"),
        )


def log_event(conn, event_type: str, source: str, request_id: int | None = None,
              locker_id: int | None = None, old_status: str | None = None,
              new_status: str | None = None, description: str | None = None):
    """Writes a row in the history (events). Uses the caller's transaction,
    so the action and its event are saved together (or neither is)."""
    conn.execute(
        text("""
            INSERT INTO events (event_type, source, request_id, locker_id,
                                old_status, new_status, description)
            VALUES (:event_type, :source, :request_id, :locker_id,
                    :old_status, :new_status, :description)
        """),
        {
            "event_type": event_type, "source": source,
            "request_id": request_id, "locker_id": locker_id,
            "old_status": old_status, "new_status": new_status,
            "description": description,
        },
    )


def set_status(conn, request, new_status: str):
    """Changes the request status (manager action) and records it in the history."""
    conn.execute(
        text("UPDATE requests SET status = :status WHERE id = :id"),
        {"status": new_status, "id": request["id"]},
    )
    log_event(conn, "status_changed", "manager",
              request_id=request["id"], locker_id=request["locker_id"],
              old_status=request["status"], new_status=new_status)


def free_locker(conn, locker_id: int | None):
    if locker_id is not None:
        conn.execute(
            text("UPDATE lockers SET occupied = false WHERE id = :id"),
            {"id": locker_id},
        )


# ---------------------------------------------------------------------------
# DASHBOARD
# ---------------------------------------------------------------------------

@app.get("/api/dashboard", dependencies=manager_only)
def dashboard():
    with engine.connect() as conn:
        requests = conn.execute(text("""
            SELECT
                COUNT(*) FILTER (WHERE status = 'Pending')   AS pending,
                COUNT(*) FILTER (WHERE status = 'Approved')  AS approved,
                COUNT(*) FILTER (WHERE status = 'Approved'
                                   AND locker_id IS NULL)    AS approved_without_locker,
                COUNT(*) FILTER (WHERE status = 'Deposited') AS deposited
            FROM requests
        """)).mappings().one()

        lockers = conn.execute(text("""
            SELECT
                COUNT(*) FILTER (WHERE NOT occupied) AS free,
                COUNT(*) FILTER (WHERE occupied)     AS occupied,
                COUNT(*) FILTER (WHERE alert)        AS alerts
            FROM lockers
            WHERE active                                  -- deactivated lockers do not count
        """)).mappings().one()

    return {
        "pending_requests": requests["pending"],
        "approved_requests": requests["approved"],
        "approved_requests_without_locker": requests["approved_without_locker"],
        "deposited_requests": requests["deposited"],
        "free_lockers": lockers["free"],
        "occupied_lockers": lockers["occupied"],
        "lockers_with_alert": lockers["alerts"],
    }


# ---------------------------------------------------------------------------
# REQUESTS
# ---------------------------------------------------------------------------

@app.get("/api/requests", dependencies=manager_only)
def list_requests(status: RequestStatus | None = None, search: str | None = None):
    """Lists the requests (oldest first), filtered by status and searchable
    by student name, student number or request number."""
    sql = """
        SELECT id, student, student_number, material, status, locker_id, created_at
        FROM requests
        WHERE 1 = 1
    """
    params = {}

    if status:
        sql += " AND status = :status"
        params["status"] = status

    if search:
        sql += (" AND (student ILIKE :search OR student_number = :search_text"
                " OR CAST(id AS TEXT) = :search_text)")
        params["search"] = f"%{search.strip()}%"
        params["search_text"] = search.strip()

    sql += " ORDER BY created_at ASC, id ASC"

    with engine.connect() as conn:
        rows = conn.execute(text(sql), params).mappings().all()

    return [dict(row) for row in rows]


@app.post("/api/requests", status_code=201)
def create_request(new: NewRequest):
    """Used by the website (student form). A request always starts as Pending.
    The student is registered in `students` (by student number) or, if they
    already exist, their name is updated. requests.student_number references
    students.student_number, so the student must exist before the request."""
    name = new.student.strip()
    number = new.student_number.strip()

    with engine.begin() as conn:
        conn.execute(
            text("""
                INSERT INTO students (student_number, name)
                VALUES (:number, :name)
                ON CONFLICT (student_number) DO UPDATE SET name = EXCLUDED.name
            """),
            {"number": number, "name": name},
        )

        row = conn.execute(
            text("""
                INSERT INTO requests (student, student_number, material, status)
                VALUES (:student, :student_number, :material, 'Pending')
                RETURNING id, student, student_number, material, status, locker_id, created_at
            """),
            {
                "student": name,
                "student_number": number,
                "material": new.material.strip(),
            },
        ).mappings().one()

        log_event(conn, "request_created", "student_form",
                  request_id=row["id"], new_status="Pending")

    return dict(row)


@app.get("/api/requests/{request_id}", dependencies=manager_only)
def request_detail(request_id: int):
    """Request detail, including the state of the assigned locker (if any)."""
    with engine.connect() as conn:
        request = dict(get_request(conn, request_id))

        locker = None
        if request["locker_id"] is not None:
            locker = conn.execute(
                text("""
                    SELECT id, door_open, locked, has_item, alert,
                           last_communication
                    FROM lockers
                    WHERE id = :id
                """),
                {"id": request["locker_id"]},
            ).mappings().first()

    request["locker"] = dict(locker) if locker else None
    return request


@app.put("/api/requests/{request_id}/approve", dependencies=manager_only)
def approve(request_id: int):
    with engine.begin() as conn:
        request = get_request(conn, request_id)
        require_status(request, "Pending")
        set_status(conn, request, "Approved")
    return {"success": True}


@app.put("/api/requests/{request_id}/reject", dependencies=manager_only)
def reject(request_id: int):
    """Rejects a Pending request and emails the student asking them to submit
    a new request. If the email fails, the request is still Rejected."""
    with engine.begin() as conn:
        request = get_request(conn, request_id)
        require_status(request, "Pending")
        set_status(conn, request, "Rejected")
    return {"success": True, "email": email_rejection(request_id)}


# ---------------------------------------------------------------------------
# EMAILS TO THE STUDENT (<number>@estudantes.ips.pt, through Brevo)
# Sent after the database transaction, so a failing email never undoes the
# status change; the outcome is recorded in the history.
# ---------------------------------------------------------------------------

def email_student(request_id: int, kind: str, build) -> str:
    """kind: "pin" or "rejection" (events <kind>_sent / <kind>_email_failed).
    build(request) returns (subject, text, html). Returns "sent", "failed"
    or "no_email"."""
    with engine.connect() as conn:
        request = conn.execute(
            text("SELECT id, student, student_number, material, locker_id FROM requests WHERE id = :id"),
            {"id": request_id},
        ).mappings().one()

    if not request["student_number"]:
        outcome, description = "no_email", "The request has no student number: no email sent"
    else:
        subject, body, page = build(request)
        try:
            enviar_email(email_do_aluno(request["student_number"]), subject, body, page)
            outcome, description = "sent", f"Email sent to the student ({kind})"
        except EmailError as error:
            outcome, description = "failed", f"Could not email the student ({kind}): {error}"
            print(f"[EMAIL] {description}", flush=True)

    with engine.begin() as conn:
        log_event(conn, f"{kind}_sent" if outcome == "sent" else f"{kind}_email_failed", "manager",
                  request_id=request_id, locker_id=request["locker_id"], description=description)
    return outcome


def first_name(request) -> str:
    return request["student"].split()[0]


def email_rejection(request_id: int) -> str:
    def build(request):
        name, material = first_name(request), request["material"]
        form = os.getenv("FORM_URL", "").strip()
        how = f"através do formulário: {form}" if form else "através do formulário de pedidos"
        body = (
            f"Olá {name},\n\n"
            f"O seu pedido #{request['id']} não pôde ser aceite:\n  {material}\n\n"
            f"Por favor, submeta um novo pedido {how}.\n\n"
            "Cacifos UNIPS"
        )
        link = (f'<a href="{html.escape(form)}">formulário de pedidos</a>' if form
                else "formulário de pedidos")
        page = (
            f"<p>Olá {html.escape(name)},</p>"
            f"<p>O seu pedido <b>#{request['id']}</b> não pôde ser aceite:<br>{html.escape(material)}</p>"
            f"<p>Por favor, submeta um novo pedido através do {link}.</p><p>Cacifos UNIPS</p>"
        )
        return f"Pedido #{request['id']} não aceite", body, page
    return email_student(request_id, "rejection", build)


# ---------------------------------------------------------------------------
# PIN to collect the item (emailed to the student when the request is Deposited)
# Only a salted, slow hash is stored (pbkdf2): a 6-digit PIN has only 10^6
# values, so a plain hash could be brute-forced if the database leaked.
# ---------------------------------------------------------------------------

PIN_ITERATIONS = 200_000


def hash_pin(pin: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, PIN_ITERATIONS)
    return f"pbkdf2_sha256${PIN_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_pin(pin: str, stored: str | None) -> bool:
    """For the PIN validation (keypad or web page), still to be decided."""
    if not stored:
        return False
    _, iterations, salt, digest = stored.split("$")
    candidate = hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt), int(iterations))
    return secrets.compare_digest(candidate.hex(), digest)


def new_pin(conn, request_id: int) -> str:
    """Generates a new PIN, stores only its hash and returns the PIN (in clear,
    only to put it in the email). A new PIN replaces the previous one."""
    pin = f"{secrets.randbelow(10**6):06d}"
    conn.execute(
        text("UPDATE requests SET pin_hash = :h, pin_created_at = CURRENT_TIMESTAMP WHERE id = :id"),
        {"h": hash_pin(pin), "id": request_id},
    )
    return pin


def email_pin(request_id: int, pin: str) -> str:
    """Emails the PIN to the student (events pin_sent / pin_email_failed)."""
    def build(request):
        name, locker, material = first_name(request), request["locker_id"], request["material"]
        body = (
            f"Olá {name},\n\n"
            f"O material que pediu já está no cacifo {locker}:\n  {material}\n\n"
            f"PIN para abrir o cacifo: {pin}\n\n"
            "Não partilhe este PIN. Só é válido para este pedido.\n\n"
            "Cacifos UNIPS"
        )
        page = (
            f"<p>Olá {html.escape(name)},</p>"
            f"<p>O material que pediu já está no <b>cacifo {locker}</b>:<br>{html.escape(material)}</p>"
            f"<p>PIN para abrir o cacifo:</p>"
            f"<p style=\"font-size:28px;font-weight:bold;letter-spacing:6px;color:#009697\">{pin}</p>"
            "<p>Não partilhe este PIN. Só é válido para este pedido.</p><p>Cacifos UNIPS</p>"
        )
        return f"Material pronto a ser levantado no cacifo {locker}", body, page
    return email_student(request_id, "pin", build)


@app.put("/api/requests/{request_id}/deposited", dependencies=manager_only)
def deposited(request_id: int):
    """The item was placed in the assigned locker. A PIN is generated and
    emailed to the student (<number>@estudantes.ips.pt). If the email fails,
    the request is still Deposited: use POST .../resend-pin."""
    with engine.begin() as conn:
        request = get_request(conn, request_id)
        require_status(request, "Approved")
        if request["locker_id"] is None:
            raise HTTPException(
                status_code=409,
                detail="Assign a locker to the request before marking it as deposited",
            )
        set_status(conn, request, "Deposited")
        pin = new_pin(conn, request_id)
    return {"success": True, "pin_email": email_pin(request_id, pin)}


@app.post("/api/requests/{request_id}/resend-pin", dependencies=manager_only)
def resend_pin(request_id: int):
    """Generates a NEW PIN for a Deposited request and emails it (the old one
    stops working: only hashes are stored, so it cannot be sent again)."""
    with engine.begin() as conn:
        request = get_request(conn, request_id)
        require_status(request, "Deposited")
        pin = new_pin(conn, request_id)
    outcome = email_pin(request_id, pin)
    if outcome != "sent":
        raise HTTPException(status_code=502, detail=f"The PIN could not be emailed ({outcome})")
    return {"success": True, "pin_email": outcome}


@app.put("/api/requests/{request_id}/collected", dependencies=manager_only)
def collected(request_id: int):
    """The student collected the item: the locker becomes free.
    The locker_id stays on the request as history."""
    with engine.begin() as conn:
        request = get_request(conn, request_id)
        require_status(request, "Deposited")
        set_status(conn, request, "Collected")
        free_locker(conn, request["locker_id"])
        conn.execute(text("UPDATE requests SET pin_hash = NULL WHERE id = :id"),   # PIN stops working
                     {"id": request_id})
    return {"success": True}


@app.put("/api/requests/{request_id}/locker/{locker_id}", dependencies=manager_only)
def assign_locker(request_id: int, locker_id: int):
    """Assigns (or swaps) the locker of an Approved request."""
    with engine.begin() as conn:
        request = get_request(conn, request_id)
        require_status(request, "Approved")

        if request["locker_id"] == locker_id:
            return {"success": True}

        target = conn.execute(
            text("SELECT active FROM lockers WHERE id = :id"), {"id": locker_id}
        ).first()
        if target is None:
            raise HTTPException(status_code=404, detail="Locker not found")
        if not target.active:
            raise HTTPException(status_code=409, detail="The locker is deactivated")

        # Occupy the locker only if it is still free, in a single operation.
        # This way two managers at the same time never get the same locker.
        occupied_now = conn.execute(
            text("""
                UPDATE lockers
                SET occupied = true
                WHERE id = :id AND occupied = false
                RETURNING id
            """),
            {"id": locker_id},
        ).first()
        if occupied_now is None:
            raise HTTPException(status_code=409, detail="The locker is already occupied")

        free_locker(conn, request["locker_id"])   # locker swap

        try:
            conn.execute(
                text("UPDATE requests SET locker_id = :locker WHERE id = :id"),
                {"locker": locker_id, "id": request_id},
            )
        except IntegrityError:
            # requests_active_locker_idx: the locker already has another active
            # request (the "occupied" flag was out of sync, e.g. a manual edit)
            raise HTTPException(status_code=409,
                                detail="The locker already has another active request")

        previous = request["locker_id"]
        log_event(conn, "locker_assigned", "manager",
                  request_id=request_id, locker_id=locker_id,
                  description=(f"Locker {previous} swapped for locker {locker_id}"
                               if previous is not None else None))

    return {"success": True}


@app.put("/api/requests/{request_id}/unassign", dependencies=manager_only)
def unassign_locker(request_id: int):
    """Removes the locker from an Approved request (before the deposit)."""
    with engine.begin() as conn:
        request = get_request(conn, request_id)
        require_status(request, "Approved")

        free_locker(conn, request["locker_id"])
        conn.execute(
            text("UPDATE requests SET locker_id = NULL WHERE id = :id"),
            {"id": request_id},
        )

        if request["locker_id"] is not None:
            log_event(conn, "locker_unassigned", "manager",
                      request_id=request_id, locker_id=request["locker_id"])

    return {"success": True}


def log_request_deleted(conn, request, reason: str):
    """The events of a deleted request are kept (events.request_id has no
    foreign key, so it still holds the old id); this event records the delete.
    The description has no personal data (GDPR)."""
    log_event(conn, "request_deleted", "manager",
              request_id=request["id"], locker_id=request["locker_id"],
              old_status=request["status"],
              description=f"Request #{request['id']} deleted ({reason})")


@app.delete("/api/requests/{request_id}", dependencies=manager_only)
def delete_request(request_id: int):
    """Deletes a request that is not active (Pending, Rejected or Collected).
    Its history (events) is kept. Approved/Deposited requests hold a locker
    (and maybe an item), so they cannot be deleted."""
    with engine.begin() as conn:
        request = get_request(conn, request_id)
        require_status(request, "Pending", "Rejected", "Collected")
        log_request_deleted(conn, request, "by the manager")
        conn.execute(text("DELETE FROM requests WHERE id = :id"), {"id": request_id})
    return {"success": True}


# ---------------------------------------------------------------------------
# STUDENTS
# ---------------------------------------------------------------------------

@app.delete("/api/students/{student_number}", dependencies=manager_only)
def delete_student(student_number: str):
    """Deletes a student and all their requests, e.g. at the student's request
    (GDPR). The history (events) of those requests is kept: events hold no
    names or student numbers. Not allowed while the student has an active
    request (Approved or Deposited)."""
    with engine.begin() as conn:
        student = conn.execute(
            text("SELECT id FROM students WHERE student_number = :n FOR UPDATE"),
            {"n": student_number},
        ).first()
        if student is None:
            raise HTTPException(status_code=404, detail="Student not found")

        active = conn.execute(
            text("""
                SELECT COUNT(*) FROM requests
                WHERE student_number = :n AND status IN ('Approved', 'Deposited')
            """),
            {"n": student_number},
        ).scalar()
        if active:
            raise HTTPException(
                status_code=409,
                detail="The student has an active request (Approved or Deposited): finish it first",
            )

        requests = conn.execute(
            text("SELECT id, status, locker_id FROM requests WHERE student_number = :n"),
            {"n": student_number},
        ).mappings().all()
        for request in requests:
            log_request_deleted(conn, request, "together with its student")

        conn.execute(text("DELETE FROM requests WHERE student_number = :n"), {"n": student_number})
        conn.execute(text("DELETE FROM students WHERE student_number = :n"), {"n": student_number})

    return {"success": True, "deleted_requests": len(requests)}


# ---------------------------------------------------------------------------
# LOCKERS
# ---------------------------------------------------------------------------

# Locker + active request (Approved or Deposited) and respective student
SQL_LOCKERS = """
    SELECT
        l.id,
        l.active,
        l.occupied,
        l.door_open,
        l.locked,
        l.has_item,
        l.alert,
        l.dev_eui,
        l.last_communication,
        r.id      AS request_id,
        r.student AS student,
        r.status  AS request_status
    FROM lockers l
    LEFT JOIN requests r
           ON r.locker_id = l.id
          AND r.status IN ('Approved', 'Deposited')
"""


@app.get("/api/lockers", dependencies=manager_only)
def list_lockers(status: LockerFilter | None = None, include_inactive: bool = False):
    """Active lockers, with an optional filter: free, occupied or alert.
    include_inactive=true also returns the deactivated ones."""
    conditions = []
    if not include_inactive:
        conditions.append("l.active")
    if status == "free":
        conditions.append("NOT l.occupied")
    elif status == "occupied":
        conditions.append("l.occupied")
    elif status == "alert":
        conditions.append("l.alert")

    sql = SQL_LOCKERS
    if conditions:
        sql += " WHERE " + " AND ".join(conditions)
    sql += " ORDER BY l.id"

    with engine.connect() as conn:
        rows = conn.execute(text(sql)).mappings().all()

    return [dict(row) for row in rows]


@app.get("/api/lockers/free", dependencies=manager_only)
def free_lockers():
    """For the app's "Assign locker" dialog (only active lockers)."""
    return list_lockers("free", include_inactive=False)


@app.get("/api/lockers/{locker_id}", dependencies=manager_only)
def locker_detail(locker_id: int):
    with engine.connect() as conn:
        locker = conn.execute(
            text(SQL_LOCKERS + " WHERE l.id = :id"), {"id": locker_id}
        ).mappings().first()

        if locker is None:
            raise HTTPException(status_code=404, detail="Locker not found")

        history = conn.execute(
            text("""
                SELECT id, student, student_number, material, status, created_at
                FROM requests
                WHERE locker_id = :id
                ORDER BY created_at DESC
                LIMIT 10
            """),
            {"id": locker_id},
        ).mappings().all()

    result = dict(locker)
    result["history"] = [dict(h) for h in history]
    return result


def set_locker_active(locker_id: int, active: bool):
    """Deactivating instead of deleting keeps the history of the requests that
    used the locker (requests.locker_id still points to it)."""
    with engine.begin() as conn:
        locker = conn.execute(
            text("SELECT id, active, occupied FROM lockers WHERE id = :id FOR UPDATE"),
            {"id": locker_id},
        ).mappings().first()
        if locker is None:
            raise HTTPException(status_code=404, detail="Locker not found")
        if locker["active"] == active:
            return {"success": True}   # already in that state

        # Check the requests too, not only the "occupied" flag (it can be out of
        # sync after manual edits in Neon)
        has_active_request = conn.execute(
            text("""
                SELECT 1 FROM requests
                WHERE locker_id = :id AND status IN ('Approved', 'Deposited')
                LIMIT 1
            """),
            {"id": locker_id},
        ).first() is not None
        if not active and (locker["occupied"] or has_active_request):
            raise HTTPException(
                status_code=409,
                detail="The locker has an active request: finish or unassign it before deactivating",
            )

        conn.execute(
            text("UPDATE lockers SET active = :active WHERE id = :id"),
            {"active": active, "id": locker_id},
        )
        log_event(conn, "locker_activated" if active else "locker_deactivated", "manager",
                  locker_id=locker_id)

    return {"success": True}


@app.put("/api/lockers/{locker_id}/deactivate", dependencies=manager_only)
def deactivate_locker(locker_id: int):
    """Hides the locker from the lists and from assignment (history is kept)."""
    return set_locker_active(locker_id, False)


@app.put("/api/lockers/{locker_id}/activate", dependencies=manager_only)
def activate_locker(locker_id: int):
    return set_locker_active(locker_id, True)


SQL_EVENTS = """
    SELECT id, event_date, event_type, source, request_id, locker_id,
           old_status, new_status, description
    FROM events
"""


@app.get("/api/events", dependencies=manager_only)
def events_feed(
    after_id: int | None = Query(None, ge=0, description="Only events with id > after_id"),
    event_types: list[EventType] | None = Query(
        None, alias="type", description="Repeat for several: ?type=alert&type=door_opened"),
    source: EventSource | None = None,
    locker_id: int | None = None,
    request_id: int | None = None,
    limit: int = Query(100, ge=1, le=500),
):
    """Global feed of events (all requests and lockers), oldest first.

    Polling: the app keeps the highest id it received and asks
    GET /api/events?after_id=<that id>; an empty list means nothing new.
    Ids never repeat or go back, so no event is lost or shown twice.
    Without after_id: the latest `limit` events (e.g. "Recent activity").
    If more than `limit` new events exist, ask again with the last id.

    `student` is the name on the request (null if the request was deleted).
    """
    conditions = []
    params: dict = {"limit": limit}
    if after_id is not None:
        conditions.append("e.id > :after_id")
        params["after_id"] = after_id
    if event_types:
        conditions.append("e.event_type = ANY(:types)")
        params["types"] = list(event_types)
    if source:
        conditions.append("e.source = :source")
        params["source"] = source
    if locker_id is not None:
        conditions.append("e.locker_id = :locker_id")
        params["locker_id"] = locker_id
    if request_id is not None:
        conditions.append("e.request_id = :request_id")
        params["request_id"] = request_id
    where = (" WHERE " + " AND ".join(conditions)) if conditions else ""

    # With after_id: the next events in order. Without it: the latest ones
    # (picked newest-first, then returned oldest-first like the other case).
    inner_order = "ASC" if after_id is not None else "DESC"
    sql = f"""
        SELECT * FROM (
            SELECT e.id, e.event_date, e.event_type, e.source, e.request_id, e.locker_id,
                   e.old_status, e.new_status, e.description,
                   r.student
            FROM events e
            LEFT JOIN requests r ON r.id = e.request_id
            {where}
            ORDER BY e.id {inner_order}
            LIMIT :limit
        ) AS feed
        ORDER BY id ASC
    """

    with engine.connect() as conn:
        rows = conn.execute(text(sql), params).mappings().all()
    return [dict(row) for row in rows]


@app.get("/api/requests/{request_id}/events", dependencies=manager_only)
def request_events(request_id: int):
    """History of a request, oldest first. Also works for a deleted request
    (its events are kept); 404 only if there is no request and no events."""
    with engine.connect() as conn:
        rows = conn.execute(
            text(SQL_EVENTS + " WHERE request_id = :id ORDER BY event_date ASC, id ASC"),
            {"id": request_id},
        ).mappings().all()
        if not rows:
            get_request(conn, request_id)   # 404 if it does not exist
    return [dict(row) for row in rows]


@app.get("/api/lockers/{locker_id}/events", dependencies=manager_only)
def locker_events(locker_id: int, limit: int = Query(50, ge=1, le=500)):
    """History of a locker (manager actions and sensor events), newest first."""
    with engine.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM lockers WHERE id = :id"), {"id": locker_id}
        ).first()
        if exists is None:
            raise HTTPException(status_code=404, detail="Locker not found")
        rows = conn.execute(
            text(SQL_EVENTS + " WHERE locker_id = :id ORDER BY event_date DESC, id DESC LIMIT :limit"),
            {"id": locker_id, "limit": limit},
        ).mappings().all()
    return [dict(row) for row in rows]


# ---------------------------------------------------------------------------
# LOCK / UNLOCK (downlink through the IPS ChirpStack)
# The XIAO is LoRaWAN class A: the command waits in the ChirpStack queue and is
# delivered right after the next uplink of the locker. The new latch state
# arrives in that uplink (GET /api/lockers/{id} -> "locked").
# Firmware: FPort 1, 0x01 = unlock, 0x00 = lock.
# ---------------------------------------------------------------------------

LATCH_COMMANDS = {
    "unlock": (b"\x01", "unlock_requested"),
    "lock":   (b"\x00", "lock_requested"),
}


def send_latch_command(locker_id: int, command: str):
    payload, event_type = LATCH_COMMANDS[command]

    with engine.connect() as conn:
        locker = conn.execute(
            text("SELECT id, dev_eui FROM lockers WHERE id = :id"), {"id": locker_id}
        ).mappings().first()
    if locker is None:
        raise HTTPException(status_code=404, detail="Locker not found")
    if not locker["dev_eui"]:
        raise HTTPException(status_code=409, detail="The locker has no device (dev_eui) linked")

    try:
        enviar_downlink(locker["dev_eui"], payload)
    except DownlinkError as error:
        raise HTTPException(status_code=503, detail=f"Could not send the command: {error}")

    with engine.begin() as conn:
        active_request = conn.execute(
            text("""
                SELECT id FROM requests
                WHERE locker_id = :id AND status IN ('Approved', 'Deposited')
                LIMIT 1
            """),
            {"id": locker_id},
        ).scalar()
        log_event(conn, event_type, "manager", request_id=active_request, locker_id=locker_id,
                  description="Downlink queued in ChirpStack; delivered after the next uplink")

    return {
        "success": True,
        "queued": True,
        "detail": "Command queued: the locker receives it right after its next uplink",
    }


@app.post("/api/lockers/{locker_id}/unlock", dependencies=manager_only)
def unlock_locker(locker_id: int):
    """Unlocks the locker latch (servo to 90 degrees)."""
    return send_latch_command(locker_id, "unlock")


@app.post("/api/lockers/{locker_id}/lock", dependencies=manager_only)
def lock_locker(locker_id: int):
    """Locks the locker latch (servo to 0 degrees)."""
    return send_latch_command(locker_id, "lock")


# ---------------------------------------------------------------------------
# XIAO ESP32 (locker events: Wi-Fi or TTN over MQTT)
# The payload keys/values (porta, trinco, ABERTA...) are defined by the
# firmware, so they are kept as they are.
# ---------------------------------------------------------------------------

# Old version (replaced by the one below, which also keeps the readings history)
# def process_uplink(data: dict):
#     dev_eui = data["end_device_ids"]["dev_eui"]
#     state = data["uplink_message"]["decoded_payload"]
#
#     now = datetime.now().strftime("%H:%M:%S")
#     line = (f"[{now}] {dev_eui}: door={state['porta']} "
#             f"latch={state['trinco']}")
#     if "ocupado" in state:
#         line += " locker=" + ("OCCUPIED" if state["ocupado"] else "EMPTY")
#     if state.get("alerta"):
#         line += "  <-- ALERT: forced opening!"
#     print(line, flush=True)
#
#     door_open = state["porta"] == "ABERTA"
#     alert = bool(state.get("alerta", False))
#
#     with engine.begin() as conn:
#         # Previous state (locked until the end of the transaction), to record
#         # only real changes and not every repeated uplink.
#         locker = conn.execute(
#             text("SELECT id, door_open, alert FROM lockers WHERE dev_eui = :dev_eui FOR UPDATE"),
#             {"dev_eui": dev_eui},
#         ).mappings().first()
#
#         if locker is None:
#             print(f"  (no locker linked to device {dev_eui})", flush=True)
#             return {"error": f"No locker linked to device {dev_eui}"}
#
#         conn.execute(
#             text("""
#                 UPDATE lockers
#                 SET door_open = :door_open,
#                     locked = :locked,
#                     alert = :alert,
#                     has_item = :has_item,
#                     last_communication = CURRENT_TIMESTAMP
#                 WHERE id = :id
#             """),
#             {
#                 "door_open": door_open,
#                 "locked": state["trinco"] == "TRANCADO",
#                 "alert": alert,
#                 "has_item": state.get("ocupado", False),
#                 "id": locker["id"],
#             },
#         )
#
#         door_changed = locker["door_open"] is not None and door_open != locker["door_open"]
#         alert_started = alert and not locker["alert"]
#
#         if door_changed or alert_started:
#             active_request = conn.execute(
#                 text("""
#                     SELECT id FROM requests
#                     WHERE locker_id = :id AND status IN ('Approved', 'Deposited')
#                     LIMIT 1
#                 """),
#                 {"id": locker["id"]},
#             ).scalar()
#
#             if door_changed:
#                 log_event(conn, "door_opened" if door_open else "door_closed", "sensor",
#                           request_id=active_request, locker_id=locker["id"])
#             if alert_started:
#                 log_event(conn, "alert", "sensor",
#                           request_id=active_request, locker_id=locker["id"],
#                           description="Forced opening detected")
#
#     return {"success": True}


def process_uplink(data: dict):
    dev_eui = data["end_device_ids"]["dev_eui"]
    uplink = data["uplink_message"]
    state = uplink["decoded_payload"]

    now = datetime.now().strftime("%H:%M:%S")
    line = (f"[{now}] {dev_eui}: door={state['porta']} "
            f"latch={state['trinco']}")
    if "ocupado" in state:
        line += " locker=" + ("OCCUPIED" if state["ocupado"] else "EMPTY")
    if state.get("alerta"):
        line += "  <-- ALERT: forced opening!"
    print(line, flush=True)

    # Signal quality (from the TTN / ChirpStack). Empty (NULL) in Wi-Fi mode.
    signal = (uplink.get("rx_metadata") or [{}])[0]
    lora = uplink.get("settings", {}).get("data_rate", {}).get("lora", {})

    values = {
        "dev_eui": dev_eui,
        "door_open": state["porta"] == "ABERTA",
        "locked": state["trinco"] == "TRANCADO",
        "alert": bool(state.get("alerta", False)),
        "has_item": bool(state.get("ocupado", False)),
        "rssi": signal.get("rssi"),
        "snr": signal.get("snr"),
        "sf": lora.get("spreading_factor"),
        "received_at": uplink.get("received_at"),
    }

    with engine.begin() as conn:
        # Previous state (locked until the end of the transaction), to record
        # only real changes in events and not every repeated uplink.
        locker = conn.execute(
            text("SELECT id, door_open, alert FROM lockers WHERE dev_eui = :dev_eui FOR UPDATE"),
            {"dev_eui": dev_eui},
        ).mappings().first()

        if locker is None:
            print(f"  (no locker linked to device {dev_eui})", flush=True)
            return {"error": f"No locker linked to device {dev_eui}"}
        values["locker_id"] = locker["id"]

        # 1. Current state of the locker
        conn.execute(
            text("""
                UPDATE lockers
                SET door_open = :door_open,
                    locked = :locked,
                    alert = :alert,
                    has_item = :has_item,
                    last_communication = CURRENT_TIMESTAMP
                WHERE id = :locker_id
            """),
            values,
        )

        # 2. History: one new row for each message received
        conn.execute(
            text("""
                INSERT INTO readings (locker_id, dev_eui, door_open, locked, has_item,
                                      alert, rssi, snr, sf, received_at)
                VALUES (:locker_id, :dev_eui, :door_open, :locked, :has_item,
                        :alert, :rssi, :snr, :sf,
                        COALESCE(CAST(:received_at AS TIMESTAMPTZ), now()))
                ON CONFLICT (dev_eui, received_at) DO NOTHING
            """),
            values,
        )

        # 3. Events (door opened/closed, alert), only when the state changes
        door_changed = (locker["door_open"] is not None
                        and values["door_open"] != locker["door_open"])
        alert_started = values["alert"] and not locker["alert"]

        if door_changed or alert_started:
            active_request = conn.execute(
                text("""
                    SELECT id FROM requests
                    WHERE locker_id = :id AND status IN ('Approved', 'Deposited')
                    LIMIT 1
                """),
                {"id": locker["id"]},
            ).scalar()

            if door_changed:
                log_event(conn, "door_opened" if values["door_open"] else "door_closed", "sensor",
                          request_id=active_request, locker_id=locker["id"])
            if alert_started:
                log_event(conn, "alert", "sensor",
                          request_id=active_request, locker_id=locker["id"],
                          description="Forced opening detected")

    return {"success": True}


@app.get("/api/readings", dependencies=manager_only)
def list_readings(locker_id: int | None = None, limit: int = Query(100, ge=1, le=1000)):
    """History of the uplinks received, most recent first."""
    sql = """
        SELECT id, locker_id, door_open, locked, has_item, alert,
               rssi, snr, sf, received_at
        FROM readings
    """
    params = {"limit": limit}
    if locker_id is not None:
        sql += " WHERE locker_id = :locker_id"
        params["locker_id"] = locker_id
    sql += " ORDER BY received_at DESC LIMIT :limit"

    with engine.connect() as conn:
        rows = conn.execute(text(sql), params).mappings().all()
    return [dict(row) for row in rows]

# Simulated uplinks (tests without the XIAO) and the old Wi-Fi mode of the
# XIAO. Real uplinks arrive by MQTT and do not use this route. It writes the
# locker state directly, so it requires the header
# "X-Uplink-Key: <UPLINK_API_KEY from .env>" (a key of its own: if the Wi-Fi
# firmware leaks it, only uplinks are exposed, not the manager endpoints).
uplink_key_header = APIKeyHeader(name="X-Uplink-Key", auto_error=False)


def require_uplink_key(key: str | None = Security(uplink_key_header)):
    expected = os.environ.get("UPLINK_API_KEY")
    if not expected:
        raise HTTPException(status_code=503, detail="UPLINK_API_KEY is not configured on the server")
    if key is None or not secrets.compare_digest(key, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing uplink key")


@app.post("/uplink", dependencies=[Depends(require_uplink_key)])
def receive_uplink(data: dict):
    return process_uplink(data)


# ---------------------------------------------------------------------------
# TTN WEBHOOK (alternative to MQTT on networks that block port 8883)
# The TTN sends each uplink by HTTPS to this route, through the tunnel
# (see tunel_webhook.py). The webhook sends the header
# "X-Webhook-Secret: <TTN_WEBHOOK_SECRET from .env>".
# ---------------------------------------------------------------------------

webhook_secret_header = APIKeyHeader(name="X-Webhook-Secret", auto_error=False)


def require_webhook_secret(key: str | None = Security(webhook_secret_header)):
    expected = os.environ.get("TTN_WEBHOOK_SECRET")
    if not expected:
        raise HTTPException(status_code=503, detail="TTN_WEBHOOK_SECRET is not configured on the server")
    if key is None or not secrets.compare_digest(key, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing webhook secret")


@app.post("/ttn/uplink", dependencies=[Depends(require_webhook_secret)], include_in_schema=False)
def ttn_webhook_uplink(data: dict):
    # Same filter as the MQTT client: ignore messages without application data
    if "decoded_payload" not in data.get("uplink_message", {}):
        return {"ignored": "no decoded_payload"}
    print("[WEBHOOK] Uplink recebido do TTN", flush=True)
    return process_uplink(data)
