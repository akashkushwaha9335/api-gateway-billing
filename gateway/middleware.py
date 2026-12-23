import logging
import time

from accounts.models import APIKey

from .models import UsageLog

logger = logging.getLogger(__name__)


class UsageLogMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        start = time.monotonic()
        response = self.get_response(request)

        if request.path.startswith("/api/") and not request.path.startswith("/api/billing/"):
            self.record(request, response, start)

        return response

    def record(self, request, response, start):
        user = getattr(request, "user", None)
        api_key = getattr(request, "auth", None)

        if user is None or not user.is_authenticated:
            return
        if not isinstance(api_key, APIKey):
            return

        match = request.resolver_match
        endpoint = match.route if match else request.path

        try:
            UsageLog.objects.create(
                user=user,
                api_key=api_key,
                endpoint=endpoint[:200],
                method=request.method,
                status_code=response.status_code,
                response_time_ms=int((time.monotonic() - start) * 1000),
            )
        except Exception:
            logger.exception("Failed to write usage log")