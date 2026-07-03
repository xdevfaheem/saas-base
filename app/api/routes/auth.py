from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.schemas.user import UserCreate, UserLogin, UserResponse
from app.core.config import settings
from app.core.limiter import limiter
from app.core.logging import audit_logger
from app.db.crud import audit as audit_service
from app.db.crud import org as org_service
from app.db.crud import user as user_service
from app.db.models.audit import AuditAction
from app.db.models.user import Role, User
from app.db.session import get_db
from app.services.session import create_session, delete_session

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
@limiter.limit("3/hour")
async def register(
    data: UserCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    # auto-create (or find) the organisation
    org = await org_service.get_or_create(db, data.org_name)

    user = await user_service.create_user(db, data, org_id=org.id)

    # first user in the org becomes admin
    count = await db.scalar(select(func.count()).where(User.org_id == org.id))
    if count == 1:
        user.role = Role.admin
        await db.flush()

    await audit_service.log(
        db,
        AuditAction.register,
        user_id=user.id,
        org_id=org.id,
        ip_address=request.client.host,
    )
    audit_logger.info(f"New user registered: {user.email} from {request.client.host}")
    return user


@router.post(
    "/login",
    response_model=UserResponse,
)
@limiter.limit("5/minute")
async def login(
    data: UserLogin,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    try:
        user = await user_service.authenticate(db, data.email, data.password)
    except HTTPException:
        await audit_service.log(
            db,
            AuditAction.login_failed,
            ip_address=request.client.host,
            detail=f"email={data.email}",
        )
        audit_logger.warning(
            f"Failed login for {data.email} from {request.client.host}"
        )
        raise

    session_id = await create_session(user.id)

    # set cookie in response
    response.set_cookie(
        "session_id",
        session_id,
        max_age=settings.SESSION_EXPIRE_SECONDS,
        httponly=True,
        secure=True,
        samesite="lax",
    )

    await audit_service.log(
        db,
        AuditAction.login,
        user_id=user.id,
        org_id=user.org_id,
        ip_address=request.client.host,
    )
    audit_logger.info(f"Login: user_id={user.id} from {request.client.host}")
    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit("10/minute")
async def logout(
    request: Request,
    response: Response,
    session_id: str = Cookie(alias="session_id"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if session_id:
        await delete_session(session_id)
    response.delete_cookie("session_id")

    await audit_service.log(
        db,
        AuditAction.logout,
        user_id=user.id,
        org_id=user.org_id,
        ip_address=request.client.host,
    )
    audit_logger.info(f"Logout: user_id={user.id} from {request.client.host}")
