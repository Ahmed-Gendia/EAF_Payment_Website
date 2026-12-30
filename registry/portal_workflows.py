"""Portal-specific form, roster and dashboard logic. Template filters live in templatetags."""

from django import forms as f
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db.models import Q, Sum
from django.http import Http404
from django.shortcuts import render
from .guard import can
from .workflow import FORM, PHOTO
from .models import Policy
from .models import (
    Athlete,
    Card,
    Claim,
    Delivery,
    Item,
    Organization,
    Payment,
    Season,
    User,
    cipher,
)
from .services import fee, roster
from .workflow import candidates, free_state, options, pending_message, profile, tr


def selection(r, action, s):
    u = r.user
    if not u.org_id or not s or not s.opened("renew"):
        raise PermissionDenied
    full = candidates(roster(u), s)
    q = full
    query = r.GET.get("q", "")[:100]
    gender = r.GET.get("gender")
    status = r.GET.get("status")
    if query:
        q = q.filter(Q(name__icontains=query) | Q(identifier__value=query)).distinct()
    if gender in ("M", "F"):
        q = q.filter(gender=gender)
    if status:
        q = q.filter(eligibility=status)
    rows = Paginator(q.prefetch_related("identifier_set"), 20).get_page(
        r.GET.get("page")
    )
    slot = f"picked-{u.pk}-{u.org_id}-{s.pk}"
    eligible = full.filter(eligibility="eligible")
    chosen = {
        str(pk)
        for pk in eligible.filter(pk__in=r.session.get(slot, [])).values_list(
            "pk", flat=True
        )
    }
    if r.method == "POST":
        operation = r.POST.get("pick")
        if action != "multi":
            raise PermissionDenied
        if operation == "clear":
            chosen.clear()
        elif operation == "all":
            chosen.update(
                str(pk)
                for pk in q.filter(eligibility="eligible").values_list("pk", flat=True)
            )
        else:
            visible = {str(a.pk) for a in rows if a.eligibility == "eligible"}
            posted = set(r.POST.getlist("athletes"))
            if not posted <= visible:
                raise PermissionDenied
            chosen = (chosen - visible) | posted
        r.session[slot] = sorted(chosen)
        if operation == "create" and chosen:
            return sorted(chosen), slot
    cost = fee(s, u, "renew")
    return render(
        r,
        "selection.html",
        dict(
            rows=rows,
            has_records=full.exists(),
            term=query,
            gender=gender,
            status=status,
            selected=chosen,
            count=len(chosen),
            price=cost,
            total=cost * len(chosen),
            season=s,
            multi=action == "multi",
        ),
    )


def pending_login(r, d):
    if r.staff:
        return
    v = (
        User.objects.filter(
            username=d["username"],
            is_staff=False,
            is_active=False,
            approval__status__in=["pending", "more", "declined"],
        )
        .select_related("approval")
        .first()
    )
    if v and v.check_password(d["password"]):
        review = v.approval
        if review.status == "pending":
            raise ValidationError(pending_message())
        raise ValidationError(
            (
                tr("مطلوب استكمال البيانات", "Additional information requested")
                if review.status == "more"
                else tr("رُفض الطلب", "Application rejected")
            )
            + " — "
            + review.reason
        )


