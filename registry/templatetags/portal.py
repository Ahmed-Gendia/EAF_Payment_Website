from django import template
from registry.wording import state, caption, actions, tr
from registry.models import Option
from registry.workflow import LABELS, applicable, education_warning
from django.utils.translation import get_language

register = template.Library()
register.filter("state", state)
register.filter("caption", caption)


@register.filter
def language(value):
    if value in LABELS:
        return tr(*LABELS[value])
    s = str(value)
    if " / " in s:
        label, _, suffix = s.partition(" · ")
        ar, en = label.split(" / ", 1)
        return tr(ar, en) + (" · " + suffix if suffix else "")
    return s


@register.filter
def number(a):
    ids = list(a.identifier_set.all())
    return next((n.value for n in ids if n.modern), ids[0].value if ids else "—")


@register.filter
def operation(value):
    if value in actions:
        return caption(value)
    names = {
        "session policy": "تعديل مدد الجلسات",
        "login": "دخول",
        "request exclude": "تقديم طلب استبعاد",
        "request correct": "تقديم طلب تصحيح",
        "case approved": "اعتماد الطلب",
        "case declined": "رفض الطلب",
        "case more": "طلب استكمال",
        "case reply": "رد مقدم الطلب",
        "case finance": "مراجعة مالية للطلب",
        "athlete profile": "عرض ملف اللاعب",
        "logout": "خروج",
        "denied": "رفض الوصول",
        "authentication failed": "محاولة دخول غير ناجحة",
        "apply": "طلب حساب",
        "report": "تقرير",
        "export": "تصدير",
        "roster": "عرض السجل",
        "download": "تنزيل",
        "prices": "الرسوم",
        "account": "الحساب",
        "password changed": "تغيير كلمة المرور",
        "inspect identity": "مراجعة الهوية",
        "operator enrollment": "إعداد التحقق",
        "revoke": "إلغاء الجلسات",
    }
    if value.startswith("blocked "):
        return tr("تعذر التنفيذ", "Blocked") + " · " + operation(value[8:])
    return tr(names.get(value, "إعدادات النظام"), value)


@register.filter
def payment(b):
    return next(
        (p.status for p in b.payment_set.all() if p.status != "invalid"),
        "invalid" if list(b.payment_set.all()) else "unpaid",
    )


@register.filter
def option(value):
    if tr(True, False):
        return value
    return (
        Option.objects.filter(name=value).values_list("english", flat=True).first()
        or value
    )


register.filter("applicable", applicable)


@register.filter
def education_alert(item):
    return education_warning(item.athlete, item.stage)


@register.filter
def tokens(value):
    return value.split()


@register.filter
def public_text(value):
    from registry.models import Batch
    import re

    def substitute(match):
        return (
            Batch.objects.filter(pk=match.group()).values_list("ref", flat=True).first()
            or "—"
        )

    return re.sub(
        r"(?i)\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", substitute, str(value)
    )


@register.filter
def egp(value):
    return f"{value:,.2f} " + tr("ج.م", "EGP")
