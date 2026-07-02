import re

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.org import Organisation


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "org"


async def get_or_create(db: AsyncSession, name: str) -> Organisation:
    """Get existing org by name/slug or create a new one."""
    slug = _slugify(name)
    result = await db.execute(select(Organisation).where(Organisation.slug == slug))
    org = result.scalar_one_or_none()
    if org:
        return org

    org = Organisation(name=name, slug=slug)
    db.add(org)
    await db.flush()
    await db.refresh(org)
    return org


async def get_by_id(db: AsyncSession, org_id: int) -> Organisation:
    org = await db.get(Organisation, org_id)
    if not org:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Organisation not found")
    return org
