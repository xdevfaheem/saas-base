from fastapi import status
from fastapi.exceptions import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.user import UserCreate, UserPasswordUpdate, UserUpdate
from app.core.utils import _utcnow
from app.db.models.user import Role, User
from app.services.auth import hash_password, verify_password


async def get_by_id(db: AsyncSession, user_id: int) -> User:
    user = await db.get(User, user_id)
    if not user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    return user


async def get_by_email(db: AsyncSession, email: str) -> User | None:
    result = await db.execute(select(User).where(User.email == email))
    return result.scalar_one_or_none()


async def list_users(
    db: AsyncSession, org_id: int, skip: int = 0, limit: int = 20
) -> list[User]:
    result = await db.execute(
        select(User).where(User.org_id == org_id).offset(skip).limit(limit)
    )
    return list(result.scalars().all())


async def create_user(db: AsyncSession, data: UserCreate) -> User:
    """Create a new user with no org or role. Org membership is added later via join_org()."""
    if await get_by_email(db, data.email):
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")

    user = User(
        email=data.email,
        hashed_password=hash_password(data.password),
        full_name=data.full_name,
        org_id=None,
        role=None,
    )
    db.add(user)
    await db.flush()
    await db.refresh(user)
    return user


async def join_org(db: AsyncSession, user: User, org_id: int, role: Role) -> User:
    """Assign a user to an organisation with the given role."""
    user.org_id = org_id
    user.role = role
    await db.flush()
    await db.refresh(user)
    return user


async def create_invited_user(
    db: AsyncSession,
    email: str,
    password: str,
    org_id: int,
    full_name: str | None = None,
    role: Role = Role.member,
) -> User:
    if await get_by_email(db, email):
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")

    user = User(
        org_id=org_id,
        email=email,
        hashed_password=hash_password(password),
        full_name=full_name,
        role=role,
    )
    db.add(user)
    await db.flush()
    await db.refresh(user)
    return user


async def authenticate(db: AsyncSession, email: str, password: str) -> User:
    user = await get_by_email(db, email)
    if not user or not verify_password(password, user.hashed_password):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Invalid credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Deactivated Account")
    return user


async def update_user(db: AsyncSession, user_id: int, data: UserUpdate) -> User:
    user = await get_by_id(db, user_id)
    patch = data.model_dump(exclude_none=True)

    for field, value in patch.items():
        setattr(user, field, value)

    await db.flush()
    await db.refresh(user)
    return user


async def verify_user(db: AsyncSession, user: User) -> None:
    user.is_verified = True
    user.verified_at = _utcnow()
    await db.flush()


async def change_password(
    db: AsyncSession, user_id: int, data: UserPasswordUpdate
) -> None:
    user = await get_by_id(db, user_id)
    if not verify_password(data.current_password, user.hashed_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Wrong current password")
    user.hashed_password = hash_password(data.new_password)
    await db.flush()


async def set_active(db: AsyncSession, user_id: int, is_active: bool) -> User:
    user = await get_by_id(db, user_id)

    if user.is_active and is_active:
        raise HTTPException(status.HTTP_409_CONFLICT, "User is already active")
    elif not user.is_active and not is_active:
        raise HTTPException(status.HTTP_409_CONFLICT, "User is already deactivated")

    user.is_active = is_active
    await db.flush()
    await db.refresh(user)
    return user


async def delete_user(db: AsyncSession, user_id: int) -> None:
    user = await get_by_id(db, user_id)
    await db.delete(user)
    await db.flush()


async def set_password(db: AsyncSession, user: User, new_password: str) -> None:
    user.hashed_password = hash_password(new_password)
    await db.flush()
