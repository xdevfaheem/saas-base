from fastapi import APIRouter, Depends, HTTPException, Request, status
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

import app.services.billing as billing_svc
from app.api.deps import get_current_user, require_admin
from app.api.schemas.billing import (
    CheckoutRequest,
    CheckoutResponse,
    PortalResponse,
    SubscriptionStatus,
)
from app.core.redis import redis_client
from app.db.crud import org as org_crud
from app.db.models.user import User
from app.db.session import get_db

router = APIRouter(prefix="/billing", tags=["Billing"])


@router.get(
    "/subscription",
    response_model=SubscriptionStatus,
    summary="Get subscription status",
    description="Returns the current subscription state for the caller's organisation.",
)
async def get_subscription(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SubscriptionStatus:
    org = await org_crud.get_by_id(db, user.org_id)
    return SubscriptionStatus(
        status=org.subscription_status,
        plan=org.plan,
        subscription_id=org.subscription_id,
        trial_ends_at=org.trial_ends_at,
    )


@router.post(
    "/checkout",
    response_model=CheckoutResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create checkout session",
    description=(
        "Creates a Dodo Payments hosted checkout session for the caller's org. "
        "Requires admin role. The product_id corresponds to the product configured in the Dodo dashboard."
    ),
)
async def create_checkout(
    payload: CheckoutRequest,
    user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> CheckoutResponse:
    org = await org_crud.get_by_id(db, user.org_id)

    # block duplicate/parallel subscription checkouts
    if org.subscription_id and org.subscription_status in {"active", "paused"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Organisation already has an active subscription. Use the billing portal to manage it.",
        )

    checkout_url = await billing_svc.create_checkout(
        customer_email=user.email,
        customer_name=org.name,
        product_id=payload.product_id,
        return_url=payload.return_url,
        cancel_url=payload.cancel_url,
    )

    return CheckoutResponse(checkout_url=checkout_url)


@router.post(
    "/cancel",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Cancel active subscription",
    description="Cancels the organisation's active subscription immediately. Requires admin role.",
)
async def cancel_subscription(
    user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> None:
    org = await org_crud.get_by_id(db, user.org_id)

    if not org.subscription_id:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "No active subscription to cancel.",
        )

    # status update will be handed by webhook
    await billing_svc.cancel_subscription(org.subscription_id)
    await db.flush()


@router.get(
    "/portal",
    response_model=PortalResponse,
    summary="Get customer portal URL",
    description=(
        "Creates a short-lived Dodo Payments customer portal session and returns the URL. "
        "The portal allows users to self-serve: update payment method, view invoices, "
        "and cancel their subscription directly. Any authenticated org member can request it. "
        "Returns HTTP 400 if the org has no Dodo customer yet (i.e. has never checked out)."
    ),
)
async def get_portal(
    return_url: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PortalResponse:
    org = await org_crud.get_by_id(db, user.org_id)

    if not org.dodo_customer_id:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "No billing customer exists for this organisation yet. Complete a checkout first.",
        )

    portal_url = await billing_svc.create_portal_session(
        customer_id=org.dodo_customer_id,
        return_url=return_url,
    )
    return PortalResponse(portal_url=portal_url)


@router.post(
    "/webhook",
    status_code=status.HTTP_200_OK,
    summary="Dodo Payments webhook handler",
    description=(
        "Receives webhook events from Dodo Payments and updates the organisation's "
        "billing state. Signature is verified before processing."
    ),
)
async def billing_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:

    webhook_id = request.headers.get("webhook-id", "")
    webhook_signature = request.headers.get("webhook-signature", "")
    webhook_timestamp = request.headers.get("webhook-timestamp", "")

    if not webhook_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Missing webhook-id")

    # signature verification
    raw_body: bytes = await request.body()
    payload_str: str = raw_body.decode("utf-8")
    try:
        event = billing_svc.dodo_client.webhooks.unwrap(
            payload_str,
            headers={
                "webhook-id": webhook_id,
                "webhook-signature": webhook_signature,
                "webhook-timestamp": webhook_timestamp,
            },
        )
    except Exception:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid webhook signature")

    # idempotency check via redis (atomic), claim/release pattern
    # claim with nx +  short ttl before processing, delete on failure (so retries are retried),
    # extend TTL on success (so retries become no-ops).
    # checking webhook-id to prevent duplicate processing (prone to happen coz of dodo retries)
    key = f"dodo:webhook:{webhook_id}"
    claimed = await redis_client.set(key, "processing", ex=120, nx=True)
    if not claimed:
        return {"received": True}

    # event processing
    try:
        await billing_svc.process_billing_event(db, event)
        await redis_client.set(key, "done", ex=60 * 60 * 24)
        logger.info(f"Successfully processed event: {event.type} ({webhook_id})")
    except Exception as e:
        await redis_client.delete(key)
        logger.error(f"Error processing webhook {webhook_id}: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail="Internal server error")

    return {"received": True}
