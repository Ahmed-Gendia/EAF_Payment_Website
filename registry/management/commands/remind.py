from django.core.management.base import BaseCommand
from registry.models import *


class Command(BaseCommand):
    def add_arguments(self, p):
        p.add_argument("days", type=int)

    def handle(self, days, **kw):
        for s in Season.objects.filter(active=True):
            if (s.end - timezone.localdate()).days == days and (s.new or s.renew):
                for u in User.objects.filter(is_staff=False, is_active=True):
                    Notice.objects.get_or_create(
                        user=u, body=f"موعد الإغلاق / Deadline · {s.name} · {s.end}"
                    )
