from django.contrib import admin
from .models import Plan


@admin.register(Plan)
class PlanAdmin(admin.ModelAdmin):
    list_display = ("name", "price_per_month", "requests_per_day", "requests_per_minute", "bulk_access", "is_active")