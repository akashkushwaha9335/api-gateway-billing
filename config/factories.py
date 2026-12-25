from decimal import Decimal

from django.contrib.auth import get_user_model

from accounts.models import APIKey
from billing.models import Plan, Subscription

User = get_user_model()

LOCMEM_CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
    }
}


def make_plan(name="Free", price="0", per_day=100, per_minute=10, is_active=True):
    return Plan.objects.create(
        name=name,
        price_per_month=Decimal(price),
        requests_per_day=per_day,
        requests_per_minute=per_minute,
        is_active=is_active,
    )


def make_user_with_key(username="alice", plan=None, subscribe=True):
    user = User.objects.create_user(username=username, password="pass12345")
    if subscribe:
        if plan is None:
            plan = make_plan(name=f"Plan-{username}")
        Subscription.objects.create(user=user, plan=plan)
    api_key, raw_key = APIKey.create_for_user(user, "test key")
    return user, api_key, raw_key