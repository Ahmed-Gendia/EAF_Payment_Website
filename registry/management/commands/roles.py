from django.core.management.base import BaseCommand
from django.contrib.auth.models import Group, Permission
from django.db import transaction


class Command(BaseCommand):
    @transaction.atomic
    def handle(self, **kw):
        for role, perms in {
            "Secretariat": "roster review correct documents finalize issue move organizations reports",
            "Finance": "reconcile finance receipt review documents correct roster reports",
            "Cards": "issue deliver",
            "Reporting": "reports",
        }.items():
            g, created = Group.objects.get_or_create(name=role)
            if created:
                g.permissions.set(
                    Permission.objects.filter(
                        content_type__app_label="registry", codename__in=perms.split()
                    )
                )
