from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.core.config import settings
from app.db.crud.user import authenticate_user, create_user
from app.schemas.user import UserCreate, UserLogin

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/register")
async def signup(user: UserCreate, db: AsyncSession = Depends(get_db)):
    try:
        await create_user(db, user)
    except Exception as e:
        error = str(e)
        return  # html fragment

    return Response(status_code=200, headers={"HX-Location": "/auth/login"})


@router.post("/login")
async def login(user_in: UserLogin, db: AsyncSession = Depends(get_db)):
    try:
        user = await authenticate_user(db, user_in)
    except Exception as e:
        # needs to be handled
        error = str(e)
        return  # html fragment

    response = Response(status_code=200, headers={"HX-Location": "/home"})
    response.set_cookie(
        key="cookie_token",
        value=user.id,
        max_age=settings.COOKIE_EXPIRE_SECONDS,
        httponly=True,
        # enable https only on prod not on local
        secure=True if settings.ENVIRONMENT == "production" else False,
        samesite="lax",
    )
    return response
