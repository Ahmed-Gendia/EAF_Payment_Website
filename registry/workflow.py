from .models import *
from .registration import tr
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Exists, OuterRef, Case as Conditional, When, Value
from datetime import timedelta


def options(category):
    return [("", tr("اختر من القائمة", "Choose an option"))] + [
        (x.name, tr(x.name, x.english))
        for x in Option.objects.filter(category=category, enabled=True).order_by("id")
    ]


def free_state(user, season):
    athlete = Athlete.objects.filter(owner=user, org=None).first()
    if not athlete:
        return (
            "claim"
            if Claim.objects.filter(user=user, status="pending").exists()
            else "new"
        ), None
    if (
        season
        and athlete.item_set.filter(season=season, approved__isnull=False).exists()
    ):
        return "approved", athlete
    if athlete.item_set.filter(approved=None).exists():
        return "tracking", athlete
    return (
        "renew"
        if athlete.identifier_set.exists() and athlete.state == "active"
        else "review"
    ), athlete


def profile(a):
    saved = Profile.objects.filter(athlete=a).first()
    last = a.item_set.exclude(approved=None).order_by("-approved").first()
    if saved and (not last or saved.updated > last.approved):
        return saved
    return last


def open_exclusion():
    return Exists(
        Case.objects.filter(
            athlete=OuterRef("pk"), category="exclude", status__in=("pending", "more")
        )
    )


def candidates(q, s):
    registered = Identifier.objects.filter(athlete=OuterRef("pk"))
    current = Item.objects.filter(athlete=OuterRef("pk"), season=s)
    return (
        q.filter(Exists(registered))
        .annotate(
            eligibility=Conditional(
                When(Exists(current.exclude(approved=None)), then=Value("approved")),
                When(
                    Exists(Item.objects.filter(athlete=OuterRef("pk"), approved=None)),
                    then=Value("pending"),
                ),
                When(open_exclusion(), then=Value("blocked")),
                When(
                    historicalregistration__next_season__gt=s.start.year if s else 0,
                    then=Value("blocked"),
                ),
                When(state="active", then=Value("eligible")),
                default=Value("blocked"),
                output_field=m.CharField(),
            )
        )
        .order_by("name", "pk")
    )


def age(birth, day):
    return day.year - birth.year - ((day.month, day.day) < (birth.month, birth.day))


PHOTO = "صورة / Photo"


FORM = "استمارة / Form"
BIRTH = "ميلاد / Birth"
ID_CARD = "بطاقة / Identity"
GUARDIAN = "هوية وموافقة ولي الأمر / Guardian ID and consent"
LABELS = {
    FORM: ("استمارة القيد الرسمية", "Official registration form"),
    BIRTH: ("شهادة الميلاد", "Birth certificate"),
    PHOTO: ("الصورة الشخصية", "Personal photograph"),
    ID_CARD: ("صورة بطاقة الرقم القومي", "National ID card copy"),
}


def template_allowed(p):
    return (
        p.name == FORM
        or p.applies == "transfer"
        or (
            p.applies == "guardian"
            and p.name != GUARDIAN
            and p.name
            in (
                "موافقة ولي الأمر / Guardian consent",
                "Guardian consent",
                "موافقة ولي الأمر",
            )
        )
    )


