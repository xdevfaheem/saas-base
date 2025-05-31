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
    # https://aminalaee.github.io/sqladmin/configurations/
    column_list = [User.id, User.full_name, User.email, User.created_at]
    column_searchable_list = [User.full_name]
    column_sortable_list = [User.email, User.full_name]
    column_labels = {
        User.id: "Id",
        User.full_name: "Full Name",
        User.email: "Email",
        User.created_at: "Created at",
    }
    column_export_list = [User.full_name, User.email, User.created_at]
    column_export_exclude_list = [User.hashed_password]
    page_size = 20
    page_size_options = [25, 50, 100, 200]
