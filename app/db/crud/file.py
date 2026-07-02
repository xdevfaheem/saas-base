from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.file import File


async def create_file(
    db: AsyncSession,
    *,
    file_id: str,
    owner_id: int,
    filename: str,
    content_type: str,
    file_size: int,
    storage_key: str,
) -> File:
    file = File(
        id=file_id,
        owner_id=owner_id,
        filename=filename,
        content_type=content_type,
        file_size=file_size,
        storage_key=storage_key,
    )
    db.add(file)
    await db.flush()
    await db.refresh(file)
    return file


async def get_file(db: AsyncSession, file_id: str, *, owner_id: int) -> File | None:
    result = await db.execute(
        select(File).where(File.id == file_id, File.owner_id == owner_id)
    )
    return result.scalar_one_or_none()


async def list_files(
    db: AsyncSession, owner_id: int, *, skip: int = 0, limit: int = 100
) -> list[File]:
    result = await db.execute(
        select(File)
        .where(File.owner_id == owner_id)
        .order_by(File.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    return list(result.scalars().all())


async def delete_file(db: AsyncSession, file_id: str, *, owner_id: int) -> File | None:
    file = await get_file(db, file_id, owner_id=owner_id)
    if not file:
        return None
    await db.delete(file)
    await db.flush()
    return file
