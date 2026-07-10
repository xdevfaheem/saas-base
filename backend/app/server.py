import time
from contextlib import asynccontextmanager

import sentry_sdk
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.requests import Request
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute, APIRouter
from loguru import logger
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app import admin
from app.api.routes.auth import router as auth_router
from app.api.routes.billing import router as billing_router
from app.api.routes.file import router as file_router
from app.api.routes.org import router as org_router
from app.api.routes.user import router as user_router
from app.core import logging
from app.core.config import settings
from app.core.limiter import limiter
from app.core.redis import redis_client
from app.db.session import get_db

# error, stack trace, performance tracking (optional tho)
if settings.SENTRY_DSN:
    sentry_sdk.init(
        dsn=settings.SENTRY_DSN,
        environment=settings.ENVIRONMENT,
        traces_sample_rate=0.2,  # capture 20% of transactions for performance monitoring
        send_default_pii=False,  # don't send IPs, cookies, auth headers
        release=settings.API_VERSION,
    )


@asynccontextmanager
async def app_lifespan(app: FastAPI):

    app.state.started_at = time.time()
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    logging.setup()
    admin.setup(app)
    await redis_client.ping()

    logger.info("API server started.")

    yield

    # close redis connection pool
    await redis_client.aclose()

    logger.info("API server stopped.")


def custom_generate_unique_id(route: APIRoute) -> str:
    return f"{route.tags}-{route.name}"


app = FastAPI(
    title=settings.APP_NAME,
    summary=settings.API_SUMMARY,
    version=settings.API_VERSION,
    debug=(not settings.is_production),
    generate_unique_id_function=custom_generate_unique_id,
    lifespan=app_lifespan,
    openapi_url=None
    if settings.is_production  # disable openapi, swagger, redoc on prod
    else f"{settings.API_PREFIX}/openapi.json",
    openapi_tags=[
        {
            "name": "Authentication",
            "description": "Endpoints for authentication operations.",
        },
        {
            "name": "Users",
            "description": "Endpoints for user management.",
        },
        {
            "name": "Organisation",
            "description": "Endpoints for organisation management.",
        },
        {
            "name": "Files",
            "description": "Endpoints for file management.",
        },
        {
            "name": "Billing",
            "description": "Endpoints for subscription billing operations",
        },
    ],
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_URL],
    allow_credentials=True,  # since cookie are send as creds
    allow_methods=["*"],
    allow_headers=["*"],
)

api = APIRouter(prefix=settings.API_PREFIX)

api.include_router(auth_router)
api.include_router(user_router)
api.include_router(org_router)
api.include_router(file_router)
api.include_router(billing_router)

# mount all routes into app
app.include_router(api)


@app.get("/")
async def home():
    return {"message": f"Hello from {settings.APP_NAME} API Server !"}


@app.get(
    "/uptime",
    summary="Get application uptime",
    description="Returns the number of seconds elapsed since the application started.",
)
async def uptime(request: Request):
    return JSONResponse(
        content={"uptime_seconds": int(time.time() - request.app.state.started_at)},
        status_code=200,
    )


@app.get(
    "/health",
    summary="Check application health",
    description="Checks the health of the database and Redis. Returns HTTP 200 when all dependencies are healthy, otherwise HTTP 503 with individual check results.",
)
async def health(db: AsyncSession = Depends(get_db)):

    async def _check_db() -> dict:
        try:
            await db.execute(text("SELECT 1"))
            return {"status": "ok"}
        except Exception as exc:
            return {"status": "error", "detail": str(exc)}

    async def _check_redis() -> dict:
        try:
            await redis_client.ping()
            return {"status": "ok"}
        except Exception as exc:
            return {"status": "error", "detail": str(exc)}

    checks = {
        "db": await _check_db(),
        "redis": await _check_redis(),
    }

    all_ok = all(c["status"] == "ok" for c in checks.values())
    return JSONResponse(
        content={"status": "ok" if all_ok else "degraded", "checks": checks},
        status_code=200 if all_ok else 503,
    )
