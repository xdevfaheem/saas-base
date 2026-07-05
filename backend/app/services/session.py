import json
import secrets
import time

from app.core.config import settings
from app.core.redis import redis_client

SESSION_PREFIX = "session:"


async def create_session(user_id: int) -> str:
    session_id = secrets.token_urlsafe(32)
    data = json.dumps({"user_id": user_id, "created_at": time.time()})
    await redis_client.set(
        f"{SESSION_PREFIX}{session_id}", data, ex=settings.SESSION_EXPIRE_SECONDS
    )
    return session_id


async def get_user_id(session_id: str) -> int | None:
    key = f"{SESSION_PREFIX}{session_id}"
    raw = await redis_client.get(key)
    if raw is None:
        return None

    # hard max age cap
    data = json.loads(raw)
    if time.time() - data["created_at"] > settings.SESSION_MAX_AGE_SECONDS:
        await redis_client.delete(key)
        return None

    # sliding session (session active as long as user is)
    await redis_client.expire(key, settings.SESSION_EXPIRE_SECONDS)
    return data["user_id"]


async def delete_session(session_id: str) -> None:
    await redis_client.delete(f"{SESSION_PREFIX}{session_id}")
