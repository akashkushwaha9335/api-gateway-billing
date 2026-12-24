from io import StringIO

from celery import shared_task
from django.core.management import call_command


@shared_task
def generate_monthly_invoices(year=None, month=None):
    out = StringIO()
    call_command(
        "generate_invoices",
        year=year,
        month=month,
        stdout=out,
        no_color=True,
    )
    return out.getvalue().strip()