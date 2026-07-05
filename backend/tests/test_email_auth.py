"""
Tests for email-related auth flows:
  - Email verification (GET /auth/verify-email)
  - Resend verification (POST /auth/resend-verification)
  - Password reset request (POST /auth/request-password-reset)
  - Password reset (POST /auth/reset-password)
  - require_verified dependency
  - Welcome + verification email fired on register
  - is_verified field in UserResponse

Strategy
--------
- ``app.services.email`` is patched via ``unittest.mock.patch`` so no real
  sends occur.
- Token functions are used directly to generate valid tokens in tests
  (same serializer, same key → tokens round-trip correctly).
- Expired / tampered tokens are constructed by mutating the token string.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.user import User
from app.services.auth import make_reset_token, make_verify_token
from tests.conftest import _login, _register


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

async def _get_user(db: AsyncSession, email: str) -> User:
    result = await db.execute(select(User).where(User.email == email))
    return result.scalar_one()


# ---------------------------------------------------------------------------
# Register sends welcome + verification emails
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_register_fires_welcome_and_verification_emails(client: AsyncClient):
    """register() should schedule welcome + verification emails as tasks."""
    with patch("app.services.email.send_welcome", new_callable=AsyncMock) as mock_welcome, \
         patch("app.services.email.send_verification", new_callable=AsyncMock) as mock_verify:

        resp = await client.post("/api/v1/auth/register", json={
            "email": "email1@example.com",
            "password": "password123",
            "org_name": "emailtest1",
        })

    assert resp.status_code == 201
    # give the background tasks a tick to run
    import asyncio
    await asyncio.sleep(0)
    assert mock_welcome.called
    assert mock_verify.called


# ---------------------------------------------------------------------------
# UserResponse includes is_verified
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_register_response_includes_is_verified(client: AsyncClient):
    resp = await client.post("/api/v1/auth/register", json={
        "email": "verified_field@example.com",
        "password": "password123",
        "org_name": "verifiedorg",
    })
    assert resp.status_code == 201
    data = resp.json()
    assert "is_verified" in data
    assert data["is_verified"] is False


# ---------------------------------------------------------------------------
# GET /auth/verify-email
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_verify_email_valid_token(client: AsyncClient, db: AsyncSession):
    """Valid token → is_verified becomes True."""
    await _register(client, "toverify@example.com")
    user = await _get_user(db, "toverify@example.com")
    assert user.is_verified is False

    token = make_verify_token("toverify@example.com")
    resp = await client.get(f"/api/v1/auth/verify-email?token={token}")

    assert resp.status_code == 200
    assert resp.json()["detail"] == "Email verified successfully."

    await db.refresh(user)
    assert user.is_verified is True
    assert user.verified_at is not None


@pytest.mark.asyncio
async def test_verify_email_already_verified(client: AsyncClient, db: AsyncSession):
    """Verifying an already-verified user returns a friendly message, not an error."""
    await _register(client, "alreadyverified@example.com")
    user = await _get_user(db, "alreadyverified@example.com")
    user.is_verified = True
    await db.commit()

    token = make_verify_token("alreadyverified@example.com")
    resp = await client.get(f"/api/v1/auth/verify-email?token={token}")

    assert resp.status_code == 200
    assert resp.json()["detail"] == "Email already verified."


@pytest.mark.asyncio
async def test_verify_email_invalid_token(client: AsyncClient):
    """Tampered token → 400."""
    resp = await client.get("/api/v1/auth/verify-email?token=notavalidtoken")
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_verify_email_expired_token(client: AsyncClient):
    """Expired token → 400.

    We simulate expiry by monkeypatching ``decode_verify_token`` to raise
    ``SignatureExpired`` directly — avoids needing to freeze time.
    """
    from itsdangerous import SignatureExpired
    with patch("app.api.routes.auth.decode_verify_token", side_effect=SignatureExpired("expired")):
        resp = await client.get("/api/v1/auth/verify-email?token=anytoken")
    assert resp.status_code == 400
    assert "expired" in resp.json()["detail"].lower()


# ---------------------------------------------------------------------------
# POST /auth/resend-verification
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_resend_verification_unauthenticated(client: AsyncClient):
    resp = await client.post("/api/v1/auth/resend-verification")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_resend_verification_sends_email(client: AsyncClient):
    """Authenticated unverified user → email is fired and 202 returned."""
    await _register(client, "resend@example.com")
    await _login(client, "resend@example.com")

    with patch("app.services.email.send_verification", new_callable=AsyncMock) as mock_send:
        resp = await client.post("/api/v1/auth/resend-verification")
        import asyncio; await asyncio.sleep(0)

    assert resp.status_code == 202
    assert mock_send.called


@pytest.mark.asyncio
async def test_resend_verification_already_verified(client: AsyncClient, db: AsyncSession):
    """Already-verified user gets a friendly message, no email sent."""
    await _register(client, "resend_verified@example.com")
    await _login(client, "resend_verified@example.com")

    user = await _get_user(db, "resend_verified@example.com")
    user.is_verified = True
    await db.commit()

    with patch("app.services.email.send_verification", new_callable=AsyncMock) as mock_send:
        resp = await client.post("/api/v1/auth/resend-verification")

    assert resp.status_code == 202
    assert resp.json()["detail"] == "Email already verified."
    mock_send.assert_not_called()


# ---------------------------------------------------------------------------
# POST /auth/request-password-reset
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_request_password_reset_known_email(client: AsyncClient):
    """Known email → email fired, always 202."""
    await _register(client, "reset_req@example.com")

    with patch("app.services.email.send_password_reset", new_callable=AsyncMock) as mock_send:
        resp = await client.post(
            "/api/v1/auth/request-password-reset",
            json={"email": "reset_req@example.com"},
        )
        import asyncio; await asyncio.sleep(0)

    assert resp.status_code == 202
    assert mock_send.called


@pytest.mark.asyncio
async def test_request_password_reset_unknown_email(client: AsyncClient):
    """Unknown email → still 202 (no email enum)."""
    with patch("app.services.email.send_password_reset", new_callable=AsyncMock) as mock_send:
        resp = await client.post(
            "/api/v1/auth/request-password-reset",
            json={"email": "ghost@example.com"},
        )

    assert resp.status_code == 202
    mock_send.assert_not_called()


# ---------------------------------------------------------------------------
# POST /auth/reset-password
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_reset_password_valid_token(client: AsyncClient, db: AsyncSession):
    """Valid reset token → password changed, old password rejected."""
    await _register(client, "resetme@example.com")

    token = make_reset_token("resetme@example.com")
    resp = await client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": "newpassword999"},
    )
    assert resp.status_code == 200
    assert resp.json()["detail"] == "Password updated successfully."

    # Old password no longer works
    resp2 = await client.post("/api/v1/auth/login", json={
        "email": "resetme@example.com",
        "password": "password123",
    })
    assert resp2.status_code == 401

    # New password works
    resp3 = await client.post("/api/v1/auth/login", json={
        "email": "resetme@example.com",
        "password": "newpassword999",
    })
    assert resp3.status_code == 200


@pytest.mark.asyncio
async def test_reset_password_invalid_token(client: AsyncClient):
    resp = await client.post(
        "/api/v1/auth/reset-password",
        json={"token": "badtoken", "new_password": "newpassword999"},
    )
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_reset_password_expired_token(client: AsyncClient):
    from itsdangerous import SignatureExpired
    with patch("app.api.routes.auth.decode_reset_token", side_effect=SignatureExpired("expired")):
        resp = await client.post(
            "/api/v1/auth/reset-password",
            json={"token": "anytoken", "new_password": "newpassword999"},
        )
    assert resp.status_code == 400
    assert "expired" in resp.json()["detail"].lower()


# ---------------------------------------------------------------------------
# require_verified dependency
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_require_verified_blocks_unverified(client: AsyncClient):
    """require_verified returns 403 for unverified users."""
    from fastapi import Depends
    from app.api.deps import require_verified
    from app.server import app

    @app.get("/test-verified-gate", tags=["test"])
    async def _gate(user=Depends(require_verified)):
        return {"ok": True}

    await _register(client, "unverified_gate@example.com")
    await _login(client, "unverified_gate@example.com")

    resp = await client.get("/test-verified-gate")
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_require_verified_allows_verified(client: AsyncClient, db: AsyncSession):
    """require_verified allows access for verified users."""
    from fastapi import Depends
    from app.api.deps import require_verified
    from app.server import app

    @app.get("/test-verified-gate-ok", tags=["test"])
    async def _gate_ok(user=Depends(require_verified)):
        return {"ok": True}

    await _register(client, "verified_gate@example.com")
    await _login(client, "verified_gate@example.com")

    user = await _get_user(db, "verified_gate@example.com")
    user.is_verified = True
    await db.commit()

    resp = await client.get("/test-verified-gate-ok")
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}
