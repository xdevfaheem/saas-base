import psutil
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from loguru import logger

from app.admin import setup_admin
from app.core.config import settings
from app.core.logger import setup_logger
from app.routes.auth import auth_router
from app.routes.deps import get_db

app = FastAPI(title=settings.PROJECT_NAME, version=settings.VERSION)
app.include_router(auth_router)


@app.on_event("startup")
def startup():
    setup_logger()
    setup_admin(app)
    logger.info("App Started...")


@app.get("/")
async def home(): ...


@app.get("/register")
async def register(): ...


@app.get("/login")
async def login(): ...


@app.get("/health")
async def healthcheck():
    metrics = {
        "cpu_percent": psutil.cpu_percent(interval=0.5),
        "memory": psutil.virtual_memory()._asdict(),
        "disk": psutil.disk_usage("/")._asdict(),
    }
    db = await get_db()
    response = {
        "status": "ok" if db else "not ok",
        "database": "connected" if db else "not connected",
        "system": metrics,
    }
    status_code = 200 if db else 503
    return JSONResponse(status_code=status_code, content=response)
