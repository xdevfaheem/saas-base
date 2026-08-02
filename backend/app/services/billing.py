"""
Checkout flow FMR,
- Admin POSTs to /billing/checkout with a product_id (configured on dodo dashboard) + return_url.
- it call checkout_sessions.create passing the admin's email + customer name
  directly as customer.  Dodo creates-or-finds the customer by email
  automatically.
- The user is redirected to checkout_url to complete payment.
- Dodo fires a subscription.active webhook; the handler stores the
  data.customer.customer_id on the Subscription row for future portal sessions.

Ref,
- https://dodopayments.com/blogs/accept-payments-fastapi
- https://docs.dodopayments.com/developer-resources/fastapi-boilerplate
"""

from datetime import datetime, timedelta, timezone

from dodopayments import AsyncDodoPayments
from dodopayments.types.unwrap_webhook_event import UnwrapWebhookEvent
from fastapi import HTTPException, status
from loguru import logger

from app.core.config import settings
from app.core.utils import _utcnow
from app.db.crud import subscription as sub_crud
from app.db.models.subscription import Subscription
from app.db.session import AsyncSession

dodo_client = AsyncDodoPayments(
    bearer_token=settings.DODO_API_KEY,
    webhook_key=settings.DODO_WEBHOOK_KEY,
    environment=settings.DODO_ENV,
)


async def create_checkout(
    customer_email: str,
    customer_name: str,
    product_id: str,
    return_url: str,
    cancel_url: str | None = None,
) -> str:

    checkout_kwargs: dict = {
        "product_cart": [{"product_id": product_id, "quantity": 1}],
        "customer": {"email": customer_email, "name": customer_name},
        "return_url": return_url,
        "cancel_url": cancel_url,
    }
    if settings.TRIAL_PERIOD_DAYS > 0:
        checkout_kwargs["subscription_data"] = {
            "trial_period_days": settings.TRIAL_PERIOD_DAYS
        }

    resp = await dodo_client.checkout_sessions.create(**checkout_kwargs)

    if not resp.checkout_url:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Dodo did not return a checkout URL.",
        )
    return resp.checkout_url


async def cancel_subscription(subscription_id: str) -> None:
    await dodo_client.subscriptions.update(
        subscription_id,
        cancel_at_next_billing_date=False,
        cancel_reason="cancelled_by_merchant",
    )


async def create_portal_session(customer_id: str, return_url: str | None = None) -> str:
    kwargs: dict = {"customer_id": customer_id}
    if return_url:
        kwargs["return_url"] = return_url

    resp = await dodo_client.customers.customer_portal.create(**kwargs)
    return resp.link


def _customer_id(data) -> str:
    customer_obj = getattr(data, "customer", None)
    if customer_obj:
        return getattr(customer_obj, "customer_id", "") or ""
    return ""


async def _set_subscription_status(
    db: AsyncSession, data, new_status: str, event_ts: datetime
) -> None:
    subscription_id: str = getattr(data, "subscription_id", None) or ""
    if not subscription_id:
        return

    customer_id = _customer_id(data)
    sub = await sub_crud.find_by_billing_ids(
        db, subscription_id=subscription_id, dodo_customer_id=customer_id
    )
    if sub is None:
        return

    # reject stale/out-of-order deliveries
    if sub.last_billing_event_at and event_ts < sub.last_billing_event_at:
        logger.info(f"Ignoring stale event for sub={subscription_id} (ts={event_ts})")
        return

    sub.subscription_id = subscription_id
    sub.subscription_status = new_status
    product_id: str = getattr(data, "product_id", None) or ""
    if product_id:
        sub.plan = product_id

    # store dodo customer id, so billing portal works for them, hereafter
    if customer_id and not sub.dodo_customer_id:
        sub.dodo_customer_id = customer_id

    # set trail window if enabled on checkout (dodo includes if so)
    trial_days: int = getattr(data, "trial_period_days", None) or 0
    if trial_days and new_status == "active":
        sub.trial_ends_at = _utcnow() + timedelta(days=trial_days)

    sub.last_billing_event_at = event_ts
    await db.flush()


async def _sync_from_updated(db: AsyncSession, data, event_ts: datetime) -> None:
    subscription_id: str = getattr(data, "subscription_id", None) or ""
    if not subscription_id:
        return

    _status_map = {
        "active": "active",
        "on_hold": "paused",
        "cancelled": "cancelled",
        "failed": "failed",
        "expired": "cancelled",
    }
    new_status = _status_map.get(getattr(data, "status", None) or "")
    if not new_status:
        return

    customer_id = _customer_id(data)
    sub = await sub_crud.find_by_billing_ids(
        db, subscription_id=subscription_id, dodo_customer_id=customer_id
    )
    if sub is None:
        return

    if sub.last_billing_event_at and event_ts < sub.last_billing_event_at:
        logger.info(f"Ignoring stale event for sub={subscription_id} (ts={event_ts})")
        return

    if sub.subscription_status != new_status:
        sub.subscription_status = new_status
    if customer_id and not sub.dodo_customer_id:
        sub.dodo_customer_id = customer_id

    sub.last_billing_event_at = event_ts
    await db.flush()


async def process_billing_event(db: AsyncSession, event: UnwrapWebhookEvent) -> None:
    data = event.data
    ts = event.timestamp
    event_ts = ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)

    match event.type:
        case "subscription.active" | "subscription.renewed":
            await _set_subscription_status(db, data, "active", event_ts)
        case "subscription.on_hold":
            await _set_subscription_status(db, data, "paused", event_ts)
        case "subscription.cancelled" | "subscription.expired":
            await _set_subscription_status(db, data, "cancelled", event_ts)
        case "subscription.failed":
            await _set_subscription_status(db, data, "failed", event_ts)
        case "subscription.updated":
            await _sync_from_updated(db, data, event_ts)
        case "payment.succeeded":
            logger.debug(
                f"payment.succeeded received "
                f"(sub={getattr(data, 'subscription_id', None)}, "
                f"cust={getattr(getattr(data, 'customer', None), 'customer_id', None)})"
            )
            # Payment object with amount/currency, etc
            # may want to do something with it in inheriting projects
        case _:
            logger.debug(f"Unknown (ignored) event type: {event.type}")
