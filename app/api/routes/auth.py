from fastapi import APIRouter, Depends, HTTPException, Request, status
from jose import JWTError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.user import (
    RefreshRequest,
    TokenResponse,
    UserCreate,
    UserLogin,
    UserResponse,
)
from app.core.logging import audit_logger
from app.db.crud import audit as audit_service
from app.db.crud import org as org_service
from app.db.crud import user as user_service
from app.db.models.audit import AuditAction
from app.db.models.user import Role
from app.db.session import get_db
from app.services.auth import create_access_token, create_refresh_token, decode_token

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED
)
async def register(
    data: UserCreate, request: Request, db: AsyncSession = Depends(get_db)
):
    # auto-create (or find) the organisation
    org = await org_service.get_or_create(db, data.org_name)

    user = await user_service.create_user(db, data, org_id=org.id)

    # first user in the org becomes admin
    existing = await user_service.list_users(db, user.org_id)
    if len(existing) == 1:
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


@router.post("/login", response_model=TokenResponse)
async def login(data: UserLogin, request: Request, db: AsyncSession = Depends(get_db)):
    try:
        user = await user_service.authenticate(db, data.email, data.password)
    except HTTPException:
        # log failed attempt before re-raising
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

    await audit_service.log(
        db,
        AuditAction.login,
        user_id=user.id,
        org_id=user.org_id,
        ip_address=request.client.host,
    )
    audit_logger.info(f"Login: user_id={user.id} from {request.client.host}")

    return TokenResponse(
        access_token=create_access_token(str(user.id)),
        refresh_token=create_refresh_token(str(user.id)),
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    data: RefreshRequest, request: Request, db: AsyncSession = Depends(get_db)
):
    try:
        payload = decode_token(data.refresh_token)
        if payload.get("type") != "refresh":
            raise ValueError
        user_id = int(payload["sub"])
    except JWTError, KeyError, ValueError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token")

    user = await user_service.get_by_id(db, user_id)
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Deactivated account")

    await audit_service.log(
        db,
        AuditAction.token_refreshed,
        user_id=user.id,
        org_id=user.org_id,
        ip_address=request.client.host,
    )

    return TokenResponse(
        access_token=create_access_token(str(user.id)),
        refresh_token=create_refresh_token(str(user.id)),
    )
