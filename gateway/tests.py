from datetime import timedelta
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from billing.models import Subscription
from config.factories import LOCMEM_CACHES, make_plan, make_user_with_key

from .models import Pincode, UsageLog

PINCODE_URL = "/api/pincode/110001/"
FIXED_NOW = 60 * 28_333_333 + 10


@override_settings(CACHES=LOCMEM_CACHES)
class GatewayTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        Pincode.objects.create(
            code="110001",
            office_name="Connaught Place",
            district="New Delhi",
            state="Delhi",
        )

        patcher = patch("gateway.throttling.time")
        self.clock = patcher.start()
        self.clock.time.return_value = FIXED_NOW
        self.addCleanup(patcher.stop)

    def call(self, raw_key, url=PINCODE_URL):
        return self.client.get(url, HTTP_X_API_KEY=raw_key)


class PincodeApiTests(GatewayTestCase):
    def test_valid_key_returns_pincode_data(self):
        user, api_key, raw_key = make_user_with_key("alice")

        response = self.call(raw_key)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "pincode": "110001",
                "office_name": "Connaught Place",
                "district": "New Delhi",
                "state": "Delhi",
            },
        )

    def test_unknown_pincode_gives_404(self):
        user, api_key, raw_key = make_user_with_key("alice")

        response = self.call(raw_key, "/api/pincode/999999/")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"error": "Pincode not found."})

    def test_missing_key_gives_401(self):
        response = self.client.get(PINCODE_URL)

        self.assertEqual(response.status_code, 401)

    def test_wrong_key_gives_401(self):
        response = self.call("sk_wrong_key")

        self.assertEqual(response.status_code, 401)

    def test_user_without_subscription_gets_403(self):
        user, api_key, raw_key = make_user_with_key("bob", subscribe=False)

        response = self.call(raw_key)

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            response.json()["detail"],
            "No active subscription. Please subscribe to a plan.",
        )

    def test_cancelled_subscription_gets_403(self):
        user, api_key, raw_key = make_user_with_key("carol")
        subscription = user.subscription
        subscription.status = Subscription.Status.CANCELLED
        subscription.save()

        response = self.call(raw_key)

        self.assertEqual(response.status_code, 403)

    def test_expired_subscription_gets_403(self):
        user, api_key, raw_key = make_user_with_key("dave")
        subscription = user.subscription
        subscription.end_date = timezone.now() - timedelta(days=1)
        subscription.save()

        response = self.call(raw_key)

        self.assertEqual(response.status_code, 403)

    def test_future_end_date_still_works(self):
        user, api_key, raw_key = make_user_with_key("erin")
        subscription = user.subscription
        subscription.end_date = timezone.now() + timedelta(days=1)
        subscription.save()

        response = self.call(raw_key)

        self.assertEqual(response.status_code, 200)


