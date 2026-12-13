import pytest

from fastapi.testclient import TestClient
from app.main import app
from app.database import get_connection
client = TestClient(app)

TEST_EMAIL = "testuser2026@example.com"


@pytest.fixture(autouse=True)
def clean_test_user():
    connection = get_connection()
    try:
        connection.execute(
            "DELETE FROM users WHERE email = ?",
            (TEST_EMAIL,)
        )
        connection.commit()
    finally:
        connection.close()

    yield

    connection = get_connection()
    try:
        connection.execute(
            "DELETE FROM users WHERE email = ?",
            (TEST_EMAIL,)
        )
        connection.commit()
    finally:
        connection.close()


def register_test_user():
    return client.post(
        "/api/auth/register",
        json={
            "name": "Test User",
            "email": TEST_EMAIL,
            "password": "Test@12345"
        }
    )


def test_user_registration():
    response = register_test_user()

    assert response.status_code == 201
    assert response.json()["message"] == "User registered successfully"


def test_duplicate_registration():
    register_test_user()

    response = register_test_user()

    assert response.status_code == 409


def test_user_login():
    register_test_user()

    response = client.post(
        "/api/auth/login",
        data={
            "username": TEST_EMAIL,
            "password": "Test@12345"
        }
    )

    assert response.status_code == 200
    assert "access_token" in response.json()
    assert response.json()["token_type"] == "bearer"
    
    
def test_access_protected_route_with_token():
    register_test_user()

    login_response = client.post(
        "/api/auth/login",
        data={
            "username": TEST_EMAIL,
            "password": "Test@12345"
        }
    )

    token = login_response.json()["access_token"]

    response = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 200
    assert response.json()["email"] == TEST_EMAIL


def test_protected_route_without_token():
    response = client.get("/api/auth/me")

    assert response.status_code == 401
