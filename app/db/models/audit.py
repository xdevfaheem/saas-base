import enum
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.utils import _utcnow
from app.db.session import Base

if TYPE_CHECKING:
    from app.db.models.user import User


class AuditAction(str, enum.Enum):
    register = "register"
    login = "login"
    logout = "logout"
    login_failed = "login_failed"
    password_change = "password_change"
    profile_update = "profile_update"
    account_deactivated = "account_deactivated"
    account_activated = "account_activated"
    account_deleted = "account_deleted"
    token_refreshed = "token_refreshed"


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    org_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("organisations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    action: Mapped[AuditAction] = mapped_column(Enum(AuditAction), nullable=False)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )

    user: Mapped["User | None"] = relationship(back_populates="audit_logs")
