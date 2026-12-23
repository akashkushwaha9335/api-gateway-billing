from django.conf import settings
from django.db import models


class Plan(models.Model):
    name = models.CharField(max_length=50, unique=True)
    price_per_month = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    requests_per_day = models.PositiveIntegerField()
    requests_per_minute = models.PositiveIntegerField()
    bulk_access = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Subscription(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        CANCELLED = "cancelled", "Cancelled"
        EXPIRED = "expired", "Expired"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="subscription",
    )
    plan = models.ForeignKey(
        Plan,
        on_delete=models.PROTECT,
        related_name="subscriptions",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.ACTIVE,
    )
    start_date = models.DateTimeField(auto_now_add=True)
    end_date = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.user.username} - {self.plan.name} ({self.status})"

class Invoice(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PAID = "paid", "Paid"
        FAILED = "failed", "Failed"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="invoices",
    )
    plan_name = models.CharField(max_length=50)
    period_start = models.DateField()
    period_end = models.DateField()
    total_requests = models.PositiveIntegerField(default=0)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    gateway_order_id = models.CharField(max_length=64, blank=True, default="", db_index=True)
    gateway_session_id = models.CharField(max_length=500, blank=True, default="")

    class Meta:
        ordering = ["-period_start", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "period_start"],
                name="unique_invoice_per_user_month",
            ),
        ]

    def __str__(self):
        return f"Invoice {self.id} - {self.user.username} - {self.period_start:%b %Y} - Rs.{self.amount} ({self.status})"
    