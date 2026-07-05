from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.schemas.org import OrgResponse
from app.db.crud import org as org_service
from app.db.models.user import User
from app.db.session import get_db

router = APIRouter(prefix="/org", tags=["Organisation"])


@router.get("", response_model=OrgResponse)
async def get_org(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get current user's organisation details."""
    org = await org_service.get_by_id(db, user.org_id)
    return org
