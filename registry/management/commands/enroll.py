from django.core.management.base import BaseCommand
from registry.models import *
import pyotp


class Command(BaseCommand):
    def add_arguments(self, p):
        p.add_argument("username")

    def handle(self, username, **kw):
        u = User.objects.get(username=username, is_staff=True, is_active=True)
        key = pyotp.random_base32()
        u.otp = cipher().encrypt(key.encode())
        u.epoch += 1
        u.last_step = 0
        u.save()
        Event.objects.create(action="operator enrollment", target=str(u.pk))
        print(key)
