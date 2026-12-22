from django.db import models


class Pincode(models.Model):
    code = models.CharField(max_length=6, unique=True)
    office_name = models.CharField(max_length=150)
    district = models.CharField(max_length=100)
    state = models.CharField(max_length=100)

    def __str__(self):
        return f"{self.code} - {self.office_name}"
