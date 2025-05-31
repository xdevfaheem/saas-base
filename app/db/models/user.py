import uuid
from datetime import datetime

from sqladmin import ModelView
from sqlalchemy import Column, DateTime, String
from sqlalchemy.dialects.postgresql import UUID

from app.db.engine import Base


class User(Base):
    __tablename__ = "users"
    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        unique=True,
        default=uuid.uuid4,
        nullable=False,
    )
    full_name = Column(String(30), nullable=False)
    email = Column(String(20), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class UserAdmin(ModelView, model=User):
    column_list = [User.id, User.full_name, User.email, User.created_at]
