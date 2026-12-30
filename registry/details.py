"""Permission-scoped directory, profiles and affiliation review."""

from django import forms as f
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import transaction, IntegrityError
from django.db.models import F, Q, Sum, Exists, OuterRef, Prefetch
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_GET, require_http_methods
from django.utils import timezone
import time
from .models import (
    Athlete,
    Organization,
    Item,
    Season,
    Identifier,
    Card,
    Batch,
    Payment,
    Transfer,
    Case,
    ExclusionRule,
    Notice,
    Document,
    cipher,
)
from .guard import can, log
from .workflow import open_exclusion
from .services import roster, require
from .workflow import profile, education_warning, PHOTO
from .registration import tr
from .storage import store


def active_menu(r):
    path = r.path
    if path == "/payments/select/":
        return "/?view=payments"
    if path.startswith("/finance/"):
        source = r.GET.get("from")
        return "/?view=" + (
            source if source in ("transactions", "receipts") else "payments"
        )
    if path.startswith("/review/"):
        return "/?view=" + (
            r.GET.get("from")
            if r.GET.get("from") in ("all", "new", "renew", "multi")
            else "review"
        )
    if path == "/settings/security/":
        return path
    if path.startswith("/settings/templates/"):
        return "/settings/templates/"
    if path.startswith("/settings/"):
        return "/settings/"
    if path == "/":
        view = r.GET.get("view", "home")
        return "/" if view == "home" else "/?view=" + view
    if path.startswith("/organizations/"):
        return "/?view=clubs"
    if path.startswith("/athletes/"):
        return "/roster/" if r.user.is_staff or r.user.org_id else "/"
    if path.startswith("/cases/"):
        return "/cases/"
    if path.startswith("/do/"):
        key = path.split("/")[2]
        if key in ("new", "renew", "multi"):
            return f"/do/{key}/0/" if r.user.org_id else "/"
        if key == "profile":
            return "/roster/"
        if key == "template":
            return "/settings/templates/"
        view = {
            "authorize": "applications",
            "link": "review",
            "issue": "cards",
            "deliver": "delivery",
            "ship": "delivery",
            "handover": "cards",
            "payment": "payments",
            "verify": "payments",
            "reject": "payments",
            "returnproof": "payments",
            "receipt": "receipts",
            "decide": "transfers",
            "transfer": "transfers",
            "upload": "requests",
            "refresh": "requests",
            "submit": "requests",
            "correct": "review",
            "document": "review",
            "review": "review",
            "ask": "review",
            "answer": "requests",
            "finalize": "review",
        }.get(key)
        return "/?view=" + view if view and (r.user.org_id or r.user.is_staff) else "/"
    return path


def season_for(r):
    pk = r.GET.get("season", "")
    if pk and (not pk.isdigit() or len(pk) > 18):
        raise PermissionDenied
    return (
        get_object_or_404(Season, pk=pk)
        if pk
        else Season.objects.filter(active=True).first()
    )


def money_access(u):
    return any(can(u, p) for p in ("finance", "reconcile", "receipt"))


def page_of(r, q):
    return Paginator(q, 20).get_page(r.GET.get("page"))


def identity_for(r, a):
    # Call only after the roster or application access check.
    value = cipher().decrypt(a.identity).decode()
    if r.user.is_staff:
        allowed = can(r.user, "review") and time.time() - r.session.get("mfa", 0) <= 300
    else:
        allowed = r.user.org_id == a.org_id and (
            r.user.org_id or a.owner_id == r.user.pk
        )
    return value if allowed else "••••••••••" + value[-4:]


