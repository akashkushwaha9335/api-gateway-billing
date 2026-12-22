import csv

from django.core.management.base import BaseCommand

from gateway.models import Pincode


class Command(BaseCommand):
    help = "Load pincodes from a CSV file into the database"

    def add_arguments(self, parser):
        parser.add_argument("csv_path", type=str, help="Path to the CSV file")

    def handle(self, *args, **options):
        csv_path = options["csv_path"]
        created = 0
        skipped = 0

        with open(csv_path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                code = row["pincode"].strip()
                if len(code) != 6 or not code.isdigit():
                    skipped += 1
                    continue
                _, was_created = Pincode.objects.get_or_create(
                    code=code,
                    defaults={
                        "office_name": row["office_name"].strip(),
                        "district": row["district"].strip(),
                        "state": row["state"].strip(),
                    },
                )
                if was_created:
                    created += 1
                else:
                    skipped += 1

        self.stdout.write(
            self.style.SUCCESS(f"Done. Created: {created}, Skipped: {skipped}")
        )