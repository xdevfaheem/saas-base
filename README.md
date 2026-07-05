# saas-base

A lean, production-ready B2B SaaS backend boilerplate. Built to be cloned, forked, or extended as the foundation for my SaaS projects, without dragging in unnecessary abstractions.

## Stack

| Concern | Choice |
|---|---|
| Framework | FastAPI (Python 3.14) |
| Database | PostgreSQL (prod) / SQLite (dev) via SQLAlchemy async |
| Migrations | Alembic |
| Sessions | Redis (cookie-based, no JWT) |
| Storage | Cloudflare R2 (S3-compatible via aiobotocore) |
| Payments | Dodo Payments |
| Email | async SMTP via aiosmtplib |
| Admin UI | SQLAdmin |
| Rate limiting | slowapi |
| Passwords | argon2 via pwdlib |
| Package manager | uv |

## Features

### Auth
Session-based auth using Redis + signed cookies (`itsdangerous`). No JWTs, sessions are server-side, revocable on logout, and have both an idle timeout and an absolute max_age cap.

- Register, login, logout
- Email verification (token sent on signup, link expires in 24h)
- Password reset (email link → frontend form → API endpoint)
- Role-based access (RBAC): `admin` / `member` per organisation
- Rate limiting on auth endpoints

### Organisations
Every user belongs to an organisation. The org is the billing entity (B2B scope). If the project scope is B2C, just move the billing columns to the user table — that's it.

### Billing (Dodo Payments)
Full subscription lifecycle, aligned with Dodo's official integration guide.

