from django.contrib import admin

from .models import Pincode, UsageLog


@admin.register(Pincode)
class PincodeAdmin(admin.ModelAdmin):
    list_display = ("code", "office_name", "district", "state")
    search_fields = ("code", "office_name", "district")


@admin.register(UsageLog)
class UsageLogAdmin(admin.ModelAdmin):
    list_display = ("timestamp", "user", "endpoint", "method", "status_code", "response_time_ms")
    list_filter = ("status_code", "method")
    search_fields = ("user__username", "endpoint")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False