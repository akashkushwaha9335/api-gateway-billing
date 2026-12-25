from datetime import date, datetime
from decimal import Decimal
from io import StringIO
from unittest.mock import Mock, patch

from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from config.celery import app as celery_app
from config.factories import make_plan, make_user_with_key
from gateway.models import UsageLog

from .models import Invoice, Subscription
from .tasks import generate_monthly_invoices


def at(year, month, day):
    return timezone.make_aware(datetime(year, month, day, 12, 0))


def add_log(user, api_key, when, status_code=200):
    log = UsageLog.objects.create(
        user=user,
        api_key=api_key,
        endpoint="api/pincode/<str:code>/",
        method="GET",
        status_code=status_code,
        response_time_ms=5,
    )
    UsageLog.objects.filter(pk=log.pk).update(timestamp=when)
    return log


def set_start(subscription, when):
    Subscription.objects.filter(pk=subscription.pk).update(start_date=when)


class GenerateInvoicesTests(TestCase):
    def setUp(self):
        self.pro = make_plan("Pro", price="499.00", per_day=10000, per_minute=100)
        self.user, self.key, self.raw = make_user_with_key("billed", self.pro)
        self.subscription = self.user.subscription
        set_start(self.subscription, at(2020, 1, 15))

    def generate(self, **options):
        out = StringIO()
        call_command("generate_invoices", stdout=out, **options)
        return out.getvalue()

    def test_counts_only_successful_requests_of_that_month(self):
        add_log(self.user, self.key, at(2020, 3, 5), 200)
        add_log(self.user, self.key, at(2020, 3, 10), 200)
        add_log(self.user, self.key, at(2020, 3, 11), 404)
        add_log(self.user, self.key, at(2020, 3, 12), 429)
        add_log(self.user, self.key, at(2020, 2, 20), 200)
        add_log(self.user, self.key, at(2020, 4, 2), 200)

        self.generate(year=2020, month=3)

        invoice = Invoice.objects.get(user=self.user)
        self.assertEqual(invoice.period_start, date(2020, 3, 1))
        self.assertEqual(invoice.period_end, date(2020, 3, 31))
        self.assertEqual(invoice.total_requests, 2)
        self.assertEqual(invoice.amount, Decimal("499.00"))
        self.assertEqual(invoice.plan_name, "Pro")
        self.assertEqual(invoice.status, Invoice.Status.PENDING)
        self.assertIsNone(invoice.paid_at)

    def test_free_plan_invoice_is_marked_paid(self):
        free_user, free_key, free_raw = make_user_with_key("freebie")
        set_start(free_user.subscription, at(2020, 1, 15))

        self.generate(year=2020, month=3)

        invoice = Invoice.objects.get(user=free_user)
        self.assertEqual(invoice.amount, Decimal("0"))
        self.assertEqual(invoice.status, Invoice.Status.PAID)
        self.assertIsNotNone(invoice.paid_at)

    def test_running_twice_does_not_duplicate_invoices(self):
        first = self.generate(year=2020, month=3)
        second = self.generate(year=2020, month=3)

        self.assertIn("created 1, skipped 0", first)
        self.assertIn("created 0, skipped 1", second)
        self.assertEqual(Invoice.objects.filter(user=self.user).count(), 1)

    def test_subscription_started_later_gets_no_invoice(self):
        set_start(self.subscription, at(2020, 5, 10))

        output = self.generate(year=2020, month=3)

        self.assertIn("created 0, skipped 0", output)
        self.assertEqual(Invoice.objects.count(), 0)

    def test_cancelled_subscription_is_not_billed(self):
        Subscription.objects.filter(pk=self.subscription.pk).update(
            status=Subscription.Status.CANCELLED
        )

        self.generate(year=2020, month=3)

        self.assertEqual(Invoice.objects.count(), 0)

    def test_invoice_keeps_a_snapshot_of_the_plan(self):
        self.generate(year=2020, month=3)

        self.pro.name = "Pro Max"
        self.pro.price_per_month = Decimal("999.00")
        self.pro.save()

        invoice = Invoice.objects.get(user=self.user)
        self.assertEqual(invoice.plan_name, "Pro")
        self.assertEqual(invoice.amount, Decimal("499.00"))

    def test_invalid_input_raises_command_error(self):
        with self.assertRaises(CommandError):
            self.generate(year=2020, month=13)
        with self.assertRaises(CommandError):
            self.generate(year=2020)

    def test_default_is_previous_month_across_year_end(self):
        with patch("django.utils.timezone.localdate", return_value=date(2026, 1, 15)):
            output = self.generate()

        self.assertIn("2025-12", output)
        invoice = Invoice.objects.get(user=self.user)
        self.assertEqual(invoice.period_start, date(2025, 12, 1))