def configure(r, action, obj, s, key):
    u = r.user
    ctx = {}
    if action in ["new", "renew", "multi"]:
        if not s or not s.opened("new" if action == "new" else "renew"):
            raise PermissionDenied
        if not u.org_id and free_state(u, s)[0] != action:
            raise PermissionDenied
        ctx.update(price=fee(s, u, "new" if action == "new" else "renew"), season=s)
    if action in ["new", "correct", "profile"]:
        for k, category in [("stage", "stage"), ("governorate", "place")]:
            if k in obj.fields:
                obj.fields[k] = f.ChoiceField(
                    label=tr(
                        "المرحلة الدراسية" if k == "stage" else "المحافظة",
                        "Education" if k == "stage" else "Governorate",
                    ),
                    choices=options(category),
                )
    if action == "new":
        obj.fields["photo"].label = tr("الصورة الشخصية", "Personal photo")
        obj.fields["photo"].widget.attrs["accept"] = ".jpg,.jpeg,.png"
        obj.fields["photo"].help_text = tr(
            "يمكنك استكمال رفع الصورة والمستندات المطلوبة في المسودة قبل الإرسال.",
            "Complete any missing photo and documents in the draft before submission.",
        )
        photo = Policy.objects.filter(name=PHOTO).select_related("requirement").first()
        rule = getattr(photo, "requirement", None)
        # Conditional uploads belong to the evaluated draft, after age and education are known.
        if (
            not photo
            or (
                rule
                and (
                    not photo.enabled
                    or rule.kind == "renew"
                    or rule.minimum_age
                    or rule.maximum_age is not None
                    or rule.audience not in ("all", "default")
                )
            )
            or (not rule and photo.applies == "renew")
        ):
            obj.fields.pop("photo")
    if action == "claim" and (u.org_id or free_state(u, s)[0] != "new"):
        raise PermissionDenied
    if action == "renew":
        pk = r.POST.get("athlete") or r.GET.get("athlete")
        try:
            a = candidates(roster(u), s).get(**({"pk": pk} if u.org_id else {}))
        except (ValidationError, ObjectDoesNotExist):
            raise PermissionDenied
        if a.eligibility != "eligible" or (not u.org_id and pk and pk != str(a.pk)):
            raise PermissionDenied
        ctx.update(athlete=a, previous=profile(a))
        obj.fields["athlete"].widget = f.HiddenInput()
        obj.initial["athlete"] = a.pk
    if action == "profile":
        try:
            a = Athlete.objects.get(pk=key)
        except (ObjectDoesNotExist, ValidationError):
            raise Http404
        previous = profile(a)
        if previous:
            obj.initial.update(stage=previous.stage, coach=previous.coach)
        ctx["athlete"] = a
    if action == "authorize":
        v = (
            User.objects.select_related("org", "approval")
            .filter(
                pk=key,
                authority__isnull=False,
                approval__status__in=["pending", "more"],
                is_active=False,
            )
            .first()
        )
        if not v or v.org_id != v.approval.organization_id:
            raise Http404
        ctx.update(
            applicant=v,
            masked=(
                "••••••••••" + cipher().decrypt(v.identity).decode()[-4:]
                if v.identity
                else "—"
            ),
        )
        if not u.is_superuser:
            obj.fields["decision"].choices = [
                ("more", "more"),
                ("declined", "declined"),
            ]
    if action == "link":
        claim = Claim.objects.filter(pk=key, status="pending").first()
        if not claim:
            raise Http404
        ctx.update(
            claim=claim,
            match=Athlete.objects.filter(
                org=None,
                owner=None,
                digest=claim.digest,
                identifier__value=claim.number,
            ).first(),
        )
    return ctx


