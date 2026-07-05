"""
User endpoint tests.

Covers: /users/me (GET, PATCH), password change, self-delete,
admin listing, admin activate/deactivate, admin delete.
"""

import pytest
from httpx import AsyncClient

from tests.conftest import _login, _logout, _register

pytestmark = pytest.mark.asyncio


# ---------------------------------------------------------------------------
# /users/me
# ---------------------------------------------------------------------------

async def test_me_returns_current_user(client: AsyncClient):
    await _register(client, "me@example.com", org="me-org")
    await _login(client, "me@example.com")
    resp = await client.get("/api/v1/users/me")
    assert resp.status_code == 200
    assert resp.json()["email"] == "me@example.com"


async def test_update_me_full_name(client: AsyncClient):
    await _register(client, "update@example.com", org="update-org")
    await _login(client, "update@example.com")
    resp = await client.patch("/api/v1/users/me", json={"full_name": "Alice Smith"})
    assert resp.status_code == 200
    assert resp.json()["full_name"] == "Alice Smith"


async def test_change_password(client: AsyncClient):
    await _register(client, "pwd@example.com", org="pwd-org")
    await _login(client, "pwd@example.com")

    resp = await client.patch("/api/v1/users/me/password", json={
        "current_password": "password123",
        "new_password": "newpassword456",
    })
    assert resp.status_code == 204

    # old password should now fail
    await _logout(client)
    bad = await client.post("/api/v1/auth/login", json={
        "email": "pwd@example.com",
        "password": "password123",
    })
    assert bad.status_code == 401

    # new password should work
    good = await client.post("/api/v1/auth/login", json={
        "email": "pwd@example.com",
        "password": "newpassword456",
    })
    assert good.status_code == 200


async def test_change_password_wrong_current(client: AsyncClient):
    await _register(client, "badpwd@example.com", org="badpwd-org")
    await _login(client, "badpwd@example.com")
    resp = await client.patch("/api/v1/users/me/password", json={
        "current_password": "wrong-password",
        "new_password": "newpassword456",
    })
    assert resp.status_code == 400


async def test_delete_me(client: AsyncClient):
    await _register(client, "delete-me@example.com", org="delete-org")
    await _login(client, "delete-me@example.com")
    resp = await client.delete("/api/v1/users/me")
    assert resp.status_code == 204

    # should no longer be able to log in
    login = await client.post("/api/v1/auth/login", json={
        "email": "delete-me@example.com",
        "password": "password123",
    })
    assert login.status_code == 401


# ---------------------------------------------------------------------------
# Admin-only endpoints
# ---------------------------------------------------------------------------

async def _setup_org_with_admin_and_member(
    client: AsyncClient, suffix: str
) -> tuple[str, str]:
    """Register admin + member in the same org. Returns (admin_email, member_email).
    Client is left logged in as admin after this call.
    """
    admin_email = f"admin-{suffix}@example.com"
    member_email = f"member-{suffix}@example.com"
    org_name = f"org-{suffix}"

    # first registration → admin
    await _register(client, admin_email, org=org_name)
    await _login(client, admin_email)
    await _logout(client)

    # second registration → member
    await _register(client, member_email, org=org_name)
    await _login(client, member_email)
    await _logout(client)

    # leave client logged in as admin
    await _login(client, admin_email)
    return admin_email, member_email


async def test_list_users_as_admin(client: AsyncClient):
    admin, member = await _setup_org_with_admin_and_member(client, "list")

    resp = await client.get("/api/v1/users")
    assert resp.status_code == 200
    emails = [u["email"] for u in resp.json()]
    assert admin in emails
    assert member in emails


async def test_list_users_forbidden_for_member(client: AsyncClient):
    _, member = await _setup_org_with_admin_and_member(client, "list-member")
    await _logout(client)
    await _login(client, member)

    resp = await client.get("/api/v1/users")
    assert resp.status_code == 403


async def test_admin_deactivate_and_reactivate_user(client: AsyncClient):
    admin, member = await _setup_org_with_admin_and_member(client, "status")

    users = (await client.get("/api/v1/users")).json()
    member_id = next(u["id"] for u in users if u["email"] == member)

    # deactivate
    resp = await client.patch(f"/api/v1/users/{member_id}/status", json={"is_active": False})
    assert resp.status_code == 204

    # deactivated user cannot log in
    await _logout(client)
    login = await client.post("/api/v1/auth/login", json={
        "email": member,
        "password": "password123",
    })
    assert login.status_code == 403

    # reactivate
    await _login(client, admin)
    resp = await client.patch(f"/api/v1/users/{member_id}/status", json={"is_active": True})
    assert resp.status_code == 204


async def test_admin_delete_user(client: AsyncClient):
    admin, member = await _setup_org_with_admin_and_member(client, "del-user")

    users = (await client.get("/api/v1/users")).json()
    member_id = next(u["id"] for u in users if u["email"] == member)

    resp = await client.delete(f"/api/v1/users/{member_id}")
    assert resp.status_code == 204

    # confirm gone
    resp = await client.get(f"/api/v1/users/{member_id}")
    assert resp.status_code == 404