def rules(i):
    if not i.athlete.birth:
        return {}
    years = age(
        i.athlete.birth, timezone.localtime((i.origin or i.batch).created).date()
    )
    student = not Option.objects.filter(
        category="stage", name=i.stage, student=False
    ).exists()
    minor = i.guardian
    result = {}
    for p in Policy.objects.exclude(applies="transfer").select_related("requirement"):
        rule = getattr(p, "requirement", None)
        # Preserve the baseline on installations where these switches used to be ignored.
        if not p.enabled and (rule or p.name not in (FORM, BIRTH, PHOTO, GUARDIAN)):
            continue
        if rule:
            if (
                rule.kind not in ("both", i.kind)
                or years < rule.minimum_age
                or (rule.maximum_age is not None and years > rule.maximum_age)
            ):
                continue
        if p.applies in ("new", "renew") and p.applies != i.kind and not rule:
            continue
        default = (
            "minor"
            if p.name == BIRTH or p.applies == "guardian"
            else (
                "adult"
                if p.applies == "identity"
                else "student" if p.applies == "school" else "all"
            )
        )
        who = rule.audience if rule and rule.audience != "default" else default
        if not {
            "minor": minor,
            "adult": not minor,
            "all": True,
            "student": student,
            "minor_student": minor and student,
            "adult_student": not minor and student,
            "never": False,
        }[who]:
            continue
        result[p.name] = rule.reuse_days if rule and p.applies != "guardian" else 0
    return result


def education_warning(a, stage):
    if not a.birth:
        return False
    option = Option.objects.filter(category="stage", name=stage).first()
    years = age(a.birth, timezone.localdate())
    return bool(
        option
        and (
            (option.suggested_min is not None and years < option.suggested_min)
            or (option.suggested_max is not None and years > option.suggested_max)
        )
    )


def applicable(i):
    required = rules(i)
    return [d for d in i.document_set.all() if d.label in required]


def sync_documents(i, correction=False):
    for label, days in rules(i).items():
        if i.document_set.filter(label=label).exists():
            continue
        prior = None
        if days and i.kind == "renew":
            prior = (
                Document.objects.filter(
                    item__athlete=i.athlete,
                    item__approved__isnull=False,
                    item__batch__org=i.batch.org,
                    label=label,
                    status="accepted",
                    file__created__gte=timezone.now() - timedelta(days=days),
                )
                .order_by("-file__created")
                .first()
            )
        Document.objects.create(
            item=i,
            label=label,
            file=prior.file if prior else None,
            status="pending" if prior else "correction" if correction else "missing",
        )


def documents_ready(i, final=False):
    if getattr(
        getattr(i.athlete, "historicalregistration", None), "needs_update", False
    ):
        return False
    docs = applicable(i)
    if not set(rules(i)).issubset({d.label for d in docs}):
        return False
    return all(
        d.file_id
        and (not final or d.status == "accepted")
        and (d.label != PHOTO or d.file.kind == "jpeg")
        for d in docs
    )


def pending_message():
    return tr(
        "حساب الهيئة الرياضية قيد المراجعة، وسيتم تفعيله بعد اعتماده من الاتحاد المصري لألعاب القوى.",
        "Your organization account is awaiting approval by the Egyptian Athletics Federation.",
    )


def decide_org(u, key, d):
    application = Approval.objects.select_for_update().get(
        applicant_id=key, status__in=["pending", "more"]
    )
    v = User.objects.select_for_update().get(
        pk=key,
        org=application.organization,
        is_staff=False,
        is_active=False,
        authority__isnull=False,
    )
    org = Organization.objects.select_for_update().get(pk=v.org_id, active=False)
    decision = d["decision"]
    if decision == "approved":
        if not u.is_superuser or org.user_set.filter(is_active=True).exists():
            raise PermissionDenied
        org.active = True
        org.save(update_fields=["active"])
        v.is_active = True
        v.epoch += 1
        v.save(update_fields=["is_active", "epoch"])
    elif not d["reason"]:
        raise ValidationError({"reason": tr("أدخل سبب القرار.", "Enter a reason.")})
    application.status = decision
    application.reason = d["reason"]
    application.employee = u
    application.decided = timezone.now()
    application.save()
    msg = {
        "approved": "تم اعتماد حساب الهيئة الرياضية بنجاح. / Organization account approved.",
        "more": "مطلوب استكمال البيانات / More information required",
        "declined": "رُفض طلب التفويض / Authorization declined",
    }[decision]
    Notice.objects.create(user=v, body=msg)
    return v
