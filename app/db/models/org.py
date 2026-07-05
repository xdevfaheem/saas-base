from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.utils import _utcnow
from app.db.session import Base

if TYPE_CHECKING:
    from app.db.models.user import User


class Organisation(Base):
    __tablename__ = "organisations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    slug: Mapped[str] = mapped_column(
        String(128), unique=True, index=True, nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    # billing
    # these were defined in org table, as im scoping this for b2b,
    # if b2c billing, just swap these coloumns into user table, that's it

    dodo_customer_id: Mapped[str | None] = mapped_column(
        String(128), nullable=True, default=None
    )
    subscription_id: Mapped[str | None] = mapped_column(
        String(128), nullable=True, default=None
    )
    # active | paused | cancelled | failed
    subscription_status: Mapped[str | None] = mapped_column(
        String(32), nullable=True, default=None
    )
    plan: Mapped[str | None] = mapped_column(String(128), nullable=True, default=None)
    trial_ends_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )
    last_billing_event_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )

    users: Mapped[list["User"]] = relationship(
        back_populates="organisation", lazy="noload"
    )

    # enforce that one billing identity maps to only one org.
    __table_args__ = (
        UniqueConstraint("subscription_id", name="uq_organisations_subscription_id"),
        UniqueConstraint("dodo_customer_id", name="uq_organisations_dodo_customer_id"),
    )
