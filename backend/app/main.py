from fastapi.middleware.cors import CORSMiddleware
import sqlite3
from datetime import datetime
from fastapi import FastAPI, HTTPException, Form, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field

from app.database import init_db, get_connection
from app.auth_utils import (
    hash_password,
    verify_password,
    create_access_token,
    verify_access_token
)

app = FastAPI(
    title="Event Ticket Booking API",
    description="Backend for an Event Ticket Booking System",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
    "http://localhost:5173",
    "http://127.0.0.1:5173"
],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# Create database tables
init_db()


class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: str
    password: str = Field(min_length=2, max_length=128)


class EventCreate(BaseModel):
    event_code: str = Field(min_length=2, max_length=30)
    name: str = Field(min_length=2, max_length=150)
    venue: str = Field(min_length=2, max_length=150)
    category: str = Field(min_length=2, max_length=80)
    date_time: str
    ticket_price: float = Field(ge=0)
    seats_available: int = Field(gt=0)


class BookingCreate(BaseModel):
    event_code: str
    tickets: int = Field(ge=1)

class AddSeatsRequest(BaseModel):
    seats: int = Field(gt=0)

    @property
    def parsed_date(self):
        return datetime.fromisoformat(self.date_time)

@app.get("/")
def home():
    return {
        "message": "Event Ticket Booking API is running"
    }


@app.post("/api/auth/register", status_code=201)
def register(data: RegisterRequest):
    email = data.email.strip().lower()

    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(status_code=422, detail="Invalid email")

    connection = get_connection()

    try:
        connection.execute(
            """
            INSERT INTO users (name, email, password_hash, role)
            VALUES (?, ?, ?, ?)
            """,
            (
                data.name.strip(),
                email,
                hash_password(data.password),
                "user"
            )
        )

        connection.commit()

        return {
            "message": "User registered successfully"
        }

    except sqlite3.IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="Email already registered"
        )

    finally:
        connection.close()


@app.post("/api/auth/login")
def login(
    username: str = Form(...),
    password: str = Form(...)
):
    email = username.strip().lower()

    connection = get_connection()

    try:
        user = connection.execute(
            "SELECT * FROM users WHERE email = ?",
            (email,)
        ).fetchone()

        if not user or not verify_password(
            password,
            user["password_hash"]
        ):
            raise HTTPException(
                status_code=401,
                detail="Invalid email or password"
            )

        token = create_access_token(
            user["id"],
            user["role"]
        )

        return {
            "access_token": token,
            "token_type": "bearer"
        }

    finally:
        connection.close()
   
def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(
        HTTPBearer(auto_error=False)
    )
):
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Authentication required"
        )

    payload = verify_access_token(credentials.credentials)

    if not payload:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token"
        )

    connection = get_connection()

    try:
        user = connection.execute(
            "SELECT id, name, email, role FROM users WHERE id = ?",
            (int(payload["sub"]),)
        ).fetchone()

        if not user:
            raise HTTPException(
                status_code=401,
                detail="User not found"
            )

        return dict(user)

    finally:
        connection.close()


@app.get("/api/auth/me")
def get_me(
    current_user: dict = Depends(get_current_user)
):
    return current_user

