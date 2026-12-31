"""Local directory projection only. Never load personal records through the public ORM."""

import os, sqlite3, sys, secrets
from pathlib import Path
from offline_registry import protect
from cryptography.fernet import Fernet


def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "settings")
    import django

    django.setup()
    from django.db import transaction, connection
    from django.conf import settings
    from registry.models import Season, Organization, Region, Event

    if (
        settings.STAGE
        or settings.SETTINGS_MODULE != "settings"
        or connection.vendor != "sqlite"
        or os.getenv("EAF_MODE")
    ):
        raise SystemExit("Development only")
    folder = settings.HOME / "official-vault"
    vault = Fernet(protect((folder / "user.dpapi").read_bytes(), True))
    source = sqlite3.connect(":memory:")
    source.deserialize(vault.decrypt((folder / "official.enc").read_bytes()))
    rows = source.execute(
        "SELECT code,name,region,official_count FROM registry_organization WHERE sporting_region_id IS NOT NULL"
    ).fetchall()
    source.close()
    if not rows or any(
        not code or not area or count is None for code, name, area, count in rows
    ):
        raise RuntimeError("Incomplete directory")
    with transaction.atomic():
        created = 0
        for code, name, area, count in rows:
            region = Region.objects.get_or_create(name=area)[0]
            org, new = Organization.objects.get_or_create(
                code=code,
                defaults=dict(
                    name=name, region=area, sporting_region=region, active=True
                ),
            )
            if (
                org.name != name
                or org.sporting_region_id != region.pk
                or org.region != area
            ):
                raise RuntimeError("Directory conflict")
            created += new
            if org.official_count != count:
                org.official_count = count
                org.save(update_fields=["official_count"])
        if "--open-2027" in sys.argv:
            s = Season.objects.select_for_update().get(start__year=2027)
            if not s.delegation_open:
                s.delegation_open = True
                s.save(update_fields=["delegation_open"])
                Event.objects.create(
                    action="Open delegation intake",
                    target=str(s.pk),
                    detail="Local initialization 2027",
                )
        if created:
            Event.objects.create(action="Directory sync", detail=str(created))
    print("Directory", len(rows), "new", created, "registered", sum(x[3] for x in rows))


if __name__ == "__main__":
    main()