def menu(r):
    u = r.user
    if not u.is_authenticated:
        return {"page_title": tr("القيد الإلكتروني", "Registration")}
    s = Season.objects.filter(active=True).first()
    nav = []

    def link(ar, en, url):
        nav.append((tr(ar, en), url))

    link("لوحة التحكم", "Dashboard", "/")
    if u.is_staff:
        if can(u, "roster"):
            link("سجل اللاعبين", "Athlete registry", "/roster/")
        if can(u, "organizations") or any(
            can(u, p) for p in ("finance", "reconcile", "receipt")
        ):
            link("الأندية والمؤسسات", "Organizations", "/?view=clubs")
        if can(u, "organizations"):
            link(
                "طلبات اعتماد الهيئات", "Authorization requests", "/?view=applications"
            )
        if any(
            can(u, p) for p in ("review", "correct", "documents", "finalize", "roster")
        ):
            link("جميع الطلبات", "All requests", "/?view=all")
            link("طلبات القيد الجديد", "New registrations", "/?view=new")
            link("التجديد الفردي", "Individual renewal", "/?view=renew")
            link("طلبات التجديد الجماعي", "Batch renewals", "/?view=multi")
            link("المراجعة الإدارية", "Administrative review", "/?view=review")
        if any(can(u, p) for p in ("finance", "receipt", "reconcile")):
            link("المراجعة المالية", "Finance queue", "/?view=payments")
            link("المعاملات البنكية", "Bank transactions", "/?view=transactions")
            link("إيصالات السداد", "Receipts", "/?view=receipts")
        if can(u, "issue") or can(u, "deliver"):
            link("إدارة الكارنيهات", "Card management", "/?view=cards")
        if can(u, "deliver"):
            link("التسليم والشحن", "Delivery and shipping", "/?view=delivery")
        if can(u, "move"):
            link("انتقالات اللاعبين", "Transfers", "/?view=transfers")
        if can(u, "reports"):
            link("التقارير والإحصائيات", "Reports", "/reports/")
        if can(u, "audit"):
            link("سجل العمليات", "Audit log", "/?view=audit")
        if u.is_superuser:
            link("المواسم الرياضية", "Seasons", "/control/registry/season/")
            link(
                "إدارة الرسوم",
                "Fees",
                (
                    f"/control/registry/season/{s.pk}/change/"
                    if s
                    else "/control/registry/season/"
                ),
            )
            link(
                "الموظفون والصلاحيات",
                "Employees and permissions",
                "/control/registry/user/",
            )
            link("حسابات السداد", "Payment accounts", "/control/registry/bank/")
            link("النماذج الرسمية", "Official templates", "/settings/templates/")
            link("إعدادات الأمان", "Security settings", "/settings/security/")
            link("سياسات المنظومة", "System policies", "/settings/")
    else:
        if u.org_id:
            link("لاعبو النادي", "Club roster", "/roster/")
            if s and s.opened("new"):
                link("تسجيل لاعب جديد", "New registration", "/do/new/0/")
            if s and s.opened("renew"):
                link("تجديد لاعب", "Individual renewal", "/do/renew/0/")
                link("التجديد الجماعي", "Batch renewal", "/do/multi/0/")
            link("طلبات القيد والتجديد", "Applications", "/?view=requests")
            link("المدفوعات", "Payments", "/?view=payments")
            link("إيصالات السداد", "Receipts", "/?view=receipts")
            link("إدارة الكارنيهات", "Card management", "/?view=cards")
            link("انتقالات اللاعبين", "Transfers", "/?view=transfers")
        link("إعدادات الحساب", "Account settings", "/account/")
    link("الإشعارات", "Notifications", "/?view=notices")
    if not u.is_staff or any(can(u, p) for p in ("exclude", "correct", "finance")):
        link("الاستبعاد والتصحيحات", "Exclusions and corrections", "/cases/")
    from .details import active_menu

    current = active_menu(r)
    page_title = next(
        (label for label, url in nav if url == current), tr("لوحة التحكم", "Dashboard")
    )
    available = [url for _, url in nav]
    tabs = []
    sub = current
    if u.is_staff:
        groups = [
            ("لوحة التحكم", "Dashboard", ["/", "/?view=notices"]),
            (
                "شؤون اللاعبين",
                "Athlete affairs",
                ["/roster/", "/?view=transfers", "/cases/"],
            ),
            (
                "الأندية والمؤسسات",
                "Organizations",
                ["/?view=clubs", "/?view=applications"],
            ),
            (
                "طلبات القيد والتجديد",
                "Registration and renewal",
                [
                    "/?view=all",
                    "/?view=new",
                    "/?view=renew",
                    "/?view=multi",
                    "/?view=review",
                ],
            ),
            (
                "الإدارة المالية",
                "Finance",
                ["/?view=payments", "/?view=transactions", "/?view=receipts"],
            ),
            ("الكارنيهات", "Cards", ["/?view=cards", "/?view=delivery"]),
            ("التقارير والإحصائيات", "Reports", ["/reports/"]),
            (
                "الإعدادات",
                "Settings",
                [
                    "/settings/",
                    "/settings/security/",
                    "/settings/templates/",
                    "/?view=audit",
                    "/control/",
                ],
            ),
        ]
        sidebar = []
        for ar, en, urls in groups:
            links = [
                (label, url)
                for label, url in nav
                if url in urls or ("/control/" in urls and url.startswith("/control/"))
            ]
            links.sort(
                key=lambda entry: (
                    urls.index(entry[1]) if entry[1] in urls else len(urls)
                )
            )
            if links:
                sidebar.append((tr(ar, en), links[0][1]))
                if sub in urls:
                    current = links[0][1]
                    tabs = links if len(links) > 1 else []
        nav = sidebar
    return {
        "available_urls": available,
        "subnav": tabs,
        "subcurrent": sub,
        "page_title": page_title,
        "navigation": nav,
        "current_menu": current,
        "form_label": FORM,
        "official": Policy.objects.filter(name=FORM, enabled=True).first(),
    }


