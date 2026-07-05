"""
Tests for the billing module.

Strategy
--------
All Dodo Payments SDK calls are mocked at the service module level
(``app.services.billing.dodo_client``) so no real HTTP requests are made.

The webhook signature verification is bypassed by patching ``dodo_client.webhooks.unwrap``
to return a pre-built event object directly.

Fixtures
--------
All fixtures from ``conftest.py`` are inherited:
- ``client``   — AsyncClient wired to the FastAPI app with the test DB
- ``fake_redis`` — autouse, swaps Redis with fakeredis
- ``mock_storage`` — autouse, stubs out R2 calls

Helpers
-------
``_register / _login / _logout`` from conftest are re-used.
"""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import app.services.billing as billing_svc
from app.db.models.org import Organisation
from tests.conftest import _login, _register


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

async def _get_org(db: AsyncSession, org_id: int) -> Organisation:
    result = await db.execute(select(Organisation).where(Organisation.id == org_id))
    return result.scalar_one()


def _make_mock_dodo_client() -> MagicMock:
    """Return a MagicMock that mimics AsyncDodoPayments with async methods."""
    mock = MagicMock()

    # customers.create
    customer_resp = SimpleNamespace(customer_id="cust_test_001")
    mock.customers.create = AsyncMock(return_value=customer_resp)

    # checkout_sessions.create
    checkout_resp = SimpleNamespace(checkout_url="https://pay.dodopayments.com/checkout/test123")
    mock.checkout_sessions.create = AsyncMock(return_value=checkout_resp)

    # subscriptions.update
    mock.subscriptions.update = AsyncMock(return_value=SimpleNamespace())

    # webhooks.unwrap (synchronous in the SDK)
    mock.webhooks.unwrap = MagicMock()

    return mock


# ---------------------------------------------------------------------------
# GET /billing/subscription
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_get_subscription_unauthenticated(client: AsyncClient):
    resp = await client.get("/api/v1/billing/subscription")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_get_subscription_no_plan(client: AsyncClient, db: AsyncSession):
    await _register(client, "sub@example.com")
    await _login(client, "sub@example.com")

    resp = await client.get("/api/v1/billing/subscription")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] is None
    assert data["plan"] is None
    assert data["subscription_id"] is None
    assert data["trial_ends_at"] is None


@pytest.mark.asyncio
async def test_get_subscription_with_active_plan(client: AsyncClient, db: AsyncSession):
    user_data = await _register(client, "active@example.com")
    await _login(client, "active@example.com")

    # Manually set org billing state
    org = await _get_org(db, user_data["org_id"])
    org.subscription_status = "active"
    org.plan = "prod_starter_001"
    org.subscription_id = "sub_test_001"
    await db.commit()

    resp = await client.get("/api/v1/billing/subscription")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "active"
    assert data["plan"] == "prod_starter_001"
    assert data["subscription_id"] == "sub_test_001"


