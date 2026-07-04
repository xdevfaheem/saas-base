import enum
from datetime import datetime
from typing import TYPE_CHECKING

from sqladmin import ModelView
from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.utils import _utcnow
from app.db.session import Base

if TYPE_CHECKING:
    from app.db.models.audit import AuditLog
    from app.db.models.file import File
    from app.db.models.org import Organisation


class Role(str, enum.Enum):
    admin = "admin"
    member = "member"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    org_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("organisations.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    email: Mapped[str] = mapped_column(
        String(255), unique=True, index=True, nullable=False
    )
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    role: Mapped[Role] = mapped_column(Enum(Role), default=Role.member, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    organisation: Mapped["Organisation"] = relationship(
        back_populates="users", lazy="joined"
    )
    audit_logs: Mapped[list["AuditLog"]] = relationship(
        back_populates="user", lazy="noload"
    )
    files: Mapped[list["File"]] = relationship(
        back_populates="owner", lazy="noload", cascade="all, delete-orphan"
    )


# https://smithyhq.github.io/sqladmin/configurations/
class UserAdmin(ModelView, model=User):
    column_list = [
        User.id,
        User.full_name,
        User.email,
        User.role,
        User.is_active,
        User.is_verified,
        User.created_at,
    ]
    column_searchable_list = [User.full_name, User.email]
    column_sortable_list = [User.is_active, User.role, User.email, User.full_name]
    column_labels = {
        User.id: "Id",
        User.full_name: "Full Name",
        User.email: "Email",
        User.created_at: "Created at",
        User.role: "Role",
        User.is_active: "Active Status",
    }
    column_export_exclude_list = [User.hashed_password]
    page_size = 20
    page_size_options = [25, 50, 100, 200]