def dashboard(r, q, s):
    u = r.user
    tab = r.GET.get("view", "home")
    if tab != "home" and "/?view=" + tab not in [
        url for url in menu(r)["available_urls"]
    ]:
        raise PermissionDenied
    ctx = dict(tab=tab)
    if not u.is_staff and not u.org_id:
        state, a = free_state(u, s)
        ctx.update(
            state=state,
            person=a,
            can_new=s and s.opened("new"),
            can_renew=s and s.opened("renew"),
        )
    metrics = []

    if s and tab == "home" and (u.org_id or u.is_staff):
        from .seasonal import overview

        metrics, ctx["charts"] = overview(u, s)
    if can(u, "organizations"):
        apps = User.objects.filter(
            approval__status__in=["pending", "more"], is_active=False
        ).select_related("org", "approval")
        if tab == "applications":
            ctx["applications"] = apps
        if tab == "home":
            ctx["pending_orgs"] = apps.count()
    if tab == "clubs":
        ctx["clubs"] = Organization.objects.order_by("name")
    if u.org_id and tab == "requests":
        kind = r.GET.get("kind")
        if kind == "multi":
            q = q.filter(selection__isnull=False)
        if kind in ("new", "renew"):
            q = q.filter(item__kind=kind, selection__isnull=True).distinct()
    if u.org_id and s:
        if tab == "home":
            q = q.filter(season=s, item__approved=None).distinct()
        if r.GET.get("projection"):
            from .seasonal import forecast

            ctx["projection"] = forecast(s, u.org)
            q = (
                q.filter(season=s, item__kind="renew")
                .exclude(payment__status="verified")
                .distinct()
            )
        if r.GET.get("paid"):
            q = q.filter(season=s, payment__status="verified")
        if r.GET.get("approval") == "open":
            q = q.filter(
                season=s, submitted__isnull=False, item__approved=None
            ).distinct()
        if r.GET.get("custody") in ("ready", "delivered"):
            from .seasonal import custody

            cards = (
                Item.objects.filter(batch__in=q, season=s, card__isnull=False)
                .select_related("card")
                .prefetch_related("card__delivery_set")
            )
            q = q.filter(
                pk__in=[
                    i.batch_id for i in cards if custody(i.card) == r.GET["custody"]
                ]
            )
    if tab == "payments":
        q = q.exclude(submitted=None)
    if tab == "receipts":
        q = q.filter(payment__receipt__isnull=False).distinct()
    if tab in ("cards", "delivery"):
        q = q.filter(item__approved__isnull=False).distinct()
    ctx.update(
        metrics=metrics,
        show_rows=not u.is_staff
        and tab
        not in ("applications", "claims", "clubs", "audit", "transfers", "notices"),
    )
    return q, ctx
