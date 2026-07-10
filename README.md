# saas-base

A lean, production-ready B2B SaaS backend boilerplate. Built to be cloned, forked, or extended as the foundation for my SaaS projects, without dragging in unnecessary abstractions.

## Stack

| Concern | Choice |
|---|---|
| Framework | FastAPI (Python 3.14) |
| Database | PostgreSQL via SQLAlchemy async |
| Migrations | Alembic |
| Sessions | Redis (cookie-based, no JWT) |
| Storage | Cloudflare R2 (S3-compatible via aiobotocore) |
| Payments | Dodo Payments |
| Email | async SMTP via aiosmtplib |
| Admin UI | SQLAdmin |
| Rate limiting | slowapi |
| Passwords | argon2 via pwdlib |
| Package manager | uv |

## Infrastructure

| Layer | Service |
|---|---|
| Compute | VPS (Docker + Caddy) |
| Database | Neon (managed Postgres) |
| Cache / Sessions | Upstash (managed Redis) |
| Storage | Cloudflare R2 |
| Frontend | Cloudflare Pages |
| DNS / CDN | Cloudflare |
| Domain | Cloudflare Registrar
| Email | Resend |
| Payments | Dodo Payments |
| CI/CD | GitHub Actions |
| Error Tracking | Sentry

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
  docker-compose.override.yml.example  # commit-safe reference for local services
  Caddyfile
```

---

## Running locally

Local dev runs the same stack as prod (postgres + redis), via `docker-compose.override.yml`. Means, migrations, session behaviour, and query edge cases all work the same locally as they do in production.

**1. Set up env files:**

```bash
cp backend/.env.example backend/.env
cp docker-compose.override.yml.example docker-compose.override.yml
```

**2. Build and start:**

```bash
docker compose up --build
```

Compose auto-merges the override, which spins up Postgres, Redis, and Mailpit alongside the api. The api is exposed directly on `http://localhost:8000` (bypassing Caddy) and docs are at `http://localhost:8000/docs`.

Migrations run automatically on startup. After the first build, `docker compose up` is enough.

**Email**

[Mailpit](https://mailpit.axllent.org/) is included in the override, it captures all outgoing emails and provides a web UI at `http://localhost:8025`. No SMTP config needed locally.

---

## Running tests

```bash
cd backend
uv run pytest
```

No external services needed — Redis is faked with `fakeredis`, database uses in-memory SQLite, storage and email are mocked.

---

## Deployment

Hybrid, not pure self-host or pure managed. This would make VPS stateless. If it dies, just docker-compose up on a fresh box and be back, more importantly, no data lost because no data lived there. If I self-host Postgres means, we'd own backups, PITR, and failover, which on getting wrong, corrupts the whole business. [Neon](https://neon.com/) handles all of it. Same story with Redis persistence config, [Upstash](https://upstash.com/) just works and is great. Also I explored, serverless options, but its charge hella lot for what it provides, like 1-core-shared-cpu-512MB cost around $5 in fly.io, an VPS is way better at price to performance ratio. So for the actual app container, though, a VPS beats PaaS pricing hands down, Good breakdown [here](https://servercompass.app/blog/flyio-pricing-breakdown-vs-vps) 

I'm going with VPS. full control, predictable cost (~$5-10/mo flat), and easy to add more projects later, and more importantly opinionated by/for indie devs, so compute stays on a cheap VPS, data on managed services, where reliability is crucial.


### VPS setup (one-time)

Just install Docker:
```bash
curl -fsSL https://get.docker.com | sh
```

Add your SSH public key (or set it when provisioning):
```bash
echo "your-public-key" >> ~/.ssh/authorized_keys
```

### First deploy

```bash
# on the VPS
git clone git@github.com:you/my-project.git /opt/my-project
cd /opt/my-project

cp backend/.env.example backend/.env && vim backend/.env   # fill in DATABASE_URI, REDIS_URL, SECRET_KEY, etc.
vim Caddyfile                                              # replace :80 with your domain for SSL

docker compose up -d --build
```

Point DNS — A record: `api.your-domain.com` → VPS IP. Caddy provisions SSL automatically on first request.

### CI/CD

Every push to `main` that touches `backend/`: GitHub Actions SSHes into the VPS, pulls latest, and rebuilds the api container.

```
git push → Actions SSHes VPS → git pull → docker compose up --build --no-deps api
```

~30s downtime during the build. Fine for early stage, switch to a registry-based flow (build in CI, pull on VPS) when zero-downtime actually matters.

**Required GitHub Secrets** (Settings → Secrets → Actions):

| Secret | Value |
|---|---|
| `VPS_HOST` | VPS IP |
| `VPS_USER` | SSH user (e.g. `root`) |
| `VPS_SSH_KEY` | Private SSH key |

Also set a **Repository Variable**: `VPS_READY = true` to activate deployments (prevents the workflow from failing before the VPS is set up).

### Managed services

**Neon (Postgres)**

1. Create a project at [neon.tech](https://neon.tech)
2. Copy the **pooled** connection string from the dashboard, Connection Details → toggle "Connection pooling". The hostname changes from `ep-xxxx.region.aws.neon.tech` to `ep-xxxx-pooler.region.aws.neon.tech`. Should use this one, not the direct connection. With multiple Gunicorn workers each holding an async pool, will exhaust Neon's connection limit fast on the direct endpoint.
3. Paste into `backend/.env` as `DATABASE_URI=postgresql+asyncpg://...?sslmode=require`

The `main` branch is production. Create a `dev` branch in Neon for previews, it's a full copy-on-write clone, costs nothing until we diverge significantly.

**Upstash (Redis)**

1. Create a database at [upstash.com](https://console.upstash.com/redis)
2. Copy the `rediss://` connection string (TLS endpoint)
3. Paste into `backend/.env` as `REDIS_URL=rediss://...`

Upstash's free tier covers 10k commands/day, which is plenty for sessions and webhook dedup until we're generating real traffic.

**Resend (Email)**

1. Sign up at [resend.com](https://resend.com) and verify your domain
2. In `backend/.env`: `SMTP_HOST=smtp.resend.com`, `SMTP_PORT=465`, `SMTP_USER=resend`, `SMTP_PASSWORD=<our API key>`

**Will add more if/as needed**

### Frontend — Cloudflare Pages

1. Cloudflare Pages -> New project -> connect GitHub repo
2. Set **Root directory** to `frontend`
3. Build command + output directory (e.g. `npm run build` / `.svelte-kit/output/client` for static adapter, or as-per adapter)
4. Add env var: `VITE_API_URL=https://api.your-domain.com`
5. Connect custom domain

Every push auto-deploys. No workflow needed.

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

Each project is fully isolated — separate api container, managed Neon DB and Upstash redis (per-project).

### The .env files

All the backend related environment variables, lives in `backend/.env`, The api container loads it directly via `env_file: ./backend/.env` in compose. Should be the same for frontend, clean seperation of concern (SoC ).

| File | Purpose |
|---|---|
| `backend/.env` | All api app config: `DATABASE_URI`, `REDIS_URL`, `SECRET_KEY`, `DODO_API_KEY`, SMTP, R2, etc. |
| `frontend/.env` | All frontend config: `VITE_API_URL`

In local dev, `DATABASE_URI` and `REDIS_URL` are injected by the compose override (so they override whatever's in `backend/.env`). In prod, they're read directly from `backend/.env`.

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
