import sys
from pathlib import Path

from loguru import logger

from app.core.config import settings

LOG_PATH = Path(settings.LOGGING_DIR)


def setup_logger():
    logger.remove(0)  # Remove default logger

    # Console log
    logger.add(
        sys.stdout,
        level=settings.LOG_LEVEL,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
        "<level>{level: <8}</level> | "
        "<level>{message}</level>",
        enqueue=True,  # thread safe
        backtrace=True,  # stacktraces on errors
        diagnose=True,  # log variable values on errors
    )

    # Rotating file log
    logger.add(
        LOG_PATH / "app.log",
        level=settings.LOG_LEVEL,
        rotation="5 MB",  # Rotate after 5MB
        retention="10 days",  # Keep logs for 10 days
        compression="zip",  # Compress old logs
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {message}",
        enqueue=True,
        backtrace=True,
        diagnose=True,
    )
