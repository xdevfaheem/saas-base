"""
Shared test fixtures.

Strategy
--------
- In-memory SQLite (aiosqlite) — no external DB needed, tables created fresh
  for every test function via create_all / drop_all.
- Redis is faked with fakeredis so no real Redis process is needed.
  The fake client is patched into services.session (which imports
  redis_client at call time via the module reference) so session reads/writes
  hit the in-process fake.
- Storage (R2) is mocked at the service layer so no network calls happen.
- The ASGI app is driven through httpx.AsyncClient — same code path as prod.

Scoping
-------
All async fixtures are function-scoped (default) so each test gets a fresh
DB, fresh Redis, and a fresh HTTP client. Slightly slower than session-scoped
but gives complete isolation and avoids cross-test event-loop issues.
"""

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from fakeredis.aioredis import FakeRedis

import app.services.storage as storage_module
from app.db.session import Base, get_db
from app.server import app

# ---------------------------------------------------------------------------
# Database — fresh schema per test
# ---------------------------------------------------------------------------

TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture
async def engine():
    _engine = create_async_engine(TEST_DATABASE_URL, echo=False)
    async with _engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield _engine
    async with _engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await _engine.dispose()


@pytest_asyncio.fixture
async def db(engine):
    """Per-test async session; commits are allowed (no rollback wrapper)
    because the whole schema is dropped after each test anyway."""
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        yield session


# ---------------------------------------------------------------------------
# Redis (fake — no real Redis needed)
# ---------------------------------------------------------------------------

@pytest_asyncio.fixture(autouse=True)
async def fake_redis():
    """
    Swap every module's local redis_client binding with an in-process fake.

    Because each module does `from app.core.redis import redis_client`, each
    gets its own name binding. We patch all call sites:
      - app.core.redis          (source of truth, and health route)
      - app.services.session    (session create/read/delete)
      - app.api.routes.billing  (webhook idempotency check)
    """
    import app.core.redis as core_redis
    import app.services.session as svc_session
    import app.api.routes.billing as billing_route

    fake = FakeRedis(decode_responses=True)

    original_core = core_redis.redis_client
    original_session = svc_session.redis_client
    original_billing = billing_route.redis_client

    core_redis.redis_client = fake
    svc_session.redis_client = fake
    billing_route.redis_client = fake

    yield fake

    core_redis.redis_client = original_core
    svc_session.redis_client = original_session
    billing_route.redis_client = original_billing
    await fake.aclose()


@pytest.fixture(autouse=True)
def reset_rate_limiter():
    """Disable the slowapi rate limiter for the duration of each test.

    slowapi's in-memory storage accumulates counts across the test session, and
    the ASGI test transport doesn't provide a real ``Response`` object that
    slowapi's header-injection code expects.  Disabling the limiter is the
    canonical approach for test suites (see slowapi docs).
    """
    from app.core.limiter import limiter
    limiter.enabled = False
    # Also reset storage so counts don't accumulate if enabled is toggled
    storage = limiter._limiter.storage
    if hasattr(storage, "reset"):
        storage.reset()
    yield
    limiter.enabled = True


# ---------------------------------------------------------------------------
# Storage (mock — no R2 calls)
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def mock_storage(monkeypatch):
    """Stub out all R2 storage calls so tests never hit the network."""

    async def _upload(**_kw) -> str:
        return "fake/storage/key"

    async def _download(_key: str) -> bytes:
        return b"fake file content"

    async def _delete(_key: str) -> None:
        pass

    async def _presigned_download(_key: str, **_kw) -> str:
        return "https://fake-r2.example.com/download"

    async def _presigned_upload(_key: str, **_kw) -> str:
        return "https://fake-r2.example.com/upload"

    monkeypatch.setattr(storage_module, "upload_file", _upload)
    monkeypatch.setattr(storage_module, "download_file", _download)
    monkeypatch.setattr(storage_module, "delete_file", _delete)
    monkeypatch.setattr(storage_module, "get_presigned_download_url", _presigned_download)
    monkeypatch.setattr(storage_module, "get_presigned_upload_url", _presigned_upload)


# ---------------------------------------------------------------------------
# HTTP client
# ---------------------------------------------------------------------------

@pytest_asyncio.fixture
async def client(db):
    """AsyncClient wired to the FastAPI app with the test DB injected.
    Cookies are persisted across requests automatically by httpx."""

    async def _override_get_db():
        yield db

    app.dependency_overrides[get_db] = _override_get_db

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="https://test",  # must be https so Secure cookies are accepted
    ) as ac:
        yield ac

    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Convenience helpers
# ---------------------------------------------------------------------------

async def _register(
    client: AsyncClient,
    email: str,
    password: str = "password123",
    org: str = "testorg",
) -> dict:
    resp = await client.post("/api/v1/auth/register", json={
        "email": email,
        "password": password,
        "org_name": org,
    })
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _login(client: AsyncClient, email: str, password: str = "password123") -> None:
    """Login — httpx stores the session_id cookie automatically on the client."""
    resp = await client.post("/api/v1/auth/login", json={
        "email": email,
        "password": password,
    })
    assert resp.status_code == 200, resp.text


async def _logout(client: AsyncClient) -> None:
    resp = await client.post("/api/v1/auth/logout")
    assert resp.status_code == 204, resp.text
