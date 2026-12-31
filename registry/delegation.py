import secrets, datetime, time
from django import forms
from django.contrib.auth import logout
from django.contrib.auth.forms import PasswordChangeForm
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction, IntegrityError
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods
from .models import Delegation, User, Organization, Season, timezone
from .guard import log
from .registration import tr
from .storage import store


def screen(r, **kw):
    response = render(r, "delegations.html", kw)
    response["Cache-Control"] = "no-store"
    return response


@require_http_methods(["GET", "POST"])
def apply(r):
    from .views import throttle

    if r.staff or r.user.is_authenticated:
        raise PermissionDenied
    season = Season.objects.filter(delegation_open=True).first()
    clubs = Organization.objects.filter(sporting_region__isnull=False).order_by("name")
    from django.conf import settings

    if getattr(settings, "DEMO", False) and not settings.STAGE:
        clubs = Organization.objects.filter(code__startswith="TEST-", active=True)
    if not season or not clubs.exists():
        return screen(r, closed=True)

    class Application(forms.Form):
        code = forms.CharField(
            label=tr("النادي — ابحث بالاسم أو الكود", "Club name or code"),
            widget=forms.TextInput(attrs={"list": "clubs"}),
        )
        name = forms.CharField(
            max_length=150,
            label=tr("الاسم الرباعي لمسؤول النادي", "Representative’s four-part name"),
        )
        title = forms.CharField(max_length=160, label=tr("المسمى الوظيفي", "Job title"))
        phone = forms.RegexField(
            r"^\+?[0-9٠-٩]{7,15}$", label=tr("رقم الهاتف", "Phone")
        )
        email = forms.EmailField(label=tr("البريد الإلكتروني", "Email"))
        file = forms.FileField(
            label=tr("خطاب التفويض الرسمي من النادي", "Official delegation letter")
        )

        def clean_name(self):
            name = self.cleaned_data["name"]
            if len(name.split()) < 4:
                raise ValidationError(
                    tr(
                        "أدخل الاسم الرباعي لمسؤول النادي.",
                        "Enter the representative’s full four-part name.",
                    )
                )
            return name

        def clean_code(self):
            raw = self.cleaned_data["code"]
            org = clubs.filter(code=raw.split(" · ")[0]).first()
            if org and raw not in (org.code, f"{org.code} · {org.name}"):
                org = None
            if not org:
                raise ValidationError(
                    tr("اختر ناديًا من القائمة.", "Select a listed club.")
                )
            return org

    form = Application(r.POST or None, r.FILES or None)
    if r.method == "POST" and throttle(r):
        raise PermissionDenied
    if form.is_valid():
        d = form.cleaned_data
        try:
            with transaction.atomic():
                if (
                    not Season.objects.select_for_update()
                    .filter(pk=season.pk, delegation_open=True)
                    .exists()
                ):
                    return screen(r, closed=True)
                row = Delegation.objects.create(
                    org=d["code"],
                    season=season,
                    representative=d["name"],
                    phone=d["phone"],
                    email=d["email"],
                    title=d["title"],
                    letter=store(d["file"]),
                )
                log(r, "delegation requested", row)
            return screen(r, sent=True, reference=row.reference)
        except ValidationError as exc:
            form.add_error("file", exc)
    return screen(r, application=form, clubs=clubs, season=season)


@sensitive_post_parameters()
@require_http_methods(["GET", "POST"])
def change_password(r):
    if r.staff or not r.user.is_authenticated or not hasattr(r.user, "delegation"):
        raise PermissionDenied
    form = PasswordChangeForm(r.user, r.POST or None)
    if form.is_valid():
        with transaction.atomic():
            row = Delegation.objects.select_for_update().get(account=r.user)
            user = User.objects.select_for_update().get(pk=r.user.pk, is_active=True)
            if (
                row.status != "approved"
                or not row.season.active
                or user.password != r.user.password
                or not row.expires
                or row.expires <= timezone.now()
            ):
                raise PermissionDenied
            if user.check_password(form.cleaned_data["new_password1"]):
                form.add_error(
                    "new_password1",
                    tr("اختر كلمة مرور جديدة.", "Choose a different password."),
                )
            else:
                user.set_password(form.cleaned_data["new_password1"])
                user.epoch += 1
                user.save()
                row.expires = None
                row.save()
                log(r, "representative password changed", row)
                logout(r)
                return redirect("/")
    return screen(
        r, password_form=form, navigation=[],
        title=tr("تغيير كلمة المرور عند تسجيل الدخول لأول مرة", "Change password at first login"),
    )


