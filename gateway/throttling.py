import time

from django.core.cache import cache
from rest_framework.throttling import BaseThrottle


def hit_counter(key, timeout):
    cache.add(key, 0, timeout)
    try:
        return cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout)
        return 1


class PlanRateThrottle(BaseThrottle):
    def __init__(self):
        self.wait_seconds = None

    def allow_request(self, request, view):
        user = request.user
        plan = user.subscription.plan

        now = time.time()
        minute_bucket = int(now // 60)
        day_bucket = int(now // 86400)

        minute_key = f"rl:{user.id}:min:{minute_bucket}"
        day_key = f"rl:{user.id}:day:{day_bucket}"

        minute_count = hit_counter(minute_key, 120)
        if minute_count > plan.requests_per_minute:
            self.wait_seconds = 60 - int(now % 60)
            return False

        day_count = hit_counter(day_key, 90000)
        if day_count > plan.requests_per_day:
            self.wait_seconds = 86400 - int(now % 86400)
            return False

        return True

    def wait(self):
        return self.wait_seconds