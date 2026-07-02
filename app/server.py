import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.requests import Request
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute, APIRouter
from loguru import logger

from app import admin
from app.api.routes.auth import router as auth_router
from app.api.routes.file import router as file_router
from app.api.routes.org import router as org_router
from app.api.routes.user import router as user_router
from app.core import logging
from app.core.config import settings

# importing all the table classes, for create_all to pick up
from app.db.models import *  # noqa
from app.db.session import Base, engine


@asynccontextmanager
async def app_lifespan(app: FastAPI):

    app.state.started_at = time.time()

    # configure log
    logging.setup()

    # sqladmin
    admin.setup(app)

    # creating all tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    logger.info("API server started.")

    yield

    logger.info("API server shuts down.")


def custom_generate_unique_id(route: APIRoute) -> str:
    return f"{route.tags}-{route.name}"


app = FastAPI(
    title=settings.API_TITLE,
    summary=settings.API_SUMMARY,
    version=settings.API_VERSION,
    debug=(not settings.is_production),
    generate_unique_id_function=custom_generate_unique_id,
    lifespan=app_lifespan,
    openapi_url=f"{settings.API_PREFIX}/openapi.json",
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
    ],
)

api = APIRouter(prefix=settings.API_PREFIX)

api.include_router(auth_router)
api.include_router(user_router)
api.include_router(org_router)
api.include_router(file_router)

# mounting all routes
app.include_router(api)


@app.get("/")
async def home():
    return {"message": f"Hello from {settings.API_TITLE} API Server !"}


# check the connection establishment
@app.get("/health")
async def health_check():
    content = {"status": "OK"}
    return JSONResponse(content, status_code=200)


@app.get("/uptime")
async def uptime(request: Request):
    return JSONResponse(
        content={"uptime_seconds": int(time.time() - request.app.state.started_at)},
        status_code=200,
    )
