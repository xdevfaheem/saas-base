"""
Auth endpoint tests.

Covers: register, login, logout, session expiry, duplicate email.
"""

import pytest
from httpx import AsyncClient

from tests.conftest import _login, _logout, _register

pytestmark = pytest.mark.asyncio


async def test_register_success(client: AsyncClient):
    resp = await client.post("/api/v1/auth/register", json={
        "email": "alice@example.com",
        "password": "password123",
        "org_name": "alice-org",
    })
    assert resp.status_code == 201
    data = resp.json()
    assert data["email"] == "alice@example.com"
    assert data["role"] == "admin"       # first user in org → admin
    assert data["is_active"] is True
    assert "hashed_password" not in data  # never leak the hash


async def test_register_duplicate_email(client: AsyncClient):
    await _register(client, "bob@example.com", org="bob-org")
    resp = await client.post("/api/v1/auth/register", json={
        "email": "bob@example.com",
        "password": "password123",
        "org_name": "bob-org",
    })
    assert resp.status_code == 409


async def test_second_user_in_org_is_member(client: AsyncClient):
    await _register(client, "owner@example.com", org="shared-org")
    resp = await client.post("/api/v1/auth/register", json={
        "email": "member@example.com",
        "password": "password123",
        "org_name": "shared-org",
    })
    assert resp.status_code == 201
    assert resp.json()["role"] == "member"


async def test_login_success_sets_cookie(client: AsyncClient):
    await _register(client, "carol@example.com", org="carol-org")
    resp = await client.post("/api/v1/auth/login", json={
        "email": "carol@example.com",
        "password": "password123",
    })
    assert resp.status_code == 200
    assert "session_id" in resp.cookies


async def test_login_wrong_password(client: AsyncClient):
    await _register(client, "dave@example.com", org="dave-org")
    resp = await client.post("/api/v1/auth/login", json={
        "email": "dave@example.com",
        "password": "wrong-password",
    })
    assert resp.status_code == 401


async def test_login_unknown_email(client: AsyncClient):
    resp = await client.post("/api/v1/auth/login", json={
        "email": "nobody@example.com",
        "password": "password123",
    })
    assert resp.status_code == 401


async def test_logout_clears_session(client: AsyncClient):
    await _register(client, "eve@example.com", org="eve-org")
    await _login(client, "eve@example.com")

    # confirm /users/me works before logout
    me = await client.get("/api/v1/users/me")
    assert me.status_code == 200

    await _logout(client)

    # session is invalidated — subsequent request should 401
    me_after = await client.get("/api/v1/users/me")
    assert me_after.status_code == 401


async def test_no_cookie_returns_401(client: AsyncClient):
    resp = await client.get("/api/v1/users/me")
    assert resp.status_code == 401


async def test_tampered_session_returns_401(client: AsyncClient):
    client.cookies.set("session_id", "this-is-not-a-valid-session")
    resp = await client.get("/api/v1/users/me")
    assert resp.status_code == 401