def directory_context(r, q, s):
    from .seasonal import (
        registered,
        outstanding_roster,
        unassigned,
        finance_batches,
        unsubmitted,
    )
    from .operations import payments

    q = registered(q, s)
    staff = r.user.is_staff
    organization = r.GET.get("organization")
    if staff and organization:
        if not organization.isdecimal() or len(organization) > 18:
            raise PermissionDenied
        q = q.filter(org_id=organization)
    if r.GET.get("affiliation") == "club":
        q = q.exclude(org=None)
    if r.GET.get("affiliation") == "free":
        q = q.filter(org=None).exclude(unassigned())
    financial = not staff or money_access(r.user)
    if not financial and r.GET.get("payment"):
        raise PermissionDenied
    funds = (
        finance_batches(s, r.user.org if not staff else None)
        if financial
        else Batch.objects.none()
    )
    if not staff and not r.user.org_id:
        funds = funds.filter(user=r.user, org=None)
    settled = [b.pk for b in funds if payments(b).paid]
    term = r.GET.get("q", "")[:100]
    if term:
        q = q.filter(Q(name__icontains=term) | Q(identifier__value=term)).distinct()
    if r.GET.get("gender"):
        q = q.filter(gender=r.GET["gender"])
    if r.GET.get("state"):
        q = q.filter(state=r.GET["state"])
    markers = Item.objects.filter(athlete=OuterRef("pk"), season=s)
    payment_markers = markers.filter(batch__in=funds)
    q = q.annotate(
        excluding=open_exclusion(),
        complete=Exists(markers.exclude(approved=None)),
        waiting=Exists(markers.filter(approved=None, batch__submitted__isnull=False)),
        settled=Exists(markers.filter(batch_id__in=settled)),
        checking=Exists(
            payment_markers.filter(
                batch__payment__status="pending",
                batch__payment__amount=F("batch__total"),
                batch__submitted__isnull=False,
            )
        ),
        detached=unassigned(),
        renewed=Exists(markers.filter(kind="renew", approved__isnull=False)),
        numbered=Exists(Identifier.objects.filter(athlete=OuterRef("pk"))),
        issued=Exists(markers.filter(card__isnull=False)),
    )
    registration = r.GET.get("registration")
    if registration == "unsubmitted":
        q = q.filter(pk__in=unsubmitted(s))
    if registration == "current":
        q = q.filter(complete=True)
    if registration == "remaining":
        q = q.filter(pk__in=outstanding_roster(s))
    if registration == "pending":
        q = q.filter(waiting=True)
    payment = r.GET.get("payment")
    if payment == "paid":
        q = q.filter(settled=True)
    if payment == "pending":
        q = q.filter(checking=True, settled=False)
    if payment == "unpaid":
        q = q.filter(checking=False, settled=False)
    status = r.GET.get("renewal")
    if status == "renewed":
        q = q.filter(renewed=True)
    elif status == "pending":
        q = q.filter(waiting=True)
    elif status == "eligible":
        q = q.filter(
            complete=False,
            waiting=False,
            state="active",
            numbered=True,
            excluding=False,
        ).exclude(pk__in=Item.objects.filter(approved=None).values("athlete"))
    elif status == "new":
        q = q.filter(complete=True, renewed=False)
    rows = page_of(
        r,
        q.order_by("name", "pk").prefetch_related(
            "identifier_set",
            "profile",
            Prefetch(
                "item_set",
                queryset=Item.objects.order_by("-approved", "-pk"),
                to_attr="history",
            ),
        ),
    )
    for a in rows:
        a.display_id = identity_for(r, a)
        last = next((it for it in a.history if it.approved), None)
        correction = getattr(a, "profile", None)
        a.current = (
            correction
            if correction and (not last or correction.updated > last.approved)
            else last or next(iter(a.history), None)
        )
        a.can_renew = (
            a.numbered
            and a.state == "active"
            and not a.excluding
            and not a.complete
            and not any(not i.approved for i in a.history)
            and s
            and s.opened("renew")
        )
    return dict(
        pages=rows,
        available_orgs=Organization.objects.order_by("name") if staff else [],
        season=s,
        seasons=Season.objects.all(),
        term=term,
        transfer_open=s and s.opened("transfer"),
    )


@require_GET
def directory(r):
    if not r.user.is_authenticated:
        raise PermissionDenied
    ctx = directory_context(r, roster(r.user), season_for(r))
    log(r, "roster")
    return render(r, "directory.html", ctx)


