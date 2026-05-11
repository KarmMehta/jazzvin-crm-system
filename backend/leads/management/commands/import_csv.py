"""
Import LinkedIn URLs from a CSV file.

Usage:
    python manage.py import_csv /path/to/sample.csv
"""
from __future__ import annotations

import csv
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from leads.models import ActivityLog, Lead


class Command(BaseCommand):
    help = "Import LinkedIn URLs from a CSV file with a single 'Linkedin URL' column."

    def add_arguments(self, parser):
        parser.add_argument("csv_path", type=str, help="Path to the CSV file.")

    def handle(self, *args, **options):
        path = Path(options["csv_path"])
        if not path.exists():
            raise CommandError(f"File not found: {path}")

        created = 0
        skipped = 0
        invalid = 0

        with path.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            if not reader.fieldnames:
                raise CommandError("CSV has no header row.")

            def normalize(name: str) -> str:
                return "".join(ch for ch in (name or "").lower() if ch.isalnum())

            url_column = None
            for original in reader.fieldnames:
                if normalize(original) in {"linkedinurl", "linkedin", "url"}:
                    url_column = original
                    break
            if not url_column:
                raise CommandError(
                    f"Could not find a LinkedIn URL column. Found: {reader.fieldnames}"
                )

            for row in reader:
                url = (row.get(url_column) or "").strip()
                if not url:
                    continue
                if not (url.startswith("http://") or url.startswith("https://")):
                    invalid += 1
                    continue
                lead, was_created = Lead.objects.get_or_create(linkedin_url=url)
                if was_created:
                    created += 1
                    ActivityLog.objects.create(
                        lead=lead,
                        action=ActivityLog.Action.CREATED,
                        message="Imported via import_csv management command.",
                    )
                else:
                    skipped += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Imported {created} new leads (skipped {skipped} duplicates, {invalid} invalid rows)."
            )
        )
