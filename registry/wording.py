from .registration import tr
from django import forms
from django.utils.translation import get_language

actions = {
    "new": (
        "تسجيل لاعب جديد",
        "New registration",
        "تم إنشاء المسودة. استكمل المستندات قبل الإرسال.",
        "Draft created. Complete the documents before submission.",
    ),
    "renew": (
        "تأكيد التجديد",
        "Confirm renewal",
        "أضيف التجديد إلى المسودة.",
        "Renewal added to draft.",
    ),
    "multi": (
        "التجديد الجماعي",
        "Batch renewal",
        "تم إنشاء مسودة التجديد الجماعي.",
        "Batch renewal draft created.",
    ),
    "claim": (
        "طلب ربط قيد سابق",
        "Claim a previous registration",
        "أُرسل طلب الربط للمراجعة.",
        "Claim sent for review.",
    ),
    "link": (
        "مراجعة ربط القيد",
        "Review identity claim",
        "سُجل قرار الربط.",
        "Identity decision recorded.",
    ),
    "profile": (
        "تصحيح الملف",
        "Correct profile",
        "تم تحديث الملف.",
        "Profile updated.",
    ),
    "refresh": (
        "تحديث الرسوم",
        "Refresh fees",
        "تم تحديث رسوم المسودة.",
        "Draft fees refreshed.",
    ),
    "submit": (
        "تأكيد الإجمالي وإرسال الطلب",
        "Confirm total and submit",
        "تم تقديم الطلب. يتاح السداد بعد الاعتماد الإداري.",
        "Application submitted. Payment opens after administrative approval.",
    ),
    "upload": (
        "رفع المستند",
        "Upload document",
        "تم رفع المستند.",
        "Document uploaded.",
    ),
    "payment": (
        "رفع إثبات السداد",
        "Submit payment evidence",
        "أُرسل الإثبات للمراجعة المالية.",
        "Evidence sent for reconciliation.",
    ),
    "verify": (
        "مطابقة كشف البنك واعتماد السداد",
        "Verify bank statement",
        "تم اعتماد السداد.",
        "Payment verified.",
    ),
    "reject": (
        "رفض إثبات سداد غير صالح",
        "Reject invalid payment evidence",
        "رُفض إثبات السداد.",
        "Evidence rejected.",
    ),
    "returnproof": (
        "طلب تصحيح السداد",
        "Request payment correction",
        "أُرسل طلب تصحيح السداد.",
        "Payment correction requested.",
    ),
    "receipt": (
        "رفع الإيصال المختوم",
        "Upload stamped receipt",
        "أصبح الإيصال متاحًا.",
        "Receipt available.",
    ),
    "document": (
        "مراجعة المستند",
        "Review document",
        "تم تسجيل قرار المستند.",
        "Document review recorded.",
    ),
    "ask": (
        "طلب معلومات إضافية",
        "Request additional information",
        "أرسل الطلب.",
        "Information requested.",
    ),
    "answer": (
        "إرسال التوضيح",
        "Send clarification",
        "أرسل الرد.",
        "Clarification sent.",
    ),
    "review": (
        "مراجعة الهوية والبيانات",
        "Verify identity and details",
        "اكتملت مراجعة البيانات.",
        "Details reviewed.",
    ),
    "correct": (
        "تصحيح بيانات الطلب",
        "Correct details",
        "تم التصحيح. راجع البيانات مجددًا.",
        "Changes saved. Review the details again.",
    ),
    "finalize": (
        "الاعتماد النهائي",
        "Final approval",
        "تم اعتماد القيد.",
        "Registration approved.",
    ),
    "issue": ("إصدار الكارنيه", "Issue card", "تم إصدار الكارنيه.", "Card issued."),
    "ship": (
        "شحن على نفقة الجهة",
        "Ship at recipient expense",
        "تم تسجيل الشحنة.",
        "Shipment recorded.",
    ),
    "deliver": (
        "تسجيل تسليم الاتحاد",
        "Record federation delivery",
        "سُجّل التسليم.",
        "Delivery recorded.",
    ),
    "handover": (
        "تسليم للاعب",
        "Hand over to athlete",
        "تم التسليم للاعب.",
        "Athlete handover recorded.",
    ),
    "transfer": (
        "طلب انتقال",
        "Request transfer",
        "أُرسل طلب الانتقال.",
        "Transfer requested.",
    ),
    "decide": (
        "مراجعة الانتقال",
        "Review transfer",
        "سُجل قرار الانتقال.",
        "Transfer decision recorded.",
    ),
    "authorize": (
        "مراجعة تفويض الهيئة",
        "Review organization authorization",
        "تم اعتماد حساب الهيئة الرياضية بنجاح.",
        "Organization account approved.",
    ),
    "template": (
        "استبدال النموذج",
        "Replace template",
        "تم تحديث النموذج.",
        "Template updated.",
    ),
}