def funds(q):
    def total(rows, k):
        return rows.aggregate(v=Sum(k))["v"] or 0

    expected = total(q.exclude(submitted=None), "total")
    paid = total(Payment.objects.filter(batch__in=q, status="verified"), "amount")
    return [
        (tr("المستحق الإجمالي", "Expected"), expected),
        (tr("سداد مؤكد", "Verified"), paid),
        (tr("الرصيد المستحق", "Outstanding"), expected - paid),
    ]


@require_GET
def organization(r, pk):
    u = r.user
    if not u.is_authenticated or not (can(u, "organizations") or money_access(u)):
        raise PermissionDenied
    org = get_object_or_404(Organization, pk=pk)
    s = (
        None
        if r.GET.get("tab") == "history" and r.GET.get("season") == "all"
        else season_for(r)
    )
    tabs = []

    def tab(key, ar, en):
        tabs.append((key, tr(ar, en)))

    tab("info", "الهيئة", "Information")
    if can(u, "roster"):
        tab("athletes", "اللاعبون", "Athletes")
    if can(u, "review") or can(u, "roster"):
        tab("requests", "الطلبات", "Applications")
    if money_access(u):
        tab("payments", "المعاملات المالية", "Transactions")
        tab("receipts", "الإيصالات", "Receipts")
    if can(u, "issue") or can(u, "deliver"):
        tab("cards", "الكارنيهات والتسليم", "Cards and delivery")
    if can(u, "move") or can(u, "exclude"):
        tab("moves", "الانتقالات والاستبعاد", "Transfers and exclusions")
    if can(u, "organizations"):
        tab("admins", "المفوضون", "Administrators")
    if can(u, "audit"):
        tab("history", "السجل التاريخي", "Activity")
    view = r.GET.get("tab", "info")
    if view not in dict(tabs):
        raise PermissionDenied
    q = Batch.objects.filter(org=org, season=s, submitted__isnull=False).order_by(
        "-created"
    )
    items = (
        Item.objects.filter(batch__in=q)
        .select_related("athlete", "batch", "card")
        .order_by("-pk")
    )
    current = Athlete.objects.filter(org=org, identifier__isnull=False).distinct()
    athletes = (
        current
        if not s or s.active
        else Athlete.objects.filter(pk__in=items.values("athlete"))
    )
    stats = []
    ctx = dict(
        org=org,
        tabs=tabs,
        tab=view,
        season=s,
        seasons=Season.objects.all(),
        stats=stats,
    )
    if view == "info":
        from .seasonal import registered, outstanding_roster, custody, forecast

        if can(u, "organizations"):
            ctx["decision"] = (
                org.approval_set.select_related("applicant").order_by("-pk").first()
            )
        if can(u, "roster"):
            population = registered(athletes, s)
            active = population.filter(
                pk__in=Item.objects.filter(season=s, approved__isnull=False).values(
                    "athlete"
                )
            ).count()
            issued = items.filter(card__isnull=False).prefetch_related(
                "card__delivery_set"
            )
            handed = sum(custody(i.card) == "delivered" for i in issued)
            outstanding = (
                outstanding_roster(s, org).count()
                if s and s.active
                else population.count() - active
            )
            stats.extend(
                [
                    (tr("إجمالي اللاعبين", "Registered athletes"), population.count()),
                    (tr("ساري القيد بالموسم", "Current"), active),
                    (tr("لم يجددوا القيد", "Still to renew"), outstanding),
                    (tr("الكارنيهات الصادرة", "Issued cards"), len(issued)),
                    (tr("الكارنيهات المسلمة", "Delivered"), handed),
                    (tr("بانتظار التسليم", "Awaiting handover"), len(issued) - handed),
                ]
            )
        if money_access(u):
            ctx["projection"] = forecast(s, org)
    if view == "athletes":
        ctx.update(directory_context(r, athletes, s))
    if view in ("requests", "cards"):
        ctx["pages"] = page_of(
            r, items if view == "requests" else items.filter(approved__isnull=False)
        )
    if view in ("payments", "receipts"):
        payments = (
            Payment.objects.filter(batch__in=q)
            .select_related("batch", "verifier")
            .order_by("-pk")
        )
        ctx["pages"] = page_of(
            r, payments if view == "payments" else payments.exclude(receipt=None)
        )
    if view == "moves":
        if can(u, "move"):
            ctx["transfers"] = Transfer.objects.filter(
                Q(source=org) | Q(destination=org)
            ).select_related("athlete", "source", "destination")
        if can(u, "exclude"):
            ctx["cases"] = Case.objects.filter(organization=org, category="exclude")
    if view == "admins":
        ctx["admins"] = org.user_set.filter(is_staff=False).select_related("approval")
    if view == "history":
        from .history import timeline

        ctx["pages"] = page_of(r, timeline(u, org, s, money_access(u)))
    log(r, "organization " + view, org)
    return render(r, "organization.html", ctx)


