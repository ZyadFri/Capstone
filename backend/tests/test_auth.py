from datetime import timedelta
from jose import jwt
import pytest

from app.core.config import settings
from app.core.security import create_access_token, verify_password
from app.db.models import User

REGISTER = {"email": "new@example.com", "full_name": "  New User  ", "password": "securepass123"}

def headers(token):
    return {"Authorization": f"Bearer {token}"}


def test_register_login_and_protected_session(client, db):
    response = client.post("/api/auth/register", json=REGISTER)
    assert response.status_code == 201
    data = response.json()
    assert data["full_name"] == "New User"
    user = db.get(User, data["user_id"])
    assert user.hashed_password != REGISTER["password"]
    assert verify_password(REGISTER["password"], user.hashed_password)
    assert "hashed_password" not in data
    me = client.get("/api/auth/me", headers=headers(data["access_token"]))
    assert me.status_code == 200
    assert me.json()["email"] == REGISTER["email"]
    assert "hashed_password" not in me.json()
    login = client.post("/api/auth/login", json={"email": "NEW@EXAMPLE.COM", "password": REGISTER["password"]})
    assert login.status_code == 200
    assert login.json()["user_id"] == data["user_id"]


def test_duplicate_email_case_insensitive(client):
    assert client.post("/api/auth/register", json=REGISTER).status_code == 201
    duplicate = client.post("/api/auth/register", json={**REGISTER, "email": "NEW@example.com"})
    assert duplicate.status_code == 409


@pytest.mark.parametrize("change", [
    {"email": "invalid"}, {"full_name": "   "}, {"password": "short"},
    {"password": " " * 8}, {"password": "a" * 73}, {"password": "é" * 37},
])
def test_invalid_registration_does_not_echo_password(client, change):
    response = client.post("/api/auth/register", json={**REGISTER, **change})
    assert response.status_code == 422
    for error in response.json()["detail"]:
        assert "input" not in error and "ctx" not in error


def test_wrong_and_unknown_credentials(client, test_user):
    for email in [test_user.email, "unknown@example.com"]:
        result = client.post("/api/auth/login", json={"email": email, "password": "wrong"})
        assert result.status_code == 401
        assert result.json()["detail"] == "Invalid email or password"


def test_inactive_user(client, db, test_user, auth_headers):
    test_user.is_active = False
    db.commit()
    assert client.post("/api/auth/login", json={"email": test_user.email, "password": "password123"}).status_code == 401
    assert client.get("/api/auth/me", headers=auth_headers).status_code == 401


def test_missing_and_bad_tokens(client, test_user):
    assert client.get("/api/auth/me").status_code == 401
    tokens = [
        "not-a-token",
        create_access_token({"sub": str(test_user.id)}, timedelta(seconds=-60)),
        create_access_token({"sub": "not-an-id"}),
        create_access_token({"sub": "999999999999999999999999"}),
        jwt.encode({"sub": str(test_user.id)}, settings.SECRET_KEY, algorithm=settings.ALGORITHM),
        create_access_token({"sub": "2147483647"}),
    ]
    for token in tokens:
        assert client.get("/api/auth/me", headers=headers(token)).status_code == 401


def test_profile_rejects_blank_name(client, auth_headers):
    assert client.patch("/api/auth/me", json={"full_name": "  "}, headers=auth_headers).status_code == 400
    assert client.get("/api/auth/me", headers=auth_headers).json()["full_name"] == "Promptly Creator"