class MonthlyInvoiceTaskTests(TestCase):
    def test_task_generates_invoices_and_returns_summary(self):
        pro = make_plan("Pro", price="499.00")
        user, key, raw = make_user_with_key("taskuser", pro)
        set_start(user.subscription, at(2020, 1, 15))

        result = generate_monthly_invoices(2020, 3)

        self.assertIn("created 1", result)
        self.assertEqual(Invoice.objects.count(), 1)

    def test_beat_schedule_runs_once_a_month(self):
        entry = celery_app.conf.beat_schedule["generate-monthly-invoices"]
        schedule = entry["schedule"]

        self.assertEqual(entry["task"], "billing.tasks.generate_monthly_invoices")
        self.assertEqual(schedule.minute, {0})
        self.assertEqual(schedule.hour, {2})
        self.assertEqual(schedule.day_of_month, {1})


def fake_response(status_code=200, data=None):
    response = Mock()
    response.status_code = status_code
    response.json.return_value = data if data is not None else {}
    response.text = ""
    return response


CASHFREE_TEST_SETTINGS = {
    "CASHFREE_APP_ID": "test_id",
    "CASHFREE_SECRET_KEY": "test_secret",
    "CASHFREE_BASE_URL": "https://sandbox.example.test/pg",
}


@override_settings(**CASHFREE_TEST_SETTINGS)
class PaymentApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        pro = make_plan("Pro", price="499.00")
        self.user, self.key, self.raw = make_user_with_key("payer", pro)
        self.other, self.other_key, self.other_raw = make_user_with_key("other")
        self.invoice = Invoice.objects.create(
            user=self.user,
            plan_name="Pro",
            period_start=date(2026, 12, 1),
            period_end=date(2026, 12, 31),
            total_requests=0,
            amount=Decimal("499.00"),
        )

    def post(self, url, raw=None):
        return self.client.post(url, HTTP_X_API_KEY=raw or self.raw)

    def pay_url(self):
        return f"/api/billing/invoices/{self.invoice.id}/pay/"

    def verify_url(self):
        return f"/api/billing/invoices/{self.invoice.id}/verify/"

    def start_order(self):
        self.invoice.gateway_order_id = "inv-test-123"
        self.invoice.gateway_session_id = "session_abc"
        self.invoice.save()

    def test_list_shows_only_own_invoices(self):
        Invoice.objects.create(
            user=self.other,
            plan_name="Free",
            period_start=date(2026, 12, 1),
            period_end=date(2026, 12, 31),
            amount=Decimal("0.00"),
        )

        response = self.client.get(
            "/api/billing/invoices/", HTTP_X_API_KEY=self.raw
        )

        data = response.json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["id"], self.invoice.id)
        self.assertEqual(data[0]["amount"], "499.00")
        self.assertEqual(data[0]["status"], "pending")

    def test_pay_creates_a_cashfree_order(self):
        with patch("billing.views.requests.post") as mock_post:
            mock_post.return_value = fake_response(
                200, {"payment_session_id": "session_abc"}
            )
            response = self.post(self.pay_url())

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.invoice.refresh_from_db()
        self.assertEqual(data["payment_session_id"], "session_abc")
        self.assertEqual(data["amount"], "499.00")
        self.assertEqual(data["order_id"], self.invoice.gateway_order_id)
        self.assertTrue(
            self.invoice.gateway_order_id.startswith(f"inv{self.invoice.id}-")
        )
        self.assertEqual(
            mock_post.call_args.args[0], "https://sandbox.example.test/pg/orders"
        )
        sent = mock_post.call_args.kwargs
        self.assertEqual(sent["json"]["order_amount"], 499.0)
        self.assertEqual(sent["json"]["order_currency"], "INR")
        self.assertEqual(sent["headers"]["x-client-id"], "test_id")
        self.assertNotIn("test_secret", response.content.decode())

    def test_pay_reuses_the_existing_order(self):
        with patch("billing.views.requests.post") as mock_post:
            mock_post.return_value = fake_response(
                200, {"payment_session_id": "session_abc"}
            )
            first = self.post(self.pay_url())
            second = self.post(self.pay_url())

        self.assertEqual(mock_post.call_count, 1)
        self.assertEqual(first.json()["order_id"], second.json()["order_id"])

    def test_pay_other_users_invoice_gives_404(self):
        response = self.post(self.pay_url(), self.other_raw)

        self.assertEqual(response.status_code, 404)

    def test_pay_already_paid_invoice_gives_400(self):
        self.invoice.status = Invoice.Status.PAID
        self.invoice.save()

        response = self.post(self.pay_url())

        self.assertEqual(response.status_code, 400)

    def test_pay_amount_below_one_rupee_gives_400(self):
        self.invoice.amount = Decimal("0.50")
        self.invoice.save()

        response = self.post(self.pay_url())

        self.assertEqual(response.status_code, 400)

    def test_pay_gateway_error_gives_502_and_saves_nothing(self):
        with patch("billing.views.requests.post") as mock_post:
            mock_post.return_value = fake_response(500, {"message": "boom"})
            response = self.post(self.pay_url())

        self.invoice.refresh_from_db()
        self.assertEqual(response.status_code, 502)
        self.assertEqual(self.invoice.gateway_order_id, "")

    @override_settings(CASHFREE_APP_ID="", CASHFREE_SECRET_KEY="")
    def test_pay_without_gateway_keys_gives_503(self):
        with patch("billing.views.requests.post") as mock_post:
            response = self.post(self.pay_url())

        self.assertEqual(response.status_code, 503)
        mock_post.assert_not_called()

    def test_user_without_active_subscription_can_still_pay(self):
        Subscription.objects.filter(user=self.user).update(
            status=Subscription.Status.CANCELLED
        )

        with patch("billing.views.requests.post") as mock_post:
            mock_post.return_value = fake_response(
                200, {"payment_session_id": "session_abc"}
            )
            response = self.post(self.pay_url())

        self.assertEqual(response.status_code, 200)

    def test_verify_before_payment_started_gives_400(self):
        response = self.post(self.verify_url())

        self.assertEqual(response.status_code, 400)

    def test_verify_unpaid_order_gives_402(self):
        self.start_order()

        with patch("billing.views.requests.get") as mock_get:
            mock_get.return_value = fake_response(200, {"order_status": "ACTIVE"})
            response = self.post(self.verify_url())

        self.invoice.refresh_from_db()
        self.assertEqual(response.status_code, 402)
        self.assertEqual(response.json()["order_status"], "ACTIVE")
        self.assertEqual(self.invoice.status, Invoice.Status.PENDING)
        self.assertEqual(
            mock_get.call_args.args[0],
            "https://sandbox.example.test/pg/orders/inv-test-123",
        )

    def test_verify_paid_order_marks_invoice_paid(self):
        self.start_order()

        with patch("billing.views.requests.get") as mock_get:
            mock_get.return_value = fake_response(200, {"order_status": "PAID"})
            response = self.post(self.verify_url())

        self.invoice.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.invoice.status, Invoice.Status.PAID)
        self.assertIsNotNone(self.invoice.paid_at)

    def test_verify_already_paid_invoice_skips_the_gateway(self):
        self.start_order()
        self.invoice.status = Invoice.Status.PAID
        self.invoice.save()

        with patch("billing.views.requests.get") as mock_get:
            response = self.post(self.verify_url())

        self.assertEqual(response.status_code, 200)
        mock_get.assert_not_called()

    def test_verify_other_users_invoice_gives_404(self):
        self.start_order()

        response = self.post(self.verify_url(), self.other_raw)

        self.assertEqual(response.status_code, 404)

    def test_verify_gateway_error_gives_502_and_keeps_invoice_pending(self):
        self.start_order()

        with patch("billing.views.requests.get") as mock_get:
            mock_get.return_value = fake_response(500, {"message": "boom"})
            response = self.post(self.verify_url())

        self.invoice.refresh_from_db()
        self.assertEqual(response.status_code, 502)
        self.assertEqual(self.invoice.status, Invoice.Status.PENDING)