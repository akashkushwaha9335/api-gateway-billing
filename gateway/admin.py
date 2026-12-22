
from django.contrib import admin

from .models import Pincode


@admin.register(Pincode)
class PincodeAdmin(admin.ModelAdmin):
    list_display = ("code", "office_name", "district", "state")
    search_fields = ("code", "office_name", "district")