@require_GET
def athlete(r, pk):
    u = r.user
    if not u.is_authenticated:
        raise PermissionDenied
    a = get_object_or_404(roster(u), pk=pk)
    history = a.item_set.select_related("season", "batch__org", "card").order_by(
        "-season__start", "-pk"
    )
    if not u.is_staff:
        history = (
            history.filter(batch__org=u.org)
            if u.org_id
            else history.filter(batch__user=u, batch__org=None)
        )
    else:
        history = history.exclude(batch__submitted=None)
    docs = not u.is_staff or can(u, "documents") or can(u, "review")
    payments = (
        Payment.objects.filter(batch__in=history.values("batch"))
        .select_related("batch")
        .order_by("-pk")
        if not u.is_staff or money_access(u)
        else []
    )
    transfers = (
        a.transfer_set.all()
        if can(u, "move")
        else (
            a.transfer_set.filter(Q(source=u.org) | Q(destination=u.org))
            if u.org_id and not u.is_staff
            else []
        )
    )
    current = history.filter(season__active=True).first()
    previous = profile(a) or current
    log(r, "athlete profile", a)
    return render(
        r,
        "athlete.html",
        dict(
            a=a,
            current=current,
            previous=previous,
            photo=(
                Document.objects.filter(
                    item__in=history, label=PHOTO, file__kind="jpeg"
                )
                .order_by("-pk")
                .first()
                if docs
                else None
            ),
            documents=docs,
            history=history.prefetch_related("document_set", "card__delivery_set"),
            payments=payments,
            transfers=transfers,
            masked=identity_for(r, a),
            detached=Case.objects.filter(
                athlete=a, category="exclude", status="approved"
            ).exists()
            and not a.org_id,
            warning=previous and education_warning(a, previous.stage),
            exclusions=(
                a.case_set.filter(category="exclude") if can(u, "exclude") else []
            ),
            transfer_open=Season.objects.filter(active=True).first(),
        ),
    )


REASONS = {
    "retirement": ("اعتزال", "Retirement"),
    "stopped": ("توقف عن المشاركة", "Stopped participating"),
    "termination": ("انتهاء الارتباط بالنادي", "Affiliation ended"),
    "death": ("وفاة", "Deceased"),
    "incorrect": ("قيد بالخطأ", "Incorrect affiliation"),
    "other": ("سبب آخر", "Other"),
}


def visible_cases(u):
    q = Case.objects.select_related("athlete", "organization", "requester").order_by(
        "-pk"
    )
    if not u.is_staff:
        return (
            q.filter(organization=u.org)
            if u.org_id
            else q.filter(requester=u, organization=None)
        )
    kinds = []
    if can(u, "exclude") or can(u, "finance"):
        kinds.append("exclude")
        if not can(u, "exclude"):
            financial_items = Item.objects.filter(
                athlete_id=OuterRef("athlete_id"),
                batch__org_id=OuterRef("organization_id"),
            ).filter(
                Q(approved=None) | Q(batch__payment__status__in=["pending", "verified"])
            )
            q = q.filter(~Q(category="exclude") | Exists(financial_items))
    if can(u, "correct"):
        kinds.append("correct")
    return q.filter(category__in=kinds)


def needs_finance(case):
    return (
        case.category == "exclude"
        and Item.objects.filter(athlete=case.athlete, batch__org=case.organization)
        .filter(
            Q(approved=None) | Q(batch__payment__status__in=["pending", "verified"])
        )
        .exists()
    )