def caption(k):
    return tr(*actions[k][:2])


def success(k, d):
    if k == "authorize" and d["decision"] != "approved":
        return (
            tr("تم طلب استكمال البيانات.", "Additional information requested.")
            if d["decision"] == "more"
            else tr("رُفض طلب التفويض.", "Authorization rejected.")
        )
    return tr(*actions[k][2:])


states = {
    "approved": "معتمد",
    "pending": "قيد المراجعة",
    "more": "مطلوب استكمال البيانات",
    "declined": "مرفوض",
    "eligible": "متاح للتجديد",
    "blocked": "غير متاح",
    "reviewed": "مستوفٍ للشروط",
    "missing": "مطلوب",
    "accepted": "مقبول",
    "correction": "مطلوب تصحيح",
    "invalid": "إثبات مرفوض",
    "verified": "تم التحقق",
    "active": "نشط",
    "suspended": "موقوف",
    "retired": "معتزل",
    "deceased": "متوفى",
    "new": "قيد جديد",
    "renewed": "تم التجديد",
    "renew": "تجديد",
    "M": "ذكر",
    "F": "أنثى",
    "Bank app": "تطبيق البنك",
    "Deposit": "إيداع",
    "Transfer": "تحويل",
    "InstaPay": "إنستاباي",
    "unpaid": "بانتظار إثبات السداد",
    "draft": "مسودة",
}


def state(k):
    return tr(
        states.get(k, k),
        {
            "M": "Male",
            "F": "Female",
            "more": "More information",
            "renew": "Renewal",
            "new": "New registration",
        }.get(k, str(k).capitalize()),
    )


def localize(obj, action):
    for k, v in obj.fields.items():
        if k in ("status", "decision", "method") and isinstance(v, forms.ChoiceField):
            v.choices = [(code, state(code)) for code, name in v.choices]
        if k == "decision" and action in ("decide", "link"):
            v.choices = [
                ("", "—"),
                ("approved", tr("اعتماد", "Approve")),
                ("declined", tr("رفض", "Reject")),
            ]
        if action == "link" and k == "decision":
            v.choices = [
                ("", "—"),
                (
                    "approved",
                    tr("اعتماد ربط الحساب بعد التحقق", "Approve verified account link"),
                ),
                (
                    "more",
                    tr(
                        "طلب تصحيح وإعادة التقديم",
                        "Request correction and resubmission",
                    ),
                ),
                ("declined", tr("رفض ربط الحساب", "Reject account link")),
            ]
        if k == "decision" and action == "authorize":
            choices = {
                "approved": ("اعتماد تفويض الهيئة", "Approve authorization"),
                "more": ("طلب استكمال البيانات", "Request more information"),
                "declined": ("رفض التفويض", "Reject authorization"),
            }
            v.choices = [("", "—")] + [
                (code, tr(*choices[code])) for code, _ in v.choices
            ]
        if action == "claim" and k == "file":
            v.label = tr("مستند إثبات الهوية للمراجعة", "Identity evidence for review")
        if action == "link" and k == "checked":
            v.label = tr(
                "تحققت من الهوية بمصدر مستقل ومن ملكية الحساب",
                "I independently verified identity and account ownership",
            )
        if k == "reason" and action == "authorize":
            v.label = tr(
                "السبب عند طلب استكمال البيانات أو الرفض",
                "Reason for correction or rejection",
            )
