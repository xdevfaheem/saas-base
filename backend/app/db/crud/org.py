import re

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.org import Organisation


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "org"


async def create(db: AsyncSession, name: str) -> Organisation:
    """Create a new organisation."""
    slug = _slugify(name)

    # ensure slug is unique; append a short suffix if taken
    base_slug = slug
    counter = 1
    while True:
        result = await db.execute(select(Organisation).where(Organisation.slug == slug))
        if result.scalar_one_or_none() is None:
            break
        slug = f"{base_slug}-{counter}"
        counter += 1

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


async def get_by_slug(db: AsyncSession, slug: str) -> Organisation | None:
    result = await db.execute(select(Organisation).where(Organisation.slug == slug))
    return result.scalar_one_or_none()
