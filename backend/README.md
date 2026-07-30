# Backend

FastAPI backend for saas-base. Auth, billing, file storage, and admin, all the plumbing a Micro SaaS needs.

## Features

### Auth
Session-based auth using Redis + signed cookies (`itsdangerous`). No JWTs, sessions are server-side, revocable on logout, and have both an idle timeout and an absolute max_age cap.

- Register, login, logout
- Email verification (token sent on signup, link expires in 24h)
- Password reset (email link -> frontend form -> API endpoint)
- Role-based access (RBAC): `admin` / `member` per organisation
- Rate limiting on auth endpoints
- Real client IP extracted from `X-Forwarded-For` via `get_client_ip` dependency (Caddy-safe)

### Organisations
Every user belongs to an organisation. The org is the billing entity (B2B scope). If the project scope is B2C, just move the billing columns to the user table — that's it.

**Member invitations**: admins invite new members via a stateless HMAC-signed token (same pattern as email verify/reset). Role (`admin` or `member`) is baked into the signed payload so it can't be tampered with client-side.

- `POST /org/invitations` — admin sends invite to an email address with a specified role (default `member`). Fires invite email async, 202 response. Returns 409 if the email is already registered.
- `POST /auth/accept-invitation` — invitee sets their password via the token link. Account is created pre-verified (they clicked an emailed link) in the correct org with the embedded role. Token expires in 72h (configurable via `INVITE_EXPIRE_HOURS`).

### Billing (Dodo Payments)
Full subscription lifecycle implemented, aligned with Dodo's official [docs](https://docs.dodopayments.com/developer-resources/sdks/python#python) and [integration guide](https://docs.dodopayments.com/developer-resources/integration-guide).

- `POST /billing/checkout` — creates a hosted checkout session (admin only). Passes `customer.email` + `customer.name` directly; Dodo auto-creates the customer.
- `GET /billing/portal` — short-lived customer portal URL (self-serve: update card, view invoices, cancel)
- `POST /billing/cancel` — immediate cancellation via API (admin only)
- `GET /billing/subscription` — current subscription state for the org
- `POST /billing/webhook` — Dodo webhook receiver. Signature-verified, Redis-deduplicated (claim/release pattern so crashes don't permanently block retries), and protected against out-of-order delivery via `last_billing_event_at`

Webhook events handled: `subscription.active`, `subscription.renewed`, `subscription.on_hold`, `subscription.cancelled`, `subscription.expired`, `subscription.failed`, `subscription.updated`, `payment.succeeded` (logged, not acted on — subscriptions events are the source of truth).

Trials supported, just should set `TRIAL_PERIOD_DAYS` in env and it's applied to every new checkout automatically.

### File Storage (Cloudflare R2)
Upload, download, delete, and presigned URL generation backed by R2. Org-scoped keys (`files/{owner_id}/{file_id}/{filename}`). File type validation via `python-magic` (reads actual bytes, not just extension).

- `POST /files/upload`
- `GET /files`
- `GET /files/{file_id}`
- `GET /files/{file_id}/download` — redirects to presigned R2 URL
- `DELETE /files/{file_id}`

### Admin UI
SQLAdmin mounted at `/admin`. Protected by `ADMIN_USERNAME` / `ADMIN_PASSWORD` from env.

---

## Dev

Run from the `backend/` directory against the local infra services (`docker compose -f docker-compose.dev.yml up` from repo root):

```bash
uv run uvicorn app.server:app --reload
```

API at `http://localhost:8000`, Swagger UI at `http://localhost:8000/v1/docs`.

---

## Migrations

Alembic runs `upgrade head` automatically on api startup (via `entrypoint.sh`), so the database is always in sync when the server comes up — locally and in prod.

If any changes in DB models, generate a new revision:

```bash
uv run alembic revision --autogenerate -m "describe the change"
```

Review the generated file in `alembic/versions/` before committing. autogenerate is good but not perfect (misses things like renamed columns or custom constraints). Then apply it:

```bash
uv run alembic upgrade head
```

---

## Schema export

Whenever the Pydantic model or route signature changes, re-export `openapi.json` so the frontend client stays in sync. The pre-commit hook does this automatically when `backend/app/` files are staged, but can also be done manually:

```bash
PYTHONPATH=. uv run --env-file .env python scripts/export_schema.py
```

Then commit the updated `openapi.json`. The frontend client regenerates from it on the next `pnpm run dev` or `pnpm run build`.

---

## Tests

```bash
uv run pytest
```

No external services needed — Redis is faked with `fakeredis`, database uses in-memory SQLite, storage and email are mocked.

---

## Extending

**Add a new email:**
Each template uses `{{key}}` placeholders replaced by a simple `str.replace` loop. Add a new HTML file to `app/templates/email/` and a `send_<name>()` function in `app/services/email.py`.

**Add a subscription-gated route:**
```python
from app.api.deps import require_subscription

@router.get("/feature")
async def my_feature(user = Depends(require_subscription)):
    ...
```

**Add a new webhook event:**
```python
# in app/services/billing.py — process_billing_event()
case "refund.succeeded":
    await _handle_refund(db, data, event_ts)
```

**Switch to B2C billing:** move the billing columns from `Organisation` to `User`. The service layer doesn't care which model they're on.

**Swap the payments processor:** routes never import `dodopayments` directly — all SDK calls are isolated in `app/services/billing.py`. Swap the service, nothing else changes.
