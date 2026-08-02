from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqladmin import ModelView
from sqlalchemy import DateTime, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.utils import _utcnow
from app.db.session import Base

if TYPE_CHECKING:
    from app.db.models.subscription import Subscription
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

    users: Mapped[list["User"]] = relationship(
        back_populates="organisation", lazy="noload"
    )
    # one-to-one: each org has at most one active subscription
    subscription: Mapped[Optional["Subscription"]] = relationship(
        back_populates="organisation",
        foreign_keys="Subscription.org_id",
        lazy="noload",
    )


class OrganisationAdmin(ModelView, model=Organisation):
    name = "Organisation"
    name_plural = "Organisations"
    icon = "fa-solid fa-building"
    category = "Accounts"

    column_list = [
        Organisation.id,
        Organisation.name,
        Organisation.slug,
        Organisation.created_at,
    ]
    column_searchable_list = [Organisation.name, Organisation.slug]
    column_sortable_list = [
        Organisation.name,
        Organisation.created_at,
    ]
    column_default_sort = [(Organisation.created_at, True)]
    column_labels = {
        Organisation.id: "Id",
        Organisation.name: "Name",
        Organisation.slug: "Slug",
        Organisation.created_at: "Created at",
        Organisation.updated_at: "Updated at",
    }

    form_excluded_columns = [Organisation.users, Organisation.subscription]

    page_size = 20
    page_size_options = [25, 50, 100, 200]
