# saas-base

A lean, production-ready SaaS boilerplate that works for B2C, solo business operators, and B2B teams. Built to be cloned, forked, or extended as the foundation for all my SaaS projects.

## Product shapes

Organisation is an optional add-on, users registers without one and can create or join an org later (like github), This makes my boilerplate to be applicable to three shapes:

| Shape | Flow | Billing entity |
|---|---|---|
| **B2C individual** | Register -> done. No org ever. | `User` |
| **B2C / solo-operator** | Register -> done or create org later. | `User`/`Organisation` |
| **B2B team** | Register -> create org -> `POST /org/create` → invite teammates. | `Organisation` |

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
| Package manager | uv / pnpm |
| Frontend | SvelteKit + adapter-node |

## Infrastructure

| Layer | Service |
|---|---|
| Frontend & Backend | VPS (Docker + Caddy) |
| Database | Neon (managed Postgres) |
| Cache / Sessions | Upstash (managed Redis) |
| Storage | Cloudflare R2 |
| DNS / CDN | Cloudflare |
| Domain | Cloudflare Registrar |
| Email | Resend |
| Payments | Dodo Payments |
| CI/CD | GitHub Actions |
| Error Tracking | Sentry |

## Project layout

```
saas-base/                          ← monorepo root
  openapi.json                      ← committed API schema (see backend/README.md)
  frontend/                         ← SvelteKit app (see frontend/README.md)
    Dockerfile
  backend/                          ← FastAPI app (see backend/README.md)
    app/
      api/
        routes/                     # auth, billing, file, org, user
        schemas/                    # Pydantic request/response models
        deps.py                     # reusable dependencies (auth, RBAC, subscription gate, client IP)
      core/
        config.py                   # all settings via pydantic-settings + .env
        redis.py                    # shared Redis client
        limiter.py                  # slowapi rate limiter
      db/
        models/                     # Organisation, User
        crud/                       # async CRUD helpers
        session.py                  # engine, session factory, get_db dependency
      services/
        billing.py                  # all Dodo SDK calls + webhook event processor
        email.py                    # async SMTP with console fallback
        session.py                  # Redis session create/read/delete
        storage.py                  # R2 upload/download/delete/presigned
      templates/                    # email HTML (verify, reset)
      admin.py                      # SQLAdmin setup
      server.py                     # app factory, lifespan, router registration
    scripts/
      export_schema.py              # dumps openapi.json
    tests/                          # async pytest suite
    alembic/                        # migrations
    Dockerfile
    entrypoint.sh
  docker-compose.yml
  docker-compose.dev.yml            # local infra only (postgres, redis, mailpit)
  docker-compose.override.yml.example
  Caddyfile
  .githooks/
    pre-commit                      # auto-exports openapi.json on backend/app/ changes
```

---

## Running locally

**1. Set up env files:**

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
```

**2. Install git hooks** (auto-exports `openapi.json` when backend code changes):

```bash
git config core.hooksPath .githooks
```

**3. Start infra services:**

```bash
docker compose -f docker-compose.dev.yml up
```

This spins up postgres, redis, and mailpit for local dev/test, nothing else. Services bind to localhost so uvicorn and the Vite dev server can reach them directly.

**4. Run DB migration**

```bash
uv run alembic upgrade head
```

Run this once after starting up fresh db service.

**5. Run api and frontend in separate panes**:

```bash
# backend pane (inside backend/)
uv run uvicorn app.server:app --reload

# frontend pane (inside frontend/)
pnpm run dev
```

API at `http://localhost:8000`, frontend at `http://localhost:3000`, Mailpit at `http://localhost:8025`.

See [backend/README.md](backend/README.md) for migrations, tests, and extending the API. See [frontend/README.md](frontend/README.md) for client generation and route patterns.

> **Full Docker stack** (optional, to test prod behaviour locally): `cp docker-compose.override.yml.example docker-compose.override.yml && docker compose up --build`. Runs api and web as containers alongside Caddy.

---

## Extending

Meant to be forked per project, not templated, since I want fixes and improvements made in saas-base to be pullable into projects that already spun off from it.

### Spinning off a new project

```bash
git clone git@github.com:xdevfaheem/saas-base.git project-x
cd project-x
git remote rename origin upstream
git remote add origin git@github.com:xdevfaheem/project-x.git
git push -u origin main
```

`upstream` stays pointed at saas-base, `origin` is the new project's own repo.

### Pulling a fix from upstream later

```bash
git fetch upstream
git cherry-pick <commit>   # pull in one specific fix, safest
# or
git merge upstream/main    # full sync, more likely to conflict once the project has diverged
```