# ---------------------------------------------------------------------------
# POST /billing/checkout
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_checkout_requires_auth(client: AsyncClient):
    resp = await client.post(
        "/api/v1/billing/checkout",
        json={"product_id": "prod_001", "return_url": "https://app.example.com/thanks"},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_checkout_member_gets_403(client: AsyncClient, db: AsyncSession):
    """Non-admin members cannot create checkout sessions."""
    # Register creates admin; login as that user then register a second user as member
    await _register(client, "admin@example.com", org="testorg")
    await _login(client, "admin@example.com")

    # Register a second member in the same org (use a different client flow — just
    # create the user directly by registering with a new email which creates a new org,
    # then test that non-admin role blocks access)
    member_client_resp = await client.post("/api/v1/auth/register", json={
        "email": "member@example.com",
        "password": "password123",
        "org_name": "memberorg",
    })
    assert member_client_resp.status_code == 201

    # Login as member (who is admin of their own org but we'll test using a user
    # whose role we downgrade)
    from app.db.models.user import Role
    from sqlalchemy import select
    from app.db.models.user import User

    result = await db.execute(select(User).where(User.email == "member@example.com"))
    member = result.scalar_one()
    member.role = Role.member
    await db.commit()

    # Log out admin, log in member
    await client.post("/api/v1/auth/logout")
    await _login(client, "member@example.com")

    mock_dodo = _make_mock_dodo_client()
    with patch.object(billing_svc, "dodo_client", mock_dodo):
        resp = await client.post(
            "/api/v1/billing/checkout",
            json={"product_id": "prod_001", "return_url": "https://app.example.com/thanks"},
        )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_checkout_admin_creates_session(client: AsyncClient, db: AsyncSession):
    """Admin can create a checkout session; response contains checkout_url."""
    await _register(client, "checkoutadmin@example.com")
    await _login(client, "checkoutadmin@example.com")

    mock_dodo = _make_mock_dodo_client()
    with patch.object(billing_svc, "dodo_client", mock_dodo):
        resp = await client.post(
            "/api/v1/billing/checkout",
            json={
                "product_id": "prod_starter_001",
                "return_url": "https://app.example.com/thanks",
                "cancel_url": "https://app.example.com/cancel",
            },
        )

    assert resp.status_code == 201
    data = resp.json()
    assert "checkout_url" in data
    assert data["checkout_url"] == "https://pay.dodopayments.com/checkout/test123"


# ---------------------------------------------------------------------------
# POST /billing/cancel
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_cancel_no_subscription_400(client: AsyncClient, db: AsyncSession):
    await _register(client, "cancel@example.com")
    await _login(client, "cancel@example.com")

    mock_dodo = _make_mock_dodo_client()
    with patch.object(billing_svc, "dodo_client", mock_dodo):
        resp = await client.post("/api/v1/billing/cancel")
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_cancel_active_subscription(client: AsyncClient, db: AsyncSession):
    user_data = await _register(client, "cancelactive@example.com")
    await _login(client, "cancelactive@example.com")

    org = await _get_org(db, user_data["org_id"])
    org.subscription_id = "sub_active_001"
    org.subscription_status = "active"
    await db.commit()

    mock_dodo = _make_mock_dodo_client()
    with patch.object(billing_svc, "dodo_client", mock_dodo):
        resp = await client.post("/api/v1/billing/cancel")

    assert resp.status_code == 204

    await db.refresh(org)
    assert org.subscription_status == "cancelled"


# ---------------------------------------------------------------------------
# POST /billing/webhook
# ---------------------------------------------------------------------------

def _make_sub_event(event_type: str, sub_id: str, product_id: str, customer_id: str):
    """Build a fake unwrapped webhook event mimicking the Dodo SDK structure."""
    data = SimpleNamespace(
        subscription_id=sub_id,
        product_id=product_id,
        customer=SimpleNamespace(customer_id=customer_id),
        trial_period_days=0,
    )
    return SimpleNamespace(type=event_type, data=data, business_id="biz_001", timestamp=datetime(2026, 7, 4, tzinfo=timezone.utc))


def _make_payment_event(sub_id: str, customer_id: str):
    data = SimpleNamespace(
        subscription_id=sub_id,
        customer=SimpleNamespace(customer_id=customer_id),
    )
    return SimpleNamespace(type="payment.succeeded", data=data, business_id="biz_001", timestamp=datetime(2026, 7, 4, tzinfo=timezone.utc))


@pytest.mark.asyncio
async def test_webhook_invalid_signature_returns_401(client: AsyncClient):
    mock_dodo = _make_mock_dodo_client()
    mock_dodo.webhooks.unwrap = MagicMock(side_effect=Exception("bad signature"))
    with patch.object(billing_svc, "dodo_client", mock_dodo):
        resp = await client.post(
            "/api/v1/billing/webhook",
            content=b'{"type":"subscription.active"}',
            headers={
                "content-type": "application/json",
                "webhook-id": "test-sig-001",
                "webhook-signature": "bad",
                "webhook-timestamp": "1234567890",
            },
        )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_webhook_subscription_active(client: AsyncClient, db: AsyncSession):
    """subscription.active event sets org.subscription_status='active'."""
    user_data = await _register(client, "webhookactive@example.com")
    org = await _get_org(db, user_data["org_id"])
    org.dodo_customer_id = "cust_webhook_001"
    await db.commit()

    event = _make_sub_event("subscription.active", "sub_webhook_001", "prod_starter", "cust_webhook_001")
    mock_dodo = _make_mock_dodo_client()
    mock_dodo.webhooks.unwrap = MagicMock(return_value=event)

    with patch.object(billing_svc, "dodo_client", mock_dodo):
        resp = await client.post(
            "/api/v1/billing/webhook",
            content=b'{}',
            headers={
                "content-type": "application/json",
                "webhook-id": "test-active-001",
                "webhook-timestamp": "1234567890",
            },
        )

    assert resp.status_code == 200
    await db.refresh(org)
    assert org.subscription_status == "active"
    assert org.subscription_id == "sub_webhook_001"
    assert org.plan == "prod_starter"


@pytest.mark.asyncio
async def test_webhook_subscription_cancelled(client: AsyncClient, db: AsyncSession):
    """subscription.cancelled event sets org.subscription_status='cancelled'."""
    user_data = await _register(client, "webhookcancel@example.com")
    org = await _get_org(db, user_data["org_id"])
    org.dodo_customer_id = "cust_webhook_002"
    org.subscription_id = "sub_webhook_002"
    org.subscription_status = "active"
    await db.commit()

    event = _make_sub_event("subscription.cancelled", "sub_webhook_002", "prod_starter", "cust_webhook_002")
    mock_dodo = _make_mock_dodo_client()
    mock_dodo.webhooks.unwrap = MagicMock(return_value=event)

    with patch.object(billing_svc, "dodo_client", mock_dodo):
        resp = await client.post(
            "/api/v1/billing/webhook",
            content=b'{}',
            headers={
                "content-type": "application/json",
                "webhook-id": "test-cancel-001",
                "webhook-timestamp": "1234567890",
            },
        )

    assert resp.status_code == 200
    await db.refresh(org)
    assert org.subscription_status == "cancelled"


@pytest.mark.asyncio
async def test_webhook_subscription_on_hold(client: AsyncClient, db: AsyncSession):
    """subscription.on_hold event sets org.subscription_status='paused'."""
    user_data = await _register(client, "webhookonhold@example.com")
    org = await _get_org(db, user_data["org_id"])
    org.dodo_customer_id = "cust_webhook_003"
    org.subscription_id = "sub_webhook_003"
    org.subscription_status = "active"
    await db.commit()

    event = _make_sub_event("subscription.on_hold", "sub_webhook_003", "prod_starter", "cust_webhook_003")
    mock_dodo = _make_mock_dodo_client()
    mock_dodo.webhooks.unwrap = MagicMock(return_value=event)

    with patch.object(billing_svc, "dodo_client", mock_dodo):
        resp = await client.post(
            "/api/v1/billing/webhook",
            content=b'{}',
            headers={
                "content-type": "application/json",
                "webhook-id": "test-hold-001",
                "webhook-timestamp": "1234567890",
            },
        )

    assert resp.status_code == 200
    await db.refresh(org)
    assert org.subscription_status == "paused"


@pytest.mark.asyncio
async def test_webhook_idempotent(client: AsyncClient, db: AsyncSession):
    """Sending the same event twice should not cause errors (idempotency)."""
    user_data = await _register(client, "webhookidem@example.com")
    org = await _get_org(db, user_data["org_id"])
    org.dodo_customer_id = "cust_webhook_idem"
    org.subscription_id = "sub_webhook_idem"
    org.subscription_status = "active"
    org.plan = "prod_starter"
    await db.commit()

    # Same subscription_id + status = active → should be idempotent
    event = _make_sub_event("subscription.active", "sub_webhook_idem", "prod_starter", "cust_webhook_idem")
    mock_dodo = _make_mock_dodo_client()
    mock_dodo.webhooks.unwrap = MagicMock(return_value=event)

    with patch.object(billing_svc, "dodo_client", mock_dodo):
        resp1 = await client.post(
            "/api/v1/billing/webhook", content=b'{}',
            headers={
                "content-type": "application/json",
                "webhook-id": "test-idem-001",
                "webhook-timestamp": "1234567890",
            })
        resp2 = await client.post(
            "/api/v1/billing/webhook", content=b'{}',
            headers={
                "content-type": "application/json",
                "webhook-id": "test-idem-001",  # same id — Redis dedup
                "webhook-timestamp": "1234567890",
            })

    assert resp1.status_code == 200
    assert resp2.status_code == 200


@pytest.mark.asyncio
async def test_webhook_payment_succeeded_silently_ignored(client: AsyncClient, db: AsyncSession):
    """payment.succeeded is accepted (200) but silently ignored — one-time purchase
    handler was intentionally removed. Subscription lifecycle events are the source
    of truth for status changes."""
    user_data = await _register(client, "webhookpay@example.com")
    org = await _get_org(db, user_data["org_id"])
    org.dodo_customer_id = "cust_pay_001"
    await db.commit()

    event = _make_payment_event("sub_pay_001", "cust_pay_001")
    mock_dodo = _make_mock_dodo_client()
    mock_dodo.webhooks.unwrap = MagicMock(return_value=event)

    with patch.object(billing_svc, "dodo_client", mock_dodo):
        resp = await client.post(
            "/api/v1/billing/webhook",
            content=b'{}',
            headers={
                "content-type": "application/json",
                "webhook-id": "test-pay-001",
                "webhook-timestamp": "1234567890",
            },
        )

    assert resp.status_code == 200
    await db.refresh(org)
    # Status must NOT change — payment.succeeded is no longer handled
    assert org.subscription_status is None


# ---------------------------------------------------------------------------
# require_subscription dependency
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_require_subscription_blocks_inactive(client: AsyncClient, db: AsyncSession):
    """require_subscription should return 402 for orgs with no active subscription."""
    from fastapi import Depends
    from app.api.deps import get_current_user, require_subscription
    from app.server import app

    # Register a route that requires subscription (only for this test)
    @app.get("/test-sub-gate", tags=["test"])
    async def _test_gate(user=Depends(require_subscription)):
        return {"ok": True}

    await _register(client, "subgate@example.com")
    await _login(client, "subgate@example.com")

    resp = await client.get("/test-sub-gate")
    assert resp.status_code == 402


@pytest.mark.asyncio
async def test_require_subscription_allows_active(client: AsyncClient, db: AsyncSession):
    """require_subscription should allow access when org has active subscription."""
    from fastapi import Depends
    from app.api.deps import require_subscription
    from app.server import app

    @app.get("/test-sub-gate-active", tags=["test"])
    async def _test_gate_active(user=Depends(require_subscription)):
        return {"ok": True}

    user_data = await _register(client, "subgateactive@example.com")
    await _login(client, "subgateactive@example.com")

    org = await _get_org(db, user_data["org_id"])
    org.subscription_status = "active"
    await db.commit()

    resp = await client.get("/test-sub-gate-active")
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}


