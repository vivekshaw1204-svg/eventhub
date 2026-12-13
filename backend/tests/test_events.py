
from datetime import datetime, timedelta
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.database import get_connection

client = TestClient(app)

ADMIN_EMAIL = "admin_event_test@example.com"
USER_EMAIL = "user_event_test@example.com"


@pytest.fixture(autouse=True)
def clean_test_data():
    connection = get_connection()
    try:
        connection.execute("DELETE FROM bookings")
        connection.execute("DELETE FROM events")
        connection.execute(
            "DELETE FROM users WHERE email IN (?, ?)",
            (ADMIN_EMAIL, USER_EMAIL)
        )
        connection.commit()
    finally:
        connection.close()

    yield

    connection = get_connection()
    try:
        connection.execute("DELETE FROM bookings")
        connection.execute("DELETE FROM events")
        connection.execute(
            "DELETE FROM users WHERE email IN (?, ?)",
            (ADMIN_EMAIL, USER_EMAIL)
        )
        connection.commit()
    finally:
        connection.close()


def create_user(email):
    response = client.post(
        "/api/auth/register",
        json={
            "name": "Test User",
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


def make_event():
    return {
        "event_code": "EVT001",
        "name": "Python Workshop",
        "venue": "Kolkata",
        "category": "Technology",
        "date_time": (
            datetime.now() + timedelta(days=10)
        ).isoformat(),
        "ticket_price": 500,
        "seats_available": 100
    }


def test_admin_can_create_event():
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
        json=make_event(),
        headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 201
    assert response.json()["event_code"] == "EVT001"


def test_normal_user_cannot_create_event():
    create_user(USER_EMAIL)
    token = get_token(USER_EMAIL)

    response = client.post(
        "/api/events",
        json=make_event(),
        headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 403


def test_user_can_view_and_search_events():
    create_user(ADMIN_EMAIL)

    connection = get_connection()
    connection.execute(
        "UPDATE users SET role = 'admin' WHERE email = ?",
        (ADMIN_EMAIL,)
    )
    connection.commit()
    connection.close()

    token = get_token(ADMIN_EMAIL)

    client.post(
        "/api/events",
        json=make_event(),
        headers={"Authorization": f"Bearer {token}"}
    )

    response = client.get("/api/events")

    assert response.status_code == 200
    assert len(response.json()) >= 1

    search_response = client.get(
        "/api/events",
        params={"search": "Python"}
    )

    assert search_response.status_code == 200
    assert any(
        event["event_code"] == "EVT001"
        for event in search_response.json()
    )
    

def get_admin_token():
    create_user(ADMIN_EMAIL)

    connection = get_connection()
    connection.execute(
        "UPDATE users SET role = 'admin' WHERE email = ?",
        (ADMIN_EMAIL,)
    )
    connection.commit()
    connection.close()

    return get_token(ADMIN_EMAIL)


def test_admin_can_update_event():
    token = get_admin_token()
    headers = {"Authorization": f"Bearer {token}"}

    client.post(
        "/api/events",
        json=make_event(),
        headers=headers
    )

    updated_event = make_event()
    updated_event["name"] = "Advanced Python Workshop"

    response = client.put(
        "/api/events/EVT001",
        json=updated_event,
        headers=headers
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Advanced Python Workshop"


def test_admin_can_delete_event():
    token = get_admin_token()
    headers = {"Authorization": f"Bearer {token}"}

    client.post(
        "/api/events",
        json=make_event(),
        headers=headers
    )

    response = client.delete(
        "/api/events/EVT001",
        headers=headers
    )

    assert response.status_code == 200

    events_response = client.get("/api/events")
    assert all(
        event["event_code"] != "EVT001"
        for event in events_response.json()
    )


def test_admin_can_add_seats_to_event():
    token = get_admin_token()
    headers = {"Authorization": f"Bearer {token}"}

    create_response = client.post(
        "/api/events",
        json=make_event(),
        headers=headers
    )
    assert create_response.status_code == 201

    response = client.post(
        "/api/events/EVT001/add-seats",
        json={"seats": 50},
        headers=headers
    )

    assert response.status_code == 200
    assert response.json()["seats_available"] == 150


def test_normal_user_cannot_add_seats():
    create_user(ADMIN_EMAIL)

    connection = get_connection()
    connection.execute(
        "UPDATE users SET role = 'admin' WHERE email = ?",
        (ADMIN_EMAIL,)
    )
    connection.commit()
    connection.close()

    admin_token = get_token(ADMIN_EMAIL)
    admin_headers = {
        "Authorization": f"Bearer {admin_token}"
    }

    client.post(
        "/api/events",
        json=make_event(),
        headers=admin_headers
    )

    create_user(USER_EMAIL)
    user_token = get_token(USER_EMAIL)

    response = client.post(
        "/api/events/EVT001/add-seats",
        json={"seats": 50},
        headers={"Authorization": f"Bearer {user_token}"}
    )

    assert response.status_code == 403