- `POST /billing/checkout` — creates a hosted checkout session (admin only). Passes `customer.email` + `customer.name` directly; Dodo auto-creates the customer.
- `GET /billing/portal` — short-lived customer portal URL (self-serve: update card, view invoices, cancel)
- `POST /billing/cancel` — immediate cancellation via API (admin only)
- `GET /billing/subscription` — current subscription state for the org
- `POST /billing/webhook` — Dodo webhook receiver. Signature-verified, Redis-deduplicated (claim/release pattern so crashes don't permanently block retries), and protected against out-of-order delivery via `last_billing_event_at`

Webhook events handled: `subscription.active`, `subscription.renewed`, `subscription.on_hold`, `subscription.cancelled`, `subscription.expired`, `subscription.failed`, `subscription.updated`, `payment.succeeded` (logged, not acted on — subscriptions are the source of truth).

Trials supported — set `TRIAL_PERIOD_DAYS` in env and it's applied to every new checkout automatically.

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

## Project layout

```
my-project/                     ← monorepo root
  backend/                      ← this repo
    app/
      api/
        routes/                 # auth, billing, file, org, user
        schemas/                # Pydantic request/response models
        deps.py                 # reusable dependencies (auth, RBAC, subscription gate)
      core/
        config.py               # all settings via pydantic-settings + .env
        redis.py                # shared Redis client
        limiter.py              # slowapi rate limiter
      db/
        models/                 # Organisation, User
        crud/                   # async CRUD helpers
        session.py              # engine, session factory, get_db dependency
      services/
        billing.py              # all Dodo SDK calls + webhook event processor
        email.py                # async SMTP with console fallback
        session.py              # Redis session create/read/delete
        storage.py              # R2 upload/download/delete/presigned
      templates/                # email HTML (verify, reset)
      admin.py                  # SQLAdmin setup
      server.py                 # app factory, lifespan, router registration
    tests/                      # async pytest suite, 65 tests
    alembic/                    # migrations
    Dockerfile
    entrypoint.sh
  frontend/
  docker-compose.yml
  docker-compose.override.yml   # local overrides (e.g. mailpit)
  Caddyfile
  .env                          # compose-level vars (POSTGRES_*)
  .env.example
```

---

## Running locally

Same stack as prod — api, postgres, redis, caddy — all in Docker.

**1. Set up env files:**

```bash
cp .env.example .env                  # add POSTGRES_PASSWORD
cp backend/.env.example backend/.env  # add APP_NAME, SECRET_KEY, ADMIN_*
```

`DATABASE_URI` and `REDIS_URL` are injected by compose, no need to set them in `backend/.env`.

**2. Build and start:**

```bash
docker compose up --build
```

API at `http://localhost` — docs at `http://localhost/docs`.

Migrations run automatically on startup. After first build, `docker compose up` is enough.

**Email (optional)**

Email defaults to a no-op in local (logs a warning if SMTP is unreachable). To actually see emails,
We can use [MailPit](https://mailpit.axllent.org/) service, provides web interface to view & test captured emails.
To enable, just should add a `docker-compose.override.yml`:

```yaml
services:
  api:
    environment:
      SMTP_HOST: mailpit
      SMTP_PORT: 1025

  mailpit:
    image: axllent/mailpit
    restart: unless-stopped
    ports:
      - "8025:8025"
      - "1025:1025"
```

Docker Compose auto-merges override files on `up`. Mailpit UI at `http://localhost:8025`.

---

## Running tests

```bash
cd backend
uv run pytest
```

No external services needed — Redis is faked with `fakeredis`, database uses in-memory SQLite, storage and email are mocked.

---

## Deployment

**Hosting options:**
- VPS — Hetzner, Digital Ocean, Vultr, etc.
- Self-host PaaS — Coolify, Dokploy, etc.
- Serverless — Fly.io, GCP Cloud Run, Railway, Render, etc.

I'm going with VPS. Full control, predictable cost (~$5-10/mo flat), self-hostable services (Redis, Postgres) on the same box with zero egress, and easy to add more projects later, and more importantly opinionated by/for indie devs.

### What goes where

| Layer | Service | Where |
|---|---|---|
| Backend API | FastAPI + Gunicorn + Uvicorn workers | VPS (Docker) |
| Database | PostgreSQL | VPS (Docker) |
| Cache / Sessions | Redis | VPS (Docker) |
| Reverse proxy / SSL | Caddy | VPS (Docker, would be move to host when running multiple projects) |
| Frontend | SPA / SSG | Cloudflare Pages |
| File storage | Cloudflare R2 | Cloudflare |

### VPS setup (one-time)

Just install Docker:
```bash
curl -fsSL https://get.docker.com | sh
```

Add your SSH public key (or set it when provisioning the VPS):
```bash
echo "your-public-key" >> ~/.ssh/authorized_keys
```

### First deploy

```bash
# on the VPS
git clone git@github.com:you/my-project.git /opt/my-project
cd /opt/my-project

cp .env.example .env && vim .env
cp backend/.env.example backend/.env && vim backend/.env
vim Caddyfile   # replace :80 with your domain for SSL

docker compose up -d --build
```

Point DNS — A record: `your-domain.com` → VPS IP. SSL provisions automatically on first request.

### CI/CD

Every push to `main` that touches `backend/`: GitHub Actions SSHes into the VPS, pulls latest, and rebuilds the api container.

```
git push → Actions SSHes VPS → git pull → docker compose up --build --no-deps api
```

~30s downtime during the build. Fine for early stage — switch to a registry-based flow (build in CI, pull on VPS) when it actually matters.

**Required GitHub Secrets** (Settings → Secrets → Actions):

| Secret | Value |
|---|---|
| `VPS_HOST` | VPS IP |
| `VPS_USER` | SSH user (e.g. `root`) |
| `VPS_SSH_KEY` | Private SSH key |

Also set a **Repository Variable**: `VPS_READY = true` to activate deployments (prevents the workflow from failing before the VPS is set up).

### Frontend — Cloudflare Pages

1. Cloudflare Pages → New project → connect GitHub repo
2. Set **Root directory** to `frontend`
3. Build command + output directory (e.g. `npm run build` / `dist`)
4. Add env var: `VITE_API_URL=https://your-domain.com`
5. Connect custom domain

Every push auto-deploys. No workflow needed.

> Works for static output — SvelteKit static adapter, Next.js `output: 'export'`, Astro, Vite SPAs. If you need SSR later, add a Node service to compose and point Caddy at it.

### Adding a second project to the same VPS

Move Caddy from Docker to the host first:

```bash
apt install caddy
```

Caddy runs as a systemd service, global config at `/etc/caddy/Caddyfile`. Remove the `caddy` service from each project's `docker-compose.yml`, add `ports: "800X:8000"` back to the api service, and route by domain in the host Caddyfile:

```
api.project-a.com { reverse_proxy localhost:8001 }
api.project-b.com { reverse_proxy localhost:8002 }
```

```bash
systemctl reload caddy
```

Each project is fully isolated — separate Postgres, Redis, containers.

### The .env files

| File | Purpose |
|---|---|
| `.env` (root) | Compose-level: `POSTGRES_*` |
| `backend/.env` | App-level: `SECRET_KEY`, `DODO_API_KEY`, SMTP, R2, etc. |

In production, `DATABASE_URI` and `REDIS_URL` are constructed by compose from root `.env` and injected into the api container — `backend/.env` only needs them for local dev (defaults to SQLite + local Redis).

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