# ---------------------------------------------------------------------------
# GET /billing/portal
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_portal_requires_auth(client: AsyncClient):
    resp = await client.get("/api/v1/billing/portal")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_portal_no_customer_returns_400(client: AsyncClient, db: AsyncSession):
    """Returns 400 when the org hasn't gone through checkout yet (no dodo_customer_id)."""
    await _register(client, "portal-nocust@example.com")
    await _login(client, "portal-nocust@example.com")

    resp = await client.get("/api/v1/billing/portal")
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_portal_returns_url(client: AsyncClient, db: AsyncSession):
    """Returns a portal_url when the org has a dodo_customer_id."""
    user_data = await _register(client, "portal-ok@example.com")
    await _login(client, "portal-ok@example.com")

    org = await _get_org(db, user_data["org_id"])
    org.dodo_customer_id = "cust_portal_001"
    await db.commit()

    mock_dodo = _make_mock_dodo_client()
    from types import SimpleNamespace
    mock_dodo.customers.customer_portal.create = AsyncMock(
        return_value=SimpleNamespace(link="https://portal.dodopayments.com/session/abc123")
    )

    with patch.object(billing_svc, "dodo_client", mock_dodo):
        resp = await client.get("/api/v1/billing/portal")

    assert resp.status_code == 200
    data = resp.json()
    assert data["portal_url"] == "https://portal.dodopayments.com/session/abc123"