class RateLimitTests(GatewayTestCase):
    def test_minute_limit_blocks_extra_requests(self):
        plan = make_plan("Tiny", per_day=100, per_minute=2)
        user, api_key, raw_key = make_user_with_key("alice", plan)

        first = self.call(raw_key)
        second = self.call(raw_key)
        third = self.call(raw_key)

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(third.status_code, 429)
        self.assertEqual(third["Retry-After"], "50")
        self.assertIn("throttled", third.json()["detail"])

    def test_limit_resets_in_the_next_minute(self):
        plan = make_plan("Tiny", per_day=100, per_minute=2)
        user, api_key, raw_key = make_user_with_key("alice", plan)

        self.call(raw_key)
        self.call(raw_key)
        blocked = self.call(raw_key)
        self.clock.time.return_value = FIXED_NOW + 60
        allowed_again = self.call(raw_key)

        self.assertEqual(blocked.status_code, 429)
        self.assertEqual(allowed_again.status_code, 200)

    def test_daily_limit_blocks_extra_requests(self):
        plan = make_plan("Daily", per_day=2, per_minute=100)
        user, api_key, raw_key = make_user_with_key("alice", plan)

        self.call(raw_key)
        self.call(raw_key)
        third = self.call(raw_key)

        self.assertEqual(third.status_code, 429)
        self.assertEqual(third["Retry-After"], str(86400 - int(FIXED_NOW % 86400)))

    def test_blocked_requests_do_not_use_daily_quota(self):
        plan = make_plan("Strict", per_day=2, per_minute=1)
        user, api_key, raw_key = make_user_with_key("alice", plan)

        results = []
        results.append(self.call(raw_key).status_code)
        results.append(self.call(raw_key).status_code)
        self.clock.time.return_value = FIXED_NOW + 60
        results.append(self.call(raw_key).status_code)
        self.clock.time.return_value = FIXED_NOW + 120
        results.append(self.call(raw_key).status_code)

        self.assertEqual(results, [200, 429, 200, 429])

    def test_limits_are_per_user(self):
        plan = make_plan("Shared", per_day=100, per_minute=1)
        alice, alice_key, alice_raw = make_user_with_key("alice", plan)
        bob, bob_key, bob_raw = make_user_with_key("bob", plan)

        alice_first = self.call(alice_raw)
        alice_second = self.call(alice_raw)
        bob_first = self.call(bob_raw)

        self.assertEqual(alice_first.status_code, 200)
        self.assertEqual(alice_second.status_code, 429)
        self.assertEqual(bob_first.status_code, 200)


class UsageLogTests(GatewayTestCase):
    def test_authenticated_request_is_logged(self):
        user, api_key, raw_key = make_user_with_key("alice")

        self.call(raw_key)

        log = UsageLog.objects.get()
        self.assertEqual(log.user, user)
        self.assertEqual(log.api_key, api_key)
        self.assertEqual(log.method, "GET")
        self.assertEqual(log.status_code, 200)
        self.assertTrue(log.endpoint.startswith("api/pincode/"))
        self.assertGreaterEqual(log.response_time_ms, 0)

    def test_not_found_request_is_logged_with_404(self):
        user, api_key, raw_key = make_user_with_key("alice")

        self.call(raw_key, "/api/pincode/999999/")

        self.assertEqual(UsageLog.objects.get().status_code, 404)

    def test_throttled_request_is_logged_with_429(self):
        plan = make_plan("Tiny", per_day=100, per_minute=1)
        user, api_key, raw_key = make_user_with_key("alice", plan)

        self.call(raw_key)
        self.call(raw_key)

        statuses = list(
            UsageLog.objects.order_by("id").values_list("status_code", flat=True)
        )
        self.assertEqual(statuses, [200, 429])

    def test_unauthenticated_requests_are_not_logged(self):
        self.client.get(PINCODE_URL)
        self.call("sk_wrong_key")

        self.assertEqual(UsageLog.objects.count(), 0)

    def test_billing_calls_are_not_logged(self):
        user, api_key, raw_key = make_user_with_key("alice")

        response = self.call(raw_key, "/api/billing/invoices/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(UsageLog.objects.count(), 0)


class LoadPincodesCommandTests(TestCase):
    def run_command(self, path):
        out = StringIO()
        call_command("load_pincodes", str(path), stdout=out)
        return out.getvalue()

    def test_loads_valid_rows_and_skips_bad_ones(self):
        rows = [
            "pincode,office_name,district,state",
            "110001,Connaught Place,New Delhi,Delhi",
            "110002,Darya Ganj,New Delhi,Delhi",
            "12345,Too Short,Nowhere,Nowhere",
            "abcdef,Not Digits,Nowhere,Nowhere",
        ]

        with TemporaryDirectory() as folder:
            csv_path = Path(folder) / "pincodes.csv"
            csv_path.write_text("\n".join(rows) + "\n", encoding="utf-8")
            first = self.run_command(csv_path)
            second = self.run_command(csv_path)

        self.assertIn("Created: 2, Skipped: 2", first)
        self.assertIn("Created: 0, Skipped: 4", second)
        self.assertEqual(Pincode.objects.count(), 2)