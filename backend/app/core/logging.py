import sys

from loguru import logger

from app.core.config import settings


def setup() -> None:
    logger.remove()  # drop loguru's default stderr sink

    logger.add(
        sys.stdout if settings.is_production else sys.stderr,
        level="INFO" if settings.is_production else "DEBUG",
        enqueue=True,
        format="{time:YYYY-MM-DDTHH:mm:ss.SSS}Z | {level} | {name}:{line} | {message}"
        if settings.is_production
        else "<green>{time:DD-MM-YYYY HH:mm:ss}</green> | "
        "<level>{level}</level> | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> "
        "- <level>{message}</level>",
        colorize=not settings.is_production,
        serialize=settings.is_production,  # JSON in prod for log collectors
        diagnose=not settings.is_production,  # don't leak local vars in prod tracebacks
    )


# dedicated audit logger bound with extra context.
# for security-sensitive events (login, password change, etc.)
# TODO: currently just logs to stdout with everything else
# may have to add a separate sink if needed later
audit_logger = logger.bind(audit=True)