@require_http_methods(["GET", "POST"])
def review(r):
    if not r.staff or not r.user.is_superuser:
        raise PermissionDenied
    if r.method == "POST":
        if time.time() - r.session.get("mfa", 0) > 300:
            return render(r, "challenge.html", status=403)
        op = r.POST.get("decision")
        key = r.POST.get("request", "")
        if not key.isdecimal() or len(key) > 18:
            raise PermissionDenied
        reason = r.POST.get("reason", "").strip()
        try:
            with transaction.atomic():
                row = get_object_or_404(Delegation.objects.select_for_update(), pk=key)
                previous = row.status
                if op not in {
                    "pending": ["approved", "more", "rejected"],
                    "more": ["approved", "rejected"],
                    "approved": ["reset", "suspended", "revoked"],
                    "suspended": ["reset", "revoked"],
                }.get(previous, []):
                    raise PermissionDenied
                if op != "approved" and not reason or len(reason) > 400:
                    raise ValidationError(tr("أدخل السبب.", "Provide a reason."))
                secret = None
                if op in ("approved", "reset"):
                    if not (row.season.active or row.season.delegation_open):
                        raise PermissionDenied
                    if not row.org.active:
                        row.org.active = True
                        row.org.save(update_fields=["active"])
                    user = row.account or User(
                        username=r.POST.get("username", "").strip(),
                        org=row.org,
                        first_name=row.representative,
                        title=row.title,
                        phone=row.phone,
                        email=row.email,
                    )
                    if user.org_id != row.org_id or user.is_staff or user.is_superuser:
                        raise PermissionDenied
                    secret = secrets.token_urlsafe(18)
                    user.set_password(secret)
                    user.is_active = True
                    user.epoch += 1
                    user.full_clean()
                    user.save()
                    row.account = user
                    row.expires = timezone.now() + datetime.timedelta(hours=24)
                    row.status = "approved"
                else:
                    row.status = op
                    if row.account:
                        user = row.account
                        user.is_active = False
                        user.epoch += 1
                        user.set_unusable_password()
                        user.save()
                row.reviewer = r.user
                row.decided = timezone.now()
                row.reason = reason
                row.save()
                log(
                    r,
                    "delegation " + op,
                    row,
                    previous + " → " + row.status + " " + reason,
                )
            if secret:
                return screen(r, temporary=secret, issued=row.account)
            return redirect("/delegations/")
        except (ValidationError, IntegrityError):
            return screen(r, invalid=True)
    return screen(
        r,
        requests=Delegation.objects.select_related(
            "org", "season", "account", "reviewer"
        ).order_by("-created"),
    )


@require_http_methods(["GET"])
def directory(r):
    if not r.staff or not r.user.is_superuser:
        raise PermissionDenied
    from django.db.models import Count, Prefetch, Q
    from .models import Region

    season = (
        Season.objects.filter(delegation_open=True).first()
        or Season.objects.filter(active=True).first()
    )
    if r.GET.get("season", "").isdecimal() and len(r.GET["season"]) < 19:
        season = get_object_or_404(Season, pk=r.GET["season"])
    status = r.GET.get("status", "")
    region = r.GET.get("region", "")
    clubs = Organization.objects.filter(sporting_region__isnull=False).order_by("code")
    if region:
        clubs = clubs.filter(region=region)
    rows = (
        Delegation.objects.filter(season=season)
        .select_related("account")
        .order_by("-pk")
    )
    if status == "none":
        clubs = clubs.exclude(pk__in=rows.values("org_id"))
    elif status:
        clubs = clubs.filter(pk__in=rows.filter(status=status).values("org_id"))
    clubs = clubs.annotate(
        registered=Count(
            "athlete", filter=Q(athlete__identifier__isnull=False), distinct=True
        )
    ).prefetch_related(Prefetch("delegation_set", queryset=rows, to_attr="mandates"))
    log(r, "open delegation directory")
    return render(
        r,
        "club_directory.html",
        dict(
            clubs=clubs,
            season=season,
            seasons=Season.objects.all(),
            region=region,
            regions=Region.objects.order_by("name"),
            statuses=Delegation._meta.get_field("status").choices,
            status=status,
        ),
    )
