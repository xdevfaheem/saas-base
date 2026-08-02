from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.subscription import Subscription
from app.db.models.user import User


async def get_for_user(db: AsyncSession, user: User) -> Subscription | None:
    """resolve the subscription for a user.

    lookup order:
    - if the user belongs to an org, look up by org_id
    - otherwise, look up by user_id
    """
    if user.org_id is not None:
        result = await db.execute(
            select(Subscription).where(Subscription.org_id == user.org_id)
        )
    else:
        result = await db.execute(
            select(Subscription).where(Subscription.user_id == user.id)
        )
    return result.scalar_one_or_none()


async def transfer_to_org(
    db: AsyncSession, subscription: Subscription, org_id: int
) -> Subscription:
    """Transfer an existing user subscription to an org."""
    subscription.user_id = None
    subscription.org_id = org_id
    await db.flush()
    await db.refresh(subscription)
    return subscription


async def find_by_billing_ids(
    db: AsyncSession,
    subscription_id: str,
    dodo_customer_id: str,
) -> Subscription | None:
    """look up a subscription row by provider ids."""
    if subscription_id:
        result = await db.execute(
            select(Subscription)
            .where(Subscription.subscription_id == subscription_id)
            .limit(1)
        )
        sub = result.scalar_one_or_none()
        if sub:
            return sub

    if dodo_customer_id:
        result = await db.execute(
            select(Subscription)
            .where(Subscription.dodo_customer_id == dodo_customer_id)
            .limit(1)
        )
        return result.scalar_one_or_none()

    return None
