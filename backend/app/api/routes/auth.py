import asyncio

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from itsdangerous import BadSignature, SignatureExpired
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

import app.services.email as email_svc
from app.api.deps import get_current_user
from app.api.schemas.user import (
    PasswordReset,
    PasswordResetRequest,
    UserCreate,
    UserLogin,
    UserResponse,
)
from app.core.config import settings
from app.core.limiter import limiter
from app.core.logging import audit_logger
from app.db.crud import audit as audit_service
from app.db.crud import org as org_service
from app.db.crud import user as user_service
from app.db.models.audit import AuditAction
from app.db.models.user import Role, User
from app.db.session import get_db
from app.services.auth import (
    decode_reset_token,
    decode_verify_token,
    make_reset_token,
    make_verify_token,
)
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
    response: Response,
    db: AsyncSession = Depends(get_db),
):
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

    # fire and forget: welcome and verification mails
    token = make_verify_token(user.email)
    asyncio.create_task(email_svc.send_welcome(user.email, user.full_name))
    asyncio.create_task(email_svc.send_verification(user.email, token))

    return user


@router.post("/login", response_model=UserResponse)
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

    # create and send session id for user as cookie
    session_id = await create_session(user.id)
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


@router.get(
    "/verify-email",
    status_code=status.HTTP_200_OK,
    summary="Verify email address",
    description="Validates the token from the verification link and marks the account as verified. The frontend calls this after the user clicks the link in their inbox.",
)
async def verify_email(
    token: str,
    db: AsyncSession = Depends(get_db),
) -> dict:

    try:
        email = decode_verify_token(token)
    except SignatureExpired:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Verification link has expired."
        )
    except BadSignature:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid verification link.")

    user = await user_service.get_by_email(db, email)
    if user is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid verification link.")

    if user.is_verified:
        return {"detail": "Email already verified."}

    await user_service.verify_user(db, user)
    audit_logger.info(f"Email verified: user_id={user.id}")
    return {"detail": "Email verified successfully."}


@router.post(
    "/resend-verification",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Re-send verification email",
    description="Sends a fresh verification link to the logged-in user's email address. Does nothing if the account is already verified.",
)
@limiter.limit("3/hour")
async def resend_verification(
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
) -> dict:
    if user.is_verified:
        return {"detail": "Email already verified."}

    token = make_verify_token(user.email)
    asyncio.create_task(email_svc.send_verification(user.email, token))
    return {"detail": "Verification email sent."}


@router.post(
    "/request-password-reset",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Request a password reset link",
    description="Sends a password reset link to the given email address if an active account exists. Returns 202 the response never reveals/leaks whether the email is registered.",
)
@limiter.limit("3/hour")
async def request_password_reset(
    request: Request,
    response: Response,
    data: PasswordResetRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:

    user = await user_service.get_by_email(db, data.email)
    if user is not None and user.is_active:
        token = make_reset_token(user.email)
        asyncio.create_task(email_svc.send_password_reset(user.email, token))
    return {
        "detail": "If that email is registered, a reset link should have been sent."
    }


@router.post(
    "/reset-password",
    status_code=status.HTTP_200_OK,
    summary="Reset password via token",
    description="Sets a new password using the signed token from the reset email. The frontend collects the new password and submits both here.",
)
async def reset_password(
    data: PasswordReset,
    db: AsyncSession = Depends(get_db),
) -> dict:
    try:
        email = decode_reset_token(data.token)
    except SignatureExpired:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Reset link has expired.")
    except BadSignature:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid reset link.")

    user = await user_service.get_by_email(db, email)
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid reset link.")

    await user_service.set_password(db, user, data.new_password)
    audit_logger.info(f"Password reset: user_id={user.id}")
    return {"detail": "Password updated successfully."}
