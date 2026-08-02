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
Organisation is optional, users register without one. They can create one later via `/org/create`, which auto-enrolls them as admin. Inviting teammates is then available via the standard invite flow.

- `POST /org/create` — create a new org; caller becomes admin. If a personal subscription exists it's transferred to the org automatically.
- `GET /org` — current user's org details (400 if no org).
- `POST /org/invite` — admin invites a new member (HMAC-signed token, role baked in). 72h expiry.
- `POST /auth/accept-invitation` — invitee sets password via token link; account created pre-verified.

**Member invitations**: admins invite new members via a stateless HMAC-signed token (same pattern as email verify/reset). Role (`admin` or `member`) is baked into the signed payload so it can't be tampered with client-side.

### Billing (Dodo Payments)
Full subscription lifecycle implemented, aligned with Dodo's official [docs](https://docs.dodopayments.com/developer-resources/sdks/python#python) and [integration guide](https://docs.dodopayments.com/developer-resources/integration-guide).

Billing is tracked in a dedicated `Subscription` table that can be owned by either a `User` (B2C) or an `Organisation` (B2B). The billing service and routes are agnostic to which entity owns the subscription — `get_for_user()` resolves the right row transparently.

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

**B2C individual billing (no org):** the `Subscription` table already supports `user_id` ownership out of the box. Users who never create an org get a personal subscription row. No code changes needed — `get_for_user()` resolves it automatically.

**Swap the payments processor:** routes never import `dodopayments` directly — all SDK calls are isolated in `app/services/billing.py`. Swap the service, nothing else changes.
