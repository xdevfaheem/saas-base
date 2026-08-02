from fastapi import Cookie, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.crud import subscription as sub_crud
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


# authenticated and active users only
async def get_current_user(
    session_id: str = Cookie(default=..., alias="session_id"),
    db: AsyncSession = Depends(get_db),
) -> User:

    user_id = await get_user_id(session_id)
    if user_id is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired")

    user = await user_service.get_by_id(db, user_id)
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Account deactivated")
    return user


async def require_org(user: User = Depends(get_current_user)) -> User:
    if user.org_id is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "You are not a member of any organisation. Create one prior.",
        )
    return user


# admins only (implicitly requires org membership since role is None without an org)
async def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != Role.admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admins only")
    return user


# verified users only
async def require_verified(user: User = Depends(get_current_user)) -> User:
    if not user.is_verified:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Email address not verified. Check your inbox for a verification link.",
        )
    return user


# active subscribers only
async def require_subscription(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> User:

    sub = await sub_crud.get_for_user(db, user)
    if sub is None or sub.subscription_status != "active":
        raise HTTPException(
            status.HTTP_402_PAYMENT_REQUIRED, "Active subscription required"
        )
    return user