### Keeping merges painless

Don't edit core files in-place when customizing a project, if auth needs to behave differently, add a new function/route instead of rewriting the existing one. Keeps the file untouched upstream-side, so future cherry-picks/merges don't conflict there.

Should tag releases on saas-base (`v0.1`, `v0.2`, ...) so it'd clear what changed between syncs.

---

## Deployment

Hybrid, not pure self-host or pure managed. This keeps the VPS stateless, if it dies, just `docker-compose up` on a fresh box and be back; no data lost because no data lived there. [Neon](https://neon.com/) handles Postgres backups, PITR, and failover. [Upstash](https://upstash.com/) handles Redis.
Also I explored, serverless options as well, but its charge hella lot for what it provides, like 1-core-shared-cpu-512MB cost around $5 in fly.io, an typical VPS is way better at price to performance ratio. So for the actual app container, a VPS beats PaaS pricing hands down. Good breakdown [here](https://servercompass.app/blog/flyio-pricing-breakdown-vs-vps)  

Full control, predictable cost (~$5–10/mo flat), easy to add more projects later. 

### VPS setup (one-time)

```bash
curl -fsSL https://get.docker.com | sh
echo "your-public-key" >> ~/.ssh/authorized_keys
```

### First deploy

```bash
# on the VPS
git clone git@github.com:xdevfaheem/saas-base.git /opt/saas-base
cd /opt/saas-base

cp backend/.env.example backend/.env && vim backend/.env   # DATABASE_URI, REDIS_URL, SECRET_KEY, etc.
cp frontend/.env.example frontend/.env && vim frontend/.env # VITE_API_URL=https://api.yourdomain.com
vim Caddyfile                                              # replace placeholder domains

docker compose up -d --build
```

Point DNS — A records: `yourdomain.com` and `api.yourdomain.com` → VPS IP. Caddy provisions SSL automatically on first request.

### CI/CD

Two separate workflows, each path-filtered to its own service:

- `deploy-api.yml` — triggers on `backend/**` changes
- `deploy-web.yml` — triggers on `frontend/**` or `openapi.json` changes

```
git push → Actions SSHes VPS → git pull → docker compose up -d --build --no-deps <service>
```

If changes were in backend schema and frontend code in the same push, both fire independently, that should be fine, since web's build reads from the committed `openapi.json`, not the live API. ~30s downtime during each build. Switch to a registry-based flow when zero-downtime matters.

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
2. Copy the **pooled** connection string, should use the pooler hostname (`ep-xxxx-pooler.region.aws.neon.tech`), not the direct one. With multiple Gunicorn workers each holding an async pool, we'll exhaust Neon's connection limit fast on the direct endpoint.
3. Paste into `backend/.env` as `DATABASE_URI=postgresql+asyncpg://...?sslmode=require`

The `main` branch is production. Create a `dev` branch in Neon for local previews — it's a copy-on-write clone, costs nothing until you diverge significantly.

**Upstash (Redis)**

1. Create a database at [upstash.com](https://console.upstash.com/redis)
2. Copy the `rediss://` connection string (TLS endpoint)
3. Paste into `backend/.env` as `REDIS_URL=rediss://...`

**Resend (Email)**

1. Sign up at [resend.com](https://resend.com) and verify your domain
2. In `backend/.env`: `SMTP_HOST=smtp.resend.com`, `SMTP_PORT=465`, `SMTP_USER=resend`, `SMTP_PASSWORD=<API key>`

### Adding a second project to the same VPS

Move Caddy from Docker to the host:

```bash
apt install caddy
```

Caddy runs as a systemd service, global config at `/etc/caddy/Caddyfile`. Remove the `caddy` service from each project's `docker-compose.yml`, expose the api port directly, and route by domain in the host Caddyfile:

```
api.project-a.com { reverse_proxy localhost:8001 }
api.project-b.com { reverse_proxy localhost:8002 }
```

```bash
systemctl reload caddy
```

Each project is fully isolated — separate containers, separate managed DB and Redis.

### The .env files

| File | Purpose |
|---|---|
| `backend/.env` | All api config: `DATABASE_URI`, `REDIS_URL`, `SECRET_KEY`, `DODO_API_KEY`, SMTP, R2, etc. |
| `frontend/.env` | `VITE_API_URL` - vite loads this in vite dev/build, it taken as runtime var in dev, and VITE_* vars is bundled in prod|

In local dev, `DATABASE_URI` and `REDIS_URL` point at the `docker-compose.dev.yml` services (`localhost:5432`, `localhost:6379`). In prod they're your Neon/Upstash URLs.