def check_actor(r):
    u = r.user
    if not u.is_authenticated:
        raise PermissionDenied
    if (
        r.method == "POST"
        and u.is_staff
        and time.time() - r.session.get("mfa", 0) > 300
    ):
        raise PermissionDenied


@require_http_methods(["GET", "POST"])
def request_case(r, pk, category):
    check_actor(r)
    u = r.user
    if u.is_staff or (category == "exclude" and not u.org_id):
        raise PermissionDenied
    a = get_object_or_404(roster(u), pk=pk)

    class RequestForm(f.Form):
        reason = (
            f.ChoiceField(
                choices=[(k, tr(*v)) for k, v in REASONS.items()],
                label=tr("السبب", "Reason"),
            )
            if category == "exclude"
            else f.CharField(
                max_length=150, label=tr("الحقل المطلوب تصحيحه", "Field to correct")
            )
        )
        notes = f.CharField(
            max_length=1500,
            widget=f.Textarea,
            label=tr("تفاصيل الطلب دون أرقام هوية", "Details without identity numbers"),
        )
        evidence = f.FileField(
            required=False, label=tr("مستند داعم", "Supporting document")
        )

    form = RequestForm(r.POST if r.method == "POST" else None, r.FILES or None)
    if form.is_valid():
        d = form.cleaned_data
        try:
            with transaction.atomic():
                a = get_object_or_404(roster(u).select_for_update(), pk=pk)
                if category == "exclude":
                    require(
                        not Transfer.objects.filter(
                            athlete=a, decision="pending"
                        ).exists(),
                        tr("يوجد طلب انتقال معلق.", "A transfer is pending."),
                    )
                    require(
                        d["evidence"]
                        or not ExclusionRule.objects.filter(
                            reason=d["reason"], evidence_required=True
                        ).exists(),
                        tr(
                            "يلزم إرفاق مستند لهذا السبب.",
                            "Supporting evidence is required.",
                        ),
                    )
                case = Case.objects.create(
                    athlete=a,
                    organization=u.org,
                    requester=u,
                    category=category,
                    reason=d["reason"],
                    notes=d["notes"],
                    evidence=store(d["evidence"]) if d["evidence"] else None,
                )
                log(r, "request " + category, case)
                Notice.objects.create(user=u, body="تم تقديم الطلب / Request submitted")
            return redirect("case", key=case.pk)
        except IntegrityError:
            form.add_error(
                None, tr("يوجد طلب قيد المراجعة.", "A request is already open.")
            )
        except ValidationError as e:
            form.add_error(None, e)
    return render(
        r,
        "home.html",
        dict(
            form=form,
            athlete=a,
            title=(
                tr("طلب استبعاد لاعب من النادي", "Request athlete exclusion")
                if category == "exclude"
                else tr("طلب تصحيح بيانات", "Request a correction")
            ),
        ),
    )


def cases(r):
    check_actor(r)
    if r.user.is_staff and not any(
        can(r.user, p) for p in ["exclude", "correct", "finance"]
    ):
        raise PermissionDenied
    return render(r, "cases.html", dict(pages=page_of(r, visible_cases(r.user))))


