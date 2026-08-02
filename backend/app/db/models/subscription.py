from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqladmin import ModelView
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.utils import _utcnow
from app.db.session import Base

if TYPE_CHECKING:
    from app.db.models.org import Organisation
    from app.db.models.user import User


class Subscription(Base):
    """Billing entity, attached to either a User (B2C) or an Organisation (B2B).
    as one of user_id/org_id is non-NULL at any given time, enforced by a DB-level CHECK constraint.
    """

    __tablename__ = "subscriptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    # exactly one of these is set
    user_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        default=None,
        index=True,
    )
    org_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("organisations.id", ondelete="SET NULL"),
        nullable=True,
        default=None,
        index=True,
    )

    # billing state (written exclusively by the webhook handler)
    dodo_customer_id: Mapped[Optional[str]] = mapped_column(
        String(128), nullable=True, default=None
    )
    subscription_id: Mapped[Optional[str]] = mapped_column(
        String(128), nullable=True, default=None
    )
    # active | paused | cancelled | failed
    subscription_status: Mapped[Optional[str]] = mapped_column(
        String(32), nullable=True, default=None
    )
    plan: Mapped[Optional[str]] = mapped_column(
        String(128), nullable=True, default=None
    )
    trial_ends_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )
    last_billing_event_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    user: Mapped[Optional["User"]] = relationship(
        back_populates="subscription",
        foreign_keys=[user_id],
        lazy="noload",
    )
    organisation: Mapped[Optional["Organisation"]] = relationship(
        back_populates="subscription",
        foreign_keys=[org_id],
        lazy="noload",
    )

    __table_args__ = (
        # exactly one owner: either user_id or org_id, never both, never neither
        CheckConstraint(
            "(user_id IS NOT NULL AND org_id IS NULL) OR "
            "(user_id IS NULL AND org_id IS NOT NULL)",
            name="ck_subscriptions_single_owner",
        ),
        UniqueConstraint("subscription_id", name="uq_subscriptions_subscription_id"),
        UniqueConstraint("dodo_customer_id", name="uq_subscriptions_dodo_customer_id"),
        UniqueConstraint("user_id", name="uq_subscriptions_user_id"),
        UniqueConstraint("org_id", name="uq_subscriptions_org_id"),
    )


class SubscriptionAdmin(ModelView, model=Subscription):
    name = "Subscription"
    name_plural = "Subscriptions"
    icon = "fa-solid fa-credit-card"
    category = "Billing"

    column_list = [
        Subscription.id,
        Subscription.user_id,
        Subscription.org_id,
        Subscription.plan,
        Subscription.subscription_status,
        Subscription.trial_ends_at,
        Subscription.created_at,
    ]
    column_sortable_list = [
        Subscription.plan,
        Subscription.subscription_status,
        Subscription.created_at,
    ]
    column_default_sort = [(Subscription.created_at, True)]
    column_labels = {
        Subscription.id: "Id",
        Subscription.user_id: "User Id",
        Subscription.org_id: "Org Id",
        Subscription.plan: "Plan",
        Subscription.subscription_status: "Status",
        Subscription.trial_ends_at: "Trial Ends At",
        Subscription.created_at: "Created at",
    }

    # billing identifiers are written by the payment-provider webhook flow;
    # leave them visible for support/debugging but don't let an admin hand-edit
    # them and silently desync billing state from the provider.
    form_excluded_columns = [
        Subscription.dodo_customer_id,
        Subscription.subscription_id,
        Subscription.user,
        Subscription.organisation,
    ]

    page_size = 20
    page_size_options = [25, 50, 100, 200]
