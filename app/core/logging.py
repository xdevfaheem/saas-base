import sys

from loguru import logger

from app.core.config import settings


def setup() -> None:
    logger.remove()  # drop loguru's default stderr sink

    # console (dev only)
    if not settings.is_production:
        logger.add(
            sys.stderr,
            level="DEBUG",
            enqueue=True,
            format="<green>{time:DD-MM-YYYY HH:mm:ss}</green> | "
            "<level>{level}</level> | "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> "
            "- <level>{message}</level>",
            colorize=True,
        )

    # debug + info
    logger.add(
        settings.LOGGING_DIR_PATH / "{time:DD-MM-YYYY}-info.log",
        level="DEBUG",
        enqueue=True,
        retention="15 days",
        format="{time:HH:mm:ss} | {level} | {name}:{line} | {message}",
    )

    # warning and above
    logger.add(
        settings.LOGGING_DIR_PATH / "{time:DD-MM-YYYY}-error.log",
        level="WARNING",
        retention="15 days",
        format="{time:HH:mm:ss} | {level} | {name}:{line} | {message}",
        enqueue=True,
        backtrace=True,
        diagnose=not settings.is_production,  # redact locals in prod
    )

    # logs by audit_logger
    logger.add(
        settings.LOGGING_DIR_PATH / "audit.log",
        filter=lambda record: record["extra"].get("audit") is True,
    )


# a dedicated audit logger bound with extra context.
# for security-sensitive events (login, password change, etc.)
audit_logger = logger.bind(audit=True)