@require_http_methods(["GET", "POST"])
def case_view(r, key):
    check_actor(r)
    u = r.user
    case = get_object_or_404(visible_cases(u), pk=key)
    financial = needs_finance(case)
    reviewer = can(u, "exclude" if case.category == "exclude" else "correct")
    finance = can(u, "finance") and financial
    reply = case.status == "more" and case.requester_id == u.pk
    choices = [("", "—")]
    if reviewer:
        choices.extend(
            [
                ("more", tr("طلب استكمال", "Request information")),
                ("approved", tr("اعتماد", "Approve")),
                ("declined", tr("رفض", "Reject")),
            ]
        )
    if finance:
        choices.append(
            ("finance", tr("تأكيد المراجعة المالية", "Record financial review"))
        )
    if reply:
        choices.append(("reply", tr("إرسال الإيضاح", "Send clarification")))

    class Decision(f.Form):
        decision = f.ChoiceField(choices=choices, label=tr("القرار", "Decision"))
        reason = f.CharField(
            max_length=500,
            required=False,
            widget=f.Textarea,
            label=tr("السبب أو الإيضاح", "Reason or clarification"),
        )
        effective = f.DateField(
            required=False,
            widget=f.DateInput(attrs={"type": "date"}),
            label=tr("تاريخ نفاذ الاستبعاد", "Exclusion effective date"),
        )
        file = f.FileField(
            required=False, label=tr("مرفق إضافي", "Additional evidence")
        )

    form = Decision(r.POST if r.method == "POST" else None, r.FILES or None)
    if not reply:
        form.fields.pop("file")
    if not reviewer or case.category != "exclude":
        form.fields.pop("effective")
    if r.method == "POST" and (
        len(choices) == 1 or case.status not in ["pending", "more"]
    ):
        raise PermissionDenied
    if form.is_valid():
        d = form.cleaned_data
        decision = d["decision"]
        try:
            with transaction.atomic():
                c = get_object_or_404(
                    visible_cases(u).select_related(None).select_for_update(),
                    pk=key,
                    status__in=["pending", "more"],
                )
                a = Athlete.objects.select_for_update().get(pk=c.athlete_id)
                require(a.org_id == c.organization_id)
                require(
                    decision == "approved" or d["reason"],
                    tr("أدخل سبب القرار.", "Provide a reason."),
                )
                if decision == "finance":
                    require(
                        not a.item_set.filter(approved=None).exists(),
                        tr(
                            "أكمل الطلبات المعلقة قبل تأكيد المراجعة المالية.",
                            "Resolve pending applications before recording clearance.",
                        ),
                    )
                    c.finance = u
                    c.finance_at = timezone.now()
                    c.finance_note = d["reason"]
                elif decision == "reply":
                    require(c.status == "more" and u.pk == c.requester_id)
                    c.notes += "\n" + d["reason"]
                    c.status = "pending"
                    if d.get("file"):
                        c.evidence = store(d["file"])
                    c.finance = None
                    c.finance_at = None
                else:
                    if decision == "approved" and c.category == "exclude":
                        require(
                            c.evidence_id
                            or not ExclusionRule.objects.filter(
                                reason=c.reason, evidence_required=True
                            ).exists(),
                            tr("يلزم إرفاق مستند لهذا السبب.", "Evidence is required."),
                        )
                        require(c.status == "pending")
                        require(
                            not needs_finance(c)
                            or (c.finance_id and c.finance_id != u.pk),
                            tr(
                                "يلزم استكمال الإجراءات المستقلة.",
                                "Independent clearance required.",
                            ),
                        )
                        require(
                            not a.item_set.filter(approved=None).exists(),
                            tr(
                                "استكمل الطلبات المعلقة قبل الاستبعاد.",
                                "Resolve pending registrations before exclusion.",
                            ),
                        )
                        require(not a.transfer_set.filter(decision="pending").exists())
                        require(
                            d["effective"]
                            and timezone.localtime(c.submitted).date()
                            <= d["effective"]
                            <= timezone.localdate(),
                            tr(
                                "اختر تاريخًا من تقديم الطلب حتى اليوم.",
                                "Select an effective date from submission through today.",
                            ),
                        )
                        c.effective = d["effective"]
                        a.org = None
                        a.save(update_fields=["org"])
                    c.status = decision
                    c.reply = d["reason"]
                    c.reviewer = u
                    c.reviewed = timezone.now()
                c.save()
                log(r, "case " + decision, c)
                Notice.objects.create(
                    user=c.requester, body=f"تحديث الطلب / Case update · {c.ref}"
                )
            return redirect("case", key=key)
        except ValidationError as e:
            form.add_error(None, e)
    return render(
        r,
        "cases.html",
        dict(
            case=case,
            financial=financial and (not u.is_staff or money_access(u)),
            form=(
                form
                if len(choices) > 1 and case.status in ["pending", "more"]
                else None
            ),
            reason=(
                tr(*REASONS[case.reason]) if case.category == "exclude" else case.reason
            ),
        ),
    )
