import uuid
from typing import Optional

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.security import hash_password, verify_password
from app.db.models.user import User
from app.schemas.user import UserCreate, UserLogin, UserUpdate


async def get_user_by_email(db: AsyncSession, email_id: str) -> Optional[User]:
    result = await db.execute(select(User).where(User.email == email_id))
    return result.scalar_one_or_none()


async def get_user_by_id(db: AsyncSession, id: uuid.UUID) -> Optional[User]:
    result = await db.execute(select(User).where(User.id == id))
    return result.scalar_one_or_none()


async def create_user(db: AsyncSession, user_in: UserCreate) -> User:
    if get_user_by_email(db, user_in.email):
        raise ValueError("User already exist!")

    new_user = User(
        email=user_in.email,
        password_hash=hash_password(user_in.password),
        full_name=user_in.full_name,
    )
    db.add(new_user)
    await db.commit()
    await db.refresh(new_user)


async def update_user(
    db: AsyncSession, user_id: uuid.UUID, user_in: UserUpdate
) -> Optional[User]:
    user_data = dict(user_in.model_dump(exclude_unset=True))

    if user_data.get("password", None):
        password = user_data.pop("password")
        user_data["password_hash"] = hash_password(password)

    query = (
        update(User)
        .where(User.id == user_id)
        .values(
            **user_data,
        )
        .execution_options(synchronize_session="fetch")
    )

    await db.execute(query)
    await db.commit()

    return await get_user_by_id(db, user_id)


async def authenticate_user(db: AsyncSession, user_in: UserLogin):
    user = await get_user_by_email(db, user_in.email)
    if not user:
        raise Exception("User not found")
    if not verify_password(user_in.password, user.hashed_password):
        raise ValueError("Incorrect password")
    return user


async def delete_user(db: AsyncSession, user_id: uuid.UUID) -> bool:
    user = await get_user_by_id(db, user_id)
    if user:
        await db.delete(user)
        await db.commit()
        return True
    return False
