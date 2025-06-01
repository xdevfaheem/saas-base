import uuid

from fastapi import Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.crud.user import get_user_by_id
from app.db.engine import AyncSessionLocal


async def get_db() -> AsyncSession:
    async with (
        AyncSessionLocal() as asession
    ):  # no manual intiate, yield, final close...
        yield asession


async def get_current_user(request: Request, db: AsyncSession = Depends(get_db)):
    try:
        token: uuid.UUID = request.cookies.get("cookie_token")
        if not token:
            raise HTTPException(status_code=401, detail="Token not found")

        user = await get_user_by_id(db, token)
        if not user:
            raise HTTPException(status_code=401, detail="User not found")

        return user
    except Exception as e:
        raise HTTPException(status_code=401, detail=f"Invalid token. Error: {str(e)}")