def get_admin_user(
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "admin":
        raise HTTPException(
            status_code=403,
            detail="Admin access required"
        )

    return current_user

@app.post("/api/events", status_code=201)
def create_event(
    data: EventCreate,
    admin: dict = Depends(get_admin_user)
):
    try:
        event_date = datetime.fromisoformat(data.date_time)
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail="Invalid event date format"
        )

    current_time = (
        datetime.now(event_date.tzinfo)
        if event_date.tzinfo
        else datetime.now()
    )

    if event_date <= current_time:
        raise HTTPException(
            status_code=422,
            detail="Event date must be in the future"
        )

    connection = get_connection()

    try:
        connection.execute(
            """
            INSERT INTO events (
                event_code, name, venue, category,
                date_time, ticket_price, seats_available
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data.event_code.strip().upper(),
                data.name.strip(),
                data.venue.strip(),
                data.category.strip(),
                event_date.isoformat(),
                data.ticket_price,
                data.seats_available
            )
        )

        connection.commit()

        return {
            "message": "Event created successfully",
            "event_code": data.event_code.strip().upper()
        }

    except sqlite3.IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="Event code already exists"
        )

    finally:
        connection.close()


@app.get("/api/events")
def list_events(
    search: str = "",
    start_date: str | None = None,
    end_date: str | None = None,
    min_price: float | None = None,
    max_price: float | None = None,
):
    # Validate date format
    for label, value in (
        ("start_date", start_date),
        ("end_date", end_date)
    ):
        if value:
            try:
                datetime.strptime(value, "%Y-%m-%d")
            except ValueError:
                raise HTTPException(
                    status_code=422,
                    detail=f"{label} must be in YYYY-MM-DD format"
                )

    # Validate date range
    if start_date and end_date and start_date > end_date:
        raise HTTPException(
            status_code=422,
            detail="Start date cannot be after end date"
        )

    # Validate price range
    if (
        min_price is not None
        and max_price is not None
        and min_price > max_price
    ):
        raise HTTPException(
            status_code=422,
            detail="Minimum price cannot be greater than maximum price"
        )

    conditions = []
    values = []

    # Search by event name, category, venue or code
    if search.strip():
        keyword = f"%{search.strip()}%"
        conditions.append("""
            (
                LOWER(name) LIKE LOWER(?)
                OR LOWER(category) LIKE LOWER(?)
                OR LOWER(venue) LIKE LOWER(?)
                OR LOWER(event_code) LIKE LOWER(?)
            )
        """)
        values.extend([keyword] * 4)

    # Start date filter
    if start_date:
        conditions.append("date(date_time) >= date(?)")
        values.append(start_date)

    # End date filter
    if end_date:
        conditions.append("date(date_time) <= date(?)")
        values.append(end_date)

    # Minimum price filter
    if min_price is not None:
        conditions.append("ticket_price >= ?")
        values.append(min_price)

    # Maximum price filter
    if max_price is not None:
        conditions.append("ticket_price <= ?")
        values.append(max_price)

    sql = "SELECT * FROM events"

    if conditions:
        sql += " WHERE " + " AND ".join(conditions)

    sql += " ORDER BY date_time ASC"

    connection = get_connection()

    try:
        rows = connection.execute(sql, values).fetchall()
        return [dict(row) for row in rows]
    finally:
        connection.close()

@app.get("/api/events")
def get_events(
    search: str = "",
    start_date: str | None = None,
    end_date: str | None = None,
    min_price: float | None = None,
    max_price: float | None = None
):
    connection = get_connection()

    try:
        conditions = []
        params = []

        if search.strip():
            keyword = f"%{search.strip()}%"
            conditions.append("""
                (
                    LOWER(name) LIKE LOWER(?)
                    OR LOWER(category) LIKE LOWER(?)
                    OR LOWER(venue) LIKE LOWER(?)
                    OR LOWER(event_code) LIKE LOWER(?)
                )
            """)
            params.extend([keyword] * 4)

        if start_date:
            try:
                datetime.strptime(start_date, "%Y-%m-%d")
            except ValueError:
                raise HTTPException(
                    status_code=422,
                    detail="Invalid start_date. Use YYYY-MM-DD"
                )
            conditions.append("date(date_time) >= date(?)")
            params.append(start_date)

        if end_date:
            try:
                datetime.strptime(end_date, "%Y-%m-%d")
            except ValueError:
                raise HTTPException(
                    status_code=422,
                    detail="Invalid end_date. Use YYYY-MM-DD"
                )
            conditions.append("date(date_time) <= date(?)")
            params.append(end_date)

        if min_price is not None:
            if min_price < 0:
                raise HTTPException(
                    status_code=422,
                    detail="Minimum price cannot be negative"
                )
            conditions.append("ticket_price >= ?")
            params.append(min_price)

        if max_price is not None:
            if max_price < 0:
                raise HTTPException(
                    status_code=422,
                    detail="Maximum price cannot be negative"
                )
            conditions.append("ticket_price <= ?")
            params.append(max_price)

        if min_price is not None and max_price is not None:
            if min_price > max_price:
                raise HTTPException(
                    status_code=422,
                    detail="Minimum price cannot exceed maximum price"
                )

        if start_date and end_date and start_date > end_date:
            raise HTTPException(
                status_code=422,
                detail="Start date cannot be after end date"
            )

        query = "SELECT * FROM events"

        if conditions:
            query += " WHERE " + " AND ".join(conditions)

        query += " ORDER BY date_time ASC"

        rows = connection.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    finally:
        connection.close()

        
@app.put("/api/events/{event_code}")
def update_event(
    event_code: str,
    data: EventCreate,
    admin: dict = Depends(get_admin_user)
):
    try:
        event_date = datetime.fromisoformat(data.date_time)
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail="Invalid event date"
        )

    now = (
        datetime.now(event_date.tzinfo)
        if event_date.tzinfo
        else datetime.now()
    )

    if event_date <= now:
        raise HTTPException(
            status_code=422,
            detail="Event must be in the future"
        )

    connection = get_connection()

    try:
        existing = connection.execute(
            "SELECT id FROM events WHERE event_code = ?",
            (event_code.upper(),)
        ).fetchone()

        if not existing:
            raise HTTPException(
                status_code=404,
                detail="Event not found"
            )

        connection.execute(
            """
            UPDATE events
            SET event_code = ?, name = ?, venue = ?,
                category = ?, date_time = ?,
                ticket_price = ?, seats_available = ?
            WHERE event_code = ?
            """,
            (
                data.event_code.strip().upper(),
                data.name.strip(),
                data.venue.strip(),
                data.category.strip(),
                event_date.isoformat(),
                data.ticket_price,
                data.seats_available,
                event_code.upper()
            )
        )

        connection.commit()

        updated = connection.execute(
            "SELECT * FROM events WHERE event_code = ?",
            (data.event_code.strip().upper(),)
        ).fetchone()

        return dict(updated)

    except sqlite3.IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="Event code already exists"
        )

    finally:
        connection.close()


@app.delete("/api/events/{event_code}")
def delete_event(
    event_code: str,
    admin: dict = Depends(get_admin_user)
):
    connection = get_connection()

    try:
        existing = connection.execute(
            "SELECT id FROM events WHERE event_code = ?",
            (event_code.upper(),)
        ).fetchone()

        if not existing:
            raise HTTPException(
                status_code=404,
                detail="Event not found"
            )

        bookings = connection.execute(
            "SELECT id FROM bookings WHERE event_id = ? LIMIT 1",
            (existing["id"],)
        ).fetchone()

        if bookings:
            raise HTTPException(
                status_code=409,
                detail="Cannot delete event with bookings"
            )

        connection.execute(
            "DELETE FROM events WHERE event_code = ?",
            (event_code.upper(),)
        )

        connection.commit()

        return {
            "message": "Event deleted successfully"
        }

    finally:
        connection.close()

@app.post("/api/events/{event_code}/add-seats")
def add_event_seats(
    event_code: str,
    data: AddSeatsRequest,
    admin: dict = Depends(get_admin_user)
):
    connection = get_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")

        event = connection.execute(
            "SELECT id FROM events WHERE event_code = ?",
            (event_code.upper(),)
        ).fetchone()

        if not event:
            raise HTTPException(
                status_code=404,
                detail="Event not found"
            )

        connection.execute(
            """
            UPDATE events
            SET seats_available = seats_available + ?
            WHERE id = ?
            """,
            (data.seats, event["id"])
        )

        updated_event = connection.execute(
            "SELECT * FROM events WHERE id = ?",
            (event["id"],)
        ).fetchone()

        connection.commit()

        return dict(updated_event)

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()

@app.post("/api/bookings", status_code=201)
@app.post("/api/events/{event_code}/book", status_code=201)
def create_booking(
    data: BookingCreate,
    current_user: dict = Depends(get_current_user)
):
    connection = get_connection()

    try:
        # Prevent simultaneous bookings from overselling seats.
        connection.execute("BEGIN IMMEDIATE")

        event = connection.execute(
            "SELECT * FROM events WHERE event_code = ?",
            (data.event_code.strip().upper(),)
        ).fetchone()

        if not event:
            raise HTTPException(
                status_code=404,
                detail="Event not found"
            )

        event_date = datetime.fromisoformat(event["date_time"])
        now = (
            datetime.now(event_date.tzinfo)
            if event_date.tzinfo
            else datetime.now()
        )

        if event_date <= now:
            raise HTTPException(
                status_code=400,
                detail="Cannot book a past event"
            )

        if data.tickets > event["seats_available"]:
            raise HTTPException(
                status_code=409,
                detail="Not enough seats available"
            )

        total_price = event["ticket_price"] * data.tickets

        connection.execute(
            """
            UPDATE events
            SET seats_available = seats_available - ?
            WHERE id = ? AND seats_available >= ?
            """,
            (data.tickets, event["id"], data.tickets)
        )

        if connection.execute("SELECT changes()").fetchone()[0] != 1:
            raise HTTPException(
                status_code=409,
                detail="Not enough seats available"
            )

        cursor = connection.execute(
            """
            INSERT INTO bookings (
                user_id, event_id, tickets,
                total_price, booking_time, status
            )
            VALUES (?, ?, ?, ?, ?, 'confirmed')
            """,
            (
                current_user["id"],
                event["id"],
                data.tickets,
                total_price,
                datetime.now().isoformat()
            )
        )

        connection.commit()

        return {
            "booking_id": cursor.lastrowid,
            "event_code": event["event_code"],
            "tickets": data.tickets,
            "total_price": total_price,
            "status": "confirmed"
        }

    finally:
        connection.close()


@app.get("/api/bookings")
@app.get("/api/bookings/me")
def get_my_bookings(
    current_user: dict = Depends(get_current_user)
):
    connection = get_connection()

    try:
        rows = connection.execute(
            """
            SELECT
                b.id AS booking_id,
                e.event_code,
                e.name AS event_name,
                b.tickets,
                b.total_price,
                b.booking_time,
                b.status
            FROM bookings b
            JOIN events e ON b.event_id = e.id
            WHERE b.user_id = ?
            ORDER BY b.booking_time DESC
            """,
            (current_user["id"],)
        ).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


@app.delete("/api/bookings/{booking_id}")

def cancel_booking(
    booking_id: int,
    current_user: dict = Depends(get_current_user)
):
    connection = get_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")

        booking = connection.execute(
            """
            SELECT b.*, e.date_time
            FROM bookings b
            JOIN events e ON b.event_id = e.id
            WHERE b.id = ?
            """,
            (booking_id,)
        ).fetchone()

        if not booking:
            raise HTTPException(
                status_code=404,
                detail="Booking not found"
            )

        if booking["user_id"] != current_user["id"]:
            raise HTTPException(
                status_code=403,
                detail="You cannot cancel another user's booking"
            )

        if booking["status"] != "confirmed":
            raise HTTPException(
                status_code=409,
                detail="Booking is already cancelled"
            )

        event_date = datetime.fromisoformat(booking["date_time"])
        now = (
            datetime.now(event_date.tzinfo)
            if event_date.tzinfo
            else datetime.now()
        )

        if event_date <= now:
            raise HTTPException(
                status_code=400,
                detail="Cannot cancel after the event has started"
            )

        connection.execute(
            """
            UPDATE bookings
            SET status = 'cancelled'
            WHERE id = ?
            """,
            (booking_id,)
        )

        connection.execute(
            """
            UPDATE events
            SET seats_available = seats_available + ?
            WHERE id = ?
            """,
            (booking["tickets"], booking["event_id"])
        )

        connection.commit()

        return {
            "message": "Booking cancelled successfully",
            "booking_id": booking_id,
            "status": "cancelled"
        }

    finally:
        connection.close()

        


