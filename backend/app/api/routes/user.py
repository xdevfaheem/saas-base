from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_client_ip, get_current_user, require_admin
from app.api.schemas.user import (
    UserPasswordUpdate,
    UserResponse,
    UserStatusUpdate,
    UserUpdate,
)
from app.core.logging import audit_logger
from app.db.crud import audit as audit_service
from app.db.crud import user as user_service
from app.db.models.audit import AuditAction
from app.db.models.user import User
from app.db.session import get_db

router = APIRouter(prefix="/users", tags=["Users"])


@router.get(
    "", response_model=list[UserResponse], dependencies=[Depends(require_admin)]
)
async def list_users(
    skip: int = 0,
    limit: int = 20,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all the users of the organisation"""
    return await user_service.list_users(
        db, org_id=admin.org_id, skip=skip, limit=limit
    )


@router.get("/me", response_model=UserResponse)
async def me(user: User = Depends(get_current_user)):
    return user


@router.patch("/me", response_model=UserResponse)
async def update_me(
    data: UserUpdate,
    request: Request,
    ip: str = Depends(get_client_ip),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    updated = await user_service.update_user(db, user.id, data)
    await audit_service.log(
        db,
        AuditAction.profile_update,
        user_id=user.id,
        org_id=user.org_id,
        ip_address=ip,
    )
    audit_logger.info(f"Profile updated: user_id={user.id}")
    return updated


@router.patch("/me/password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    data: UserPasswordUpdate,
    request: Request,
    ip: str = Depends(get_client_ip),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await user_service.change_password(db, user.id, data)
    await audit_service.log(
        db,
        AuditAction.password_change,
        user_id=user.id,
        org_id=user.org_id,
        ip_address=ip,
    )
    audit_logger.info(f"Password changed: user_id={user.id} from {ip}")
    return {"detail": "Password updated successfully."}


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
async def delete_me(
    request: Request,
    ip: str = Depends(get_client_ip),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await audit_service.log(
        db,
        AuditAction.account_deleted,
        user_id=user.id,
        org_id=user.org_id,
        ip_address=ip,
    )
    audit_logger.warning(f"Account self-deleted: user_id={user.id}")
    await user_service.delete_user(db, user.id)


@router.get(
    "/{user_id}", response_model=UserResponse, dependencies=[Depends(require_admin)]
)
async def get_user(user_id: int, db: AsyncSession = Depends(get_db)):
    return await user_service.get_by_id(db, user_id)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: int,
    request: Request,
    ip: str = Depends(get_client_ip),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    await audit_service.log(
        db,
        AuditAction.account_deleted,
        user_id=user_id,
        org_id=admin.org_id,
        ip_address=ip,
        detail=f"deleted by admin_id={admin.id}",
    )
    audit_logger.warning(
        f"Account deleted by admin_id={admin.id}: target user_id={user_id}"
    )
    await user_service.delete_user(db, user_id)


@router.patch("/{user_id}/status", status_code=status.HTTP_204_NO_CONTENT)
async def update_user_status(
    user_id: int,
    data: UserStatusUpdate,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    await user_service.set_active(db, user_id, data.is_active)

    action = (
        AuditAction.account_activated
        if data.is_active
        else AuditAction.account_deactivated
    )

    await audit_service.log(
        db,
        action,
        user_id=user_id,
        org_id=admin.org_id,
        ip_address=request.client.host,
        detail=f"by admin_id={admin.id}",
    )
