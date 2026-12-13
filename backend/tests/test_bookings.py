from datetime import datetime, timedelta
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.database import get_connection

client = TestClient(app)

ADMIN_EMAIL = "booking_admin@example.com"
USER_EMAIL = "booking_user@example.com"


@pytest.fixture(autouse=True)
def clean_test_data():
    connection = get_connection()
    try:
        event = connection.execute(
            "SELECT id FROM events WHERE event_code = ?",
            ("BOOK001",)
        ).fetchone()

        if event:
            connection.execute(
                "DELETE FROM bookings WHERE event_id = ?",
                (event["id"],)
            )
            connection.execute(
                "DELETE FROM events WHERE id = ?",
                (event["id"],)
            )

        connection.execute(
            "DELETE FROM users WHERE email IN (?, ?)",
            (ADMIN_EMAIL, USER_EMAIL)
        )
        connection.commit()
    finally:
        connection.close()

    yield


def create_user(email):
    response = client.post(
        "/api/auth/register",
        json={
            "name": "Booking Test User",
            "email": email,
            "password": "Test@12345"
        }
    )
    assert response.status_code == 201


def get_token(email):
    response = client.post(
        "/api/auth/login",
        data={
            "username": email,
            "password": "Test@12345"
        }
    )
    return response.json()["access_token"]


def create_test_event():
    create_user(ADMIN_EMAIL)

    connection = get_connection()
    connection.execute(
        "UPDATE users SET role = 'admin' WHERE email = ?",
        (ADMIN_EMAIL,)
    )
    connection.commit()
    connection.close()

    token = get_token(ADMIN_EMAIL)

    response = client.post(
        "/api/events",
        json={
            "event_code": "BOOK001",
            "name": "Python Conference",
            "venue": "Kolkata",
            "category": "Technology",
            "date_time": (
                datetime.now() + timedelta(days=10)
            ).isoformat(),
            "ticket_price": 500,
            "seats_available": 10
        },
        headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 201


def create_booking_user():
    create_user(USER_EMAIL)
    return get_token(USER_EMAIL)


def test_user_can_book_tickets():
    create_test_event()
    token = create_booking_user()

    response = client.post(
        "/api/bookings",
        json={"event_code": "BOOK001", "tickets": 2},
        headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 201
    assert response.json()["tickets"] == 2
    assert response.json()["total_price"] == 1000

    connection = get_connection()
    event = connection.execute(
        "SELECT seats_available FROM events WHERE event_code = ?",
        ("BOOK001",)
    ).fetchone()
    connection.close()

    assert event["seats_available"] == 8


def test_booking_more_than_available_seats():
    create_test_event()
    token = create_booking_user()

    response = client.post(
        "/api/bookings",
        json={"event_code": "BOOK001", "tickets": 11},
        headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 409


def test_user_can_view_own_bookings():
    create_test_event()
    token = create_booking_user()

    client.post(
        "/api/bookings",
        json={"event_code": "BOOK001", "tickets": 2},
        headers={"Authorization": f"Bearer {token}"}
    )

    response = client.get(
        "/api/bookings",
        headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["event_code"] == "BOOK001"


def test_user_can_cancel_booking():
    create_test_event()
    token = create_booking_user()
    headers = {"Authorization": f"Bearer {token}"}

    booking_response = client.post(
        "/api/bookings",
        json={"event_code": "BOOK001", "tickets": 2},
        headers=headers
    )

    booking_id = booking_response.json()["booking_id"]

    response = client.delete(
        f"/api/bookings/{booking_id}",
        headers=headers
    )

    assert response.status_code == 200

    connection = get_connection()

    event = connection.execute(
        "SELECT seats_available FROM events WHERE event_code = ?",
        ("BOOK001",)
    ).fetchone()

    booking = connection.execute(
        "SELECT status FROM bookings WHERE id = ?",
        (booking_id,)
    ).fetchone()

    connection.close()

    assert event["seats_available"] == 10
    assert booking["status"] == "cancelled"
