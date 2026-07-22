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
| Frontend | SvelteKit + adapter-static |

## Infrastructure

| Layer | Service |
|---|---|
| Compute | VPS (Docker + Caddy) |
| Database | Neon (managed Postgres) |
| Cache / Sessions | Upstash (managed Redis) |
| Storage | Cloudflare R2 |
| Frontend | Cloudflare Pages |
| DNS / CDN | Cloudflare |
| Domain | Cloudflare Registrar |
| Email | Resend |
| Payments | Dodo Payments |
| CI/CD | GitHub Actions |
| Error Tracking | Sentry |

## Project layout

```
saas-base/                          ← monorepo root
  frontend/                         ← SvelteKit app (see frontend/README.md)
  backend/                          ← API (see backend/README.md)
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
    tests/                          # async pytest suite, 65 tests
    alembic/                        # migrations
    Dockerfile
    entrypoint.sh
  docker-compose.yml
  docker-compose.override.yml.example   # commit-safe reference for local services
  Caddyfile
```

---

## Running locally

Local dev runs the same stack as prod (postgres + redis), via `docker-compose.override.yml`. Migrations, session behaviour, and query edge cases all work the same locally as they do in production.

**1. Set up env files:**

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend.env
cp docker-compose.override.yml.example docker-compose.override.yml
```

**2. Build and start:**

```bash
docker compose up --build
```

Compose auto-merges the override, which spins up Postgres, Redis, and Mailpit alongside the api. The api is also exposed directly on `http://localhost:8000` (alongside Caddy) and docs are at `http://localhost:8000/docs`.

Migrations run automatically on startup. After the first build, `docker compose up` is enough.

**Email**

[Mailpit](https://mailpit.axllent.org/) is included in the override. It captures all outgoing emails and provides a web UI at `http://localhost:8025`. No SMTP config needed locally.

---

## Deployment

Hybrid, not pure self-host or pure managed. This keeps the VPS stateless, if it dies, just `docker-compose up` on a fresh box and be back; no data lost because no data lived there. [Neon](https://neon.com/) handles Postgres backups, PITR, and failover. [Upstash](https://upstash.com/) handles Redis.
Also I explored, serverless options as well, but its charge hella lot for what it provides, like 1-core-shared-cpu-512MB cost around $5 in fly.io, an typical VPS is way better at price to performance ratio. So for the actual app container, a VPS beats PaaS pricing hands down. Good breakdown [here](https://servercompass.app/blog/flyio-pricing-breakdown-vs-vps)  

Full control, predictable cost (~$5–10/mo flat), easy to add more projects later.

### VPS setup (one-time)

Install Docker:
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
git clone git@github.com:xdevfaheem/saas-base.git /opt/saas-base
cd /opt/saas-base

cp backend/.env.example backend/.env && vim backend/.env   # fill in DATABASE_URI, REDIS_URL, SECRET_KEY, etc.
cp frontend/.env.example frontend.env && vim frontend/.env # fill in VITE_API_URL, etc
vim Caddyfile                                              # replace :80 with your domain for SSL

docker compose up -d --build
```

Point DNS — A record: `api.your-domain.com` → VPS IP. Caddy provisions SSL automatically on first request.

### CI/CD

Every push to `main` that touches `backend/`: GitHub Actions SSHes into the VPS, pulls latest, and rebuilds the api container.

```
git push → Actions SSHes VPS → git pull → docker compose up --build --no-deps api
```

~30s downtime during the build. Fine for early stage — switch to a registry-based flow (build in CI, pull on VPS) when zero-downtime actually matters.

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
2. Copy the **pooled** connection string — Connection Details → toggle "Connection pooling". Should use the pooler hostname (`ep-xxxx-pooler.region.aws.neon.tech`), not the direct one. With multiple Gunicorn workers each holding an async pool, we'll exhaust Neon's connection limit fast on the direct endpoint.
3. Paste into `backend/.env` as `DATABASE_URI=postgresql+asyncpg://...?sslmode=require`

The `main` branch is production. Create a `dev` branch in Neon for previews — it's a full copy-on-write clone, costs nothing until you diverge significantly.

**Upstash (Redis)**

1. Create a database at [upstash.com](https://console.upstash.com/redis)
2. Copy the `rediss://` connection string (TLS endpoint)
3. Paste into `backend/.env` as `REDIS_URL=rediss://...`

Upstash's free tier covers 10k commands/day, which is plenty for sessions and webhook dedup until you're generating real traffic.

**Resend (Email)**

1. Sign up at [resend.com](https://resend.com) and verify your domain
2. In `backend/.env`: `SMTP_HOST=smtp.resend.com`, `SMTP_PORT=465`, `SMTP_USER=resend`, `SMTP_PASSWORD=<API key>`

**Will add more if/as needed**

### Frontend — Cloudflare Pages

1. Cloudflare Pages -> New project -> connect GitHub repo
2. Set **Root directory** to `frontend`
3. Build command + output directory (e.g. `npm run build` / `build` for adapter-static)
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

Each project is fully isolated — separate api container, managed Neon DB and Upstash Redis (per-project).

### The .env files

| File | Purpose |
|---|---|
| `backend/.env` | All api config: `DATABASE_URI`, `REDIS_URL`, `SECRET_KEY`, `DODO_API_KEY`, SMTP, R2, etc. |
| `frontend/.env` | All frontend config: `VITE_API_URL` |

In local dev, `DATABASE_URI` and `REDIS_URL` are injected by the compose override (overriding whatever's in `backend/.env`). In prod, they're read directly from `backend/.env`.
