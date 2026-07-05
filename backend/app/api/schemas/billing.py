from datetime import datetime

from pydantic import BaseModel


class SubscriptionStatus(BaseModel):
    status: str | None
    plan: str | None
    subscription_id: str | None
    trial_ends_at: datetime | None


class CheckoutRequest(BaseModel):
    product_id: str
    return_url: str
    cancel_url: str | None = None


class CheckoutResponse(BaseModel):
    checkout_url: str


class PortalResponse(BaseModel):
    portal_url: str
