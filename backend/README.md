# Backend

FastAPI backend for saas-base. Auth, billing, file storage, and admin, all the plumbing a B2B SaaS/Micro SaaS needs.

## Features

### Auth
Session-based auth using Redis + signed cookies (`itsdangerous`). No JWTs, sessions are server-side, revocable on logout, and have both an idle timeout and an absolute max_age cap.

- Register, login, logout
- Email verification (token sent on signup, link expires in 24h)
- Password reset (email link -> frontend form -> API endpoint)
- Role-based access (RBAC): `admin` / `member` per organisation
- Rate limiting on auth endpoints

### Organisations
Every user belongs to an organisation. The org is the billing entity (B2B scope). If the project scope is B2C, just move the billing columns to the user table — that's it.

### Billing (Dodo Payments)
Full subscription lifecycle implemented, aligned with Dodo's official [docs](https://docs.dodopayments.com/developer-resources/sdks/python#python) and [integration guide](https://docs.dodopayments.com/developer-resources/integration-guide).

- `POST /billing/checkout` — creates a hosted checkout session (admin only). Passes `customer.email` + `customer.name` directly; Dodo auto-creates the customer.
- `GET /billing/portal` — short-lived customer portal URL (self-serve: update card, view invoices, cancel)
- `POST /billing/cancel` — immediate cancellation via API (admin only)
- `GET /billing/subscription` — current subscription state for the org
- `POST /billing/webhook` — Dodo webhook receiver. Signature-verified, Redis-deduplicated (claim/release pattern so crashes don't permanently block retries), and protected against out-of-order delivery via `last_billing_event_at`

Webhook events handled: `subscription.active`, `subscription.renewed`, `subscription.on_hold`, `subscription.cancelled`, `subscription.expired`, `subscription.failed`, `subscription.updated`, `payment.succeeded` (logged, not acted on. subscriptions events are the source of truth).

Trials supported, just should set `TRIAL_PERIOD_DAYS` in env and it's applied to every new checkout automatically.

### File Storage (Cloudflare R2)
Upload, download, delete, and presigned URL generation backed by R2. Org-scoped keys. File type validation via `python-magic`.

- `POST /files/upload`
- `GET /files/{key}/download`
- `DELETE /files/{key}`
- `GET /files/{key}/presigned-download`
- `POST /files/presigned-upload`

### Admin UI
SQLAdmin mounted at `/admin`. Protected by `ADMIN_USERNAME` / `ADMIN_PASSWORD` from env.

---

## Running tests

```bash
cd backend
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
