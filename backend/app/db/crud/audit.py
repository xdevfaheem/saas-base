from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.audit import AuditAction, AuditLog


async def log(
    db: AsyncSession,
    action: AuditAction,
    user_id: int | None = None,
    org_id: int | None = None,
    ip_address: str | None = None,
    detail: str | None = None,
) -> None:
    entry = AuditLog(
        user_id=user_id,
        org_id=org_id,
        action=action,
        ip_address=ip_address,
        detail=detail,
    )
    db.add(entry)
    await db.flush()
