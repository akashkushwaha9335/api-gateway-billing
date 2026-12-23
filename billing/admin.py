from django.contrib import admin

from .models import Invoice, Plan, Subscription


@admin.register(Plan)
class PlanAdmin(admin.ModelAdmin):
    list_display = ("name", "price_per_month", "requests_per_day", "requests_per_minute", "bulk_access", "is_active")


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ("user", "plan", "status", "start_date", "end_date")
    list_filter = ("status", "plan")


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "plan_name", "period_start", "total_requests", "amount", "status")
    list_filter = ("status", "period_start")
    search_fields = ("user__username",)
    readonly_fields = (
        "user",
        "plan_name",
        "period_start",
        "period_end",
        "total_requests",
        "amount",
        "created_at",
        "paid_at",
        "gateway_order_id",
        "gateway_session_id",
    )

    def has_add_permission(self, request):
        return False