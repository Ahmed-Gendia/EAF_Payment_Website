"""Run only during an approved offline cutover. No source data in output."""

import os, json, hashlib
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from registry.official import ingest
from registry.models import (
    Athlete,
    Organization,
    User,
    Event,
    HistoricalRegistration,
    cipher,
)


class Command(BaseCommand):
    def add_arguments(self, p):
        p.add_argument("workbook")
        p.add_argument("--apply", action="store_true")
        p.add_argument("--backup")

    def handle(self, workbook, apply, backup, **kw):
        if (
            not settings.STAGE
            or connection.vendor != "postgresql"
            or os.getenv("EAF_OFFICIAL_IMPORT") != "approved"
            or getattr(settings, "DEMO", False)
        ):
            raise CommandError(
                "Requires approved private database maintenance environment"
            )
        root = (settings.HOME / "migration").resolve()
        path = Path(workbook).resolve()
        if (
            path.parent != root
            or path.suffix != ".xlsx"
            or path.stat().st_size > 10000000
        ):
            raise CommandError("Expected private .xlsx file")
        if (
            not backup
            or not Path(backup).is_file()
            or not Path(backup).stat().st_size
            or not backup.endswith(".age")
        ):
            raise CommandError("Supply an encrypted, restore-tested backup")
        if (
            User.objects.filter(username__startswith="demo.").exists()
            or Athlete.objects.exclude(
                pk__in=HistoricalRegistration.objects.values("athlete")
            ).exists()
            or Organization.objects.filter(sporting_region=None).exists()
        ):
            raise CommandError(
                "Unrelated records detected. Use a clean official target."
            )
        stamp = hashlib.sha256(path.read_bytes()).hexdigest()
        dry, issues = ingest(path)
        (root / "review.enc").write_bytes(cipher().encrypt(json.dumps(issues).encode()))
        self.stdout.write(json.dumps(dry))
        if apply:
            with transaction.atomic():
                if (
                    ingest(path, True) != (dry, issues)
                    or hashlib.sha256(path.read_bytes()).hexdigest() != stamp
                ):
                    raise CommandError("Dry run mismatch")
                Event.objects.create(
                    action="official import", target=stamp, detail=json.dumps(dry)
                )
