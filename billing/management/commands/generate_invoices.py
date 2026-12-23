import calendar
from datetime import date, datetime, time, timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from billing.models import Invoice, Subscription
from gateway.models import UsageLog


class Command(BaseCommand):
    help = "Generate monthly invoices for all active subscriptions"

    def add_arguments(self, parser):
        parser.add_argument("--year", type=int, help="Billing year, e.g. 2026")
        parser.add_argument("--month", type=int, help="Billing month number, 1-12")

    def handle(self, *args, **options):
        year = options["year"]
        month = options["month"]

        if (year is None) != (month is None):
            raise CommandError("Give both --year and --month, or neither.")

        if year is None:
            first_of_this_month = timezone.localdate().replace(day=1)
            last_of_prev_month = first_of_this_month - timedelta(days=1)
            year = last_of_prev_month.year
            month = last_of_prev_month.month

        if not 1 <= month <= 12:
            raise CommandError("--month must be between 1 and 12.")

        last_day = calendar.monthrange(year, month)[1]
        period_start = date(year, month, 1)
        period_end = date(year, month, last_day)

        start_dt = timezone.make_aware(datetime.combine(period_start, time.min))
        end_dt = timezone.make_aware(
            datetime.combine(period_end + timedelta(days=1), time.min)
        )

        subscriptions = Subscription.objects.select_related("user", "plan").filter(
            status=Subscription.Status.ACTIVE,
            start_date__lt=end_dt,
        )

        created = 0
        skipped = 0

        for sub in subscriptions:
            total_requests = UsageLog.objects.filter(
                user=sub.user,
                timestamp__gte=start_dt,
                timestamp__lt=end_dt,
                status_code__lt=400,
            ).count()

            amount = sub.plan.price_per_month
            is_free = amount == 0

            _, was_created = Invoice.objects.get_or_create(
                user=sub.user,
                period_start=period_start,
                defaults={
                    "plan_name": sub.plan.name,
                    "period_end": period_end,
                    "total_requests": total_requests,
                    "amount": amount,
                    "status": Invoice.Status.PAID if is_free else Invoice.Status.PENDING,
                    "paid_at": timezone.now() if is_free else None,
                },
            )

            if was_created:
                created += 1
            else:
                skipped += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Invoices for {year}-{month:02d}: created {created}, skipped {skipped}"
            )
        )