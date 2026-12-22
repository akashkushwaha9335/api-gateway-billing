from django.utils import timezone
from rest_framework.permissions import BasePermission

from .models import Subscription


class HasActiveSubscription(BasePermission):
    message = "No active subscription. Please subscribe to a plan."

    def has_permission(self, request, view):
        user = request.user

        try:
            sub = user.subscription
        except Subscription.DoesNotExist:
            return False

        if sub.status != Subscription.Status.ACTIVE:
            return False

        if sub.end_date is not None and sub.end_date < timezone.now():
            return False

        if not sub.plan.is_active:
            return False

        return True