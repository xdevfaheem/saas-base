from fastapi import Cookie, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.crud import user as user_service
from app.db.models.user import Role, User
from app.db.session import get_db
from app.services.session import get_user_id


def get_client_ip(request: Request) -> str:

    # ip adress of the client
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        ip = forwarded.split(",")[0]
    elif request.client:
        ip = request.client.host
    else:
        ip = "127.0.0.1"
    return ip


# Authenticated and active users only
async def get_current_user(
    session_id: str | None = Cookie(default=None, alias="session_id"),
    db: AsyncSession = Depends(get_db),
) -> User:
    if not session_id:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")

    user_id = await get_user_id(session_id)
    if user_id is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired")

    user = await user_service.get_by_id(db, user_id)
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Account deactivated")
    return user


# Admins only
async def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != Role.admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admins only")
    return user


# Verified users only
async def require_verified(user: User = Depends(get_current_user)) -> User:
    if not user.is_verified:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Email address not verified. Check your inbox for a verification link.",
        )
    return user


# Active subscribers only (HTTP 402 if not on an active/trialing plan)
async def require_subscription(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> User:
    from app.db.crud import org as org_crud

    org = await org_crud.get_by_id(db, user.org_id)
    if org.subscription_status != "active":
        raise HTTPException(
            status.HTTP_402_PAYMENT_REQUIRED, "Active subscription required"
        )
    return user
