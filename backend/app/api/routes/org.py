import asyncio

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

import app.services.email as email_svc
from app.api.deps import get_current_user, require_admin
from app.api.schemas.org import OrgResponse
from app.api.schemas.user import InviteRequest
from app.core.logging import audit_logger
from app.db.crud import audit as audit_service
from app.db.crud import org as org_service
from app.db.crud import user as user_service
from app.db.models.audit import AuditAction
from app.db.models.user import User
from app.db.session import get_db
from app.services.auth import make_invite_token

router = APIRouter(prefix="/org", tags=["Organisation"])


@router.get("", response_model=OrgResponse)
async def get_org(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get current user's organisation details."""
    org = await org_service.get_by_id(db, user.org_id)
    return org


@router.post(
    "/invite",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Invite a new member to the organisation",
    description=(
        "Generates a signed invitation link and emails it to the given address. "
        "The link is valid for INVITE_EXPIRE_HOURS hours. "
        "Returns 409 if the email already has an account. Requires admin role."
    ),
)
async def invite_member(
    data: InviteRequest,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    # fail fast if the email is already registered
    existing = await user_service.get_by_email(db, data.email)
    if existing:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This email address is already registered.",
        )

    org = await org_service.get_by_id(db, admin.org_id)
    token = make_invite_token(data.email, org.id, data.role.value)

    inviter_name = admin.full_name or admin.email
    asyncio.create_task(
        email_svc.send_invitation(data.email, data.role, org.name, inviter_name, token)
    )

    await audit_service.log(
        db,
        AuditAction.invitation_sent,
        user_id=admin.id,
        org_id=org.id,
        detail=f"invited={data.email}",
    )
    audit_logger.info(
        f"Invitation sent: admin_id={admin.id} org_id={org.id} to={data.email}"
    )

    return {"detail": f"Invitation sent to {data.email}."}
