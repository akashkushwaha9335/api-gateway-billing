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