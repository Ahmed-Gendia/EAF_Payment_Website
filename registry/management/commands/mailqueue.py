from django.core.management.base import BaseCommand
from django.core.mail import send_mail
from django.conf import settings
from registry.models import Notice


class Command(BaseCommand):
    help = "Deliver non-sensitive notices via the configured private relay."

    def handle(self, **options):
        for n in (
            Notice.objects.filter(sent=False, user__is_active=True)
            .exclude(user__email="")
            .select_related("user")
            .order_by("pk")[:500]
        ):
            if n.user.org_id and not n.user.org.active:
                continue
            body = "يوجد تحديث في حسابك لدى الاتحاد. سجّل الدخول للاطلاع عليه."
            if n.body.startswith("تم اعتماد حساب الهيئة الرياضية"):
                body = "تم اعتماد حساب الهيئة الرياضية بنجاح. يمكنك تسجيل الدخول الآن."
            if send_mail("EAF", body, settings.DEFAULT_FROM_EMAIL, [n.user.email]):
                n.sent = True
                n.save(update_fields=["sent"])
