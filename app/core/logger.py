import sys
from pathlib import Path

from loguru import logger

from app.core.config import LOGGING_DIR

LOG_PATH = Path(LOGGING_DIR)
LOG_PATH.mkdir(exist_ok=True)


def setup_logger():
    logger.remove(0)  # Remove default logger

    # Console log
    logger.add(
        sys.stdout,
        level="INFO",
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
        level="INFO",
        rotation="5 MB",  # Rotate after 5MB
        retention="10 days",  # Keep logs for 10 days
        compression="zip",  # Compress old logs
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {message}",
        enqueue=True,
        backtrace=True,
        diagnose=True,
    )
