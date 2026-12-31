"""Operational read models. All state changes use the existing audited services."""

from decimal import Decimal
from django import forms
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET
from .models import (
    Batch,
    Item,
    Policy,
    Claim,
    Season,
    Organization,
    Athlete,
    User,
    Event,
    cipher,
)
from .workflow import tr, template_allowed, applicable, documents_ready
from .guard import can, log
from .details import money_access, identity_for
from .wording import state


def check(u, *roles):
    if not u.is_authenticated or not any(can(u, k) for k in roles):
        raise PermissionDenied


def admin_access(u):
    check(u, "review", "correct", "documents", "finalize", "roster")


def finance_access(u):
    if not u.is_authenticated or not money_access(u):
        raise PermissionDenied


@require_GET
def configuration(r, templates=False):
    if not r.user.is_staff or not r.user.is_superuser:
        raise PermissionDenied
    return render(
        r,
        "configuration.html",
        dict(
            templates=templates,
            policies=[p for p in Policy.objects.all() if template_allowed(p)],
            title=(
                tr("نماذج المستندات الرسمية", "Official document templates")
                if templates
                else tr("الإعدادات", "Settings")
            ),
        ),
    )


def masked(a):
    return "••••••••••" + cipher().decrypt(a.identity).decode()[-4:] if a else "—"


def claims(r):
    check(r.user, "review")
    rows = Paginator(
        Claim.objects.filter(status="pending").select_related("user").order_by("-pk"),
        20,
    ).get_page(r.GET.get("claim_page"))
    for c in rows:
        from .services import historical_match

        c.match = historical_match(c)
        c.masked = masked(c.match)
    return rows


def review_events(i):
    return (
        Event.objects.filter(
            Q(
                action__in=["review", "correct", "ask", "answer", "finalize"],
                target=str(i.pk),
            )
            | Q(action="document", target__in=[str(d.pk) for d in i.document_set.all()])
        )
        .select_related("actor")
        .order_by("-pk")
    )


def payments(b):
    # The two conditional unique constraints on Payment allow one live
    # transaction per batch and one live claim per exact bank/reference.
    attempts = sorted(b.payment_set.all(), key=lambda p: p.pk, reverse=True)
    b.attempts = attempts
    b.latest = attempts[0] if attempts else None
    valid_total = b.total > 0 and b.total == sum(i.fee for i in b.item_set.all())
    b.paid = next(
        (
            p
            for p in attempts
            if valid_total
            and p.status == "verified"
            and p.amount == b.total
            and p.verifier_id
            and b.submitted
        ),
        None,
    )
    b.allocated = b.paid.amount if b.paid else Decimal(0)
    b.due = b.total - b.allocated
    b.payment_state = (
        "verified" if b.paid else b.latest.status if b.latest else "unpaid"
    )
    if not b.paid and b.payment_state == "verified":
        b.payment_state = "invalid"
    b.short = bool(b.latest and b.latest.amount < b.total)
    from .seasonal import payment_label

    b.difference = b.total - b.latest.amount if b.latest else None
    b.payment_label = payment_label(b)
    b.group_payment = len(b.item_set.all()) > 1 or hasattr(b, "selection")
    b.tone = "bad" if b.short or b.payment_state == "invalid" else b.payment_state
    for p in attempts:
        p.replaced = p != b.latest and p.status == "invalid"
    return b


def batches():
    return (
        Batch.objects.filter(submitted__isnull=False, combined_into=None)
        .select_related("org", "season", "user", "selection")
        .prefetch_related(
            "payment_set__bank",
            "payment_set__verifier",
            "item_set__athlete__identifier_set",
            "item_set__reviewer",
            "item_set__approved_by",
            "item_set__card__delivery_set",
        )
        .order_by("-submitted", "ref")
    )


@require_GET
def review(r, pk):
    u = r.user
    admin_access(u)
    i = get_object_or_404(Item, pk=pk, batch__submitted__isnull=False)
    b = payments(i.batch)
    editable = not i.approved and i.athlete.org_id == b.org_id
    ready = documents_ready(i, True)
    from .clearance import seal

    stale = i.status == "reviewed" and i.clearance != seal(i)
    pending = editable and not i.question
    show_docs = can(u, "review") or can(u, "documents")
    from .workflow import profile
    import json

    history = list(review_events(i))
    if can(u, "review") or can(u, "correct"):
        labels = dict(
            status=tr("حالة المستند", "Document status"),
            name=tr("الاسم", "Name"),
            phone=tr("الهاتف", "Phone"),
            governorate=tr("المحافظة", "Governorate"),
            coach=tr("المدرب", "Coach"),
            stage=tr("المرحلة الدراسية", "Education"),
        )
        for event in history:
            if event.changes:
                event.diff = [
                    (labels[k], *(map(state, values) if k == "status" else values))
                    for k, values in json.loads(cipher().decrypt(event.changes)).items()
                    if k in labels
                ]
    log(r, "open review", i)
    source = r.GET.get("from")
    if source not in ("all", "renew", "new", "multi"):
        source = "review"
    return render(
        r,
        "review.html",
        dict(
            title=b.ref,
            parent="/?view=" + source,
            parent_label=tr("قائمة الطلبات", "Request queue"),
            i=i,
            b=b,
            docs=applicable(i) if show_docs else [],
            masked=identity_for(r, i.athlete),
            ready=ready,
            edit=editable,
            pending=pending,
            history=history,
            previous=profile(i.athlete) if editable and i.kind == "renew" else None,
            may_review=pending and ready and (i.status != "reviewed" or stale),
            final=pending
            and ready
            and i.status == "reviewed"
            and b.paid
            and b.paid.receipt_id
            and b.paid.verifier_id != u.pk
            and not stale
            and i.athlete.state == "active"
            and i.stage
            and i.coach,
        ),
    )


@require_GET
def finance(r, ref):
    finance_access(r.user)
    b = payments(get_object_or_404(batches(), ref=ref))
    from .clearance import inspect_batch, reference_conflict

    inspect_batch(b)
    conflict = any(
        reference_conflict(p.reference.strip(), p.pk)
        for p in b.attempts
        if p.status in ("pending", "verified")
    )
    for payment in b.attempts:
        if payment.receipt_id:
            payment.upload = Event.objects.filter(action="receipt", target=str(payment.pk)).select_related("actor").order_by("-pk").first()
    log(r, "open finance", b)
    source = r.GET.get("from")
    return render(
        r,
        "finance.html",
        dict(
            b=b,
            title=b.ref,
            parent="/?view="
            + (source if source in ("receipts", "transactions") else "payments"),
            parent_label=tr("قائمة السداد", "Payment queue"),
            can_verify=b.eligible and not conflict,
            conflict=conflict,
        ),
    )


def controls(r, tab, comparison=None):
    report = tab == "reports"
    money = tab in ("payments", "transactions", "receipts") or (
        report and money_access(r.user)
    )
    if not money_access(r.user) and ("reference" in r.GET or "status" in r.GET):
        raise PermissionDenied
    data = r.GET.copy()
    if comparison:
        data["season"] = comparison.name
    seasons = Season.objects.order_by("-start")
    active = seasons.filter(active=True).first()
    if "season" not in data:
        data["season"] = active.name if active else ""
    if (
        data.get("season", "").isdigit()
        and not seasons.filter(name=data["season"]).exists()
    ):
        data["season"] = next(
            (s.name for s in seasons if str(s.pk) == data["season"]), data["season"]
        )
    if "status" not in data and tab == "payments":
        data["status"] = "pending"
    if "approval" not in data and tab == "review":
        data["approval"] = "actionable"
    form = forms.Form(data)

    def field(key, ar, en, values=None, search=False):
        label = tr(ar, en)
        if values is None:
            form.fields[key] = forms.CharField(
                label=label, required=False, max_length=160, strip=key != "reference"
            )
        else:
            form.fields[key] = forms.ChoiceField(
                label=label,
                required=False,
                choices=[
                    (
                        "",
                        (
                            tr("كل المواسم", "All seasons")
                            if key == "season"
                            else tr("الكل", "All")
                        ),
                    )
                ]
                + list(values),
                widget=forms.Select(attrs={"class": "searchable"} if search else {}),
            )

    from .models import Region

    field(
        "region",
        "منطقة ألعاب القوى",
        "Athletics region",
        [(x.name, x.name) for x in Region.objects.order_by("name")],
    )
    field("season", "الموسم", "Season", [(s.name, s.name) for s in seasons])
    field(
        "organization",
        "الهيئة",
        "Organization",
        [(o.name, o.name) for o in Organization.objects.order_by("name")],
        True,
    )
    if tab not in ("new", "renew", "multi"):
        field(
            "kind",
            "نوع الطلب",
            "Request type",
            [
                ("new", state("new")),
                ("renew", state("renew")),
                ("multi", tr("تجديد جماعي", "Batch renewal")),
            ],
        )
    if money:
        field(
            "status",
            "حالة السداد",
            "Payment status",
            [(k, state(k)) for k in ("pending", "verified", "unpaid", "invalid")]
            + [
                ("short", tr("مبلغ ناقص", "Insufficient")),
                ("replaced", tr("إثبات مستبدل", "Replaced evidence")),
            ],
        )
    if report or not money:
        field(
            "approval",
            "حالة المراجعة",
            "Administrative status",
            [
                ("actionable", tr("تحتاج إجراء", "Action required")),
                ("open", tr("غير مكتمل", "Open")),
            ]
            + [(k, state(k)) for k in ("pending", "reviewed", "approved")],
        )
    for k, ar, en in [
        ("start", "من تاريخ التقديم", "Submitted from"),
        ("end", "حتى", "Through"),
    ]:
        form.fields[k] = forms.DateField(
            required=False,
            label=tr(ar, en),
            widget=forms.DateInput(attrs={"type": "date"}),
        )
    if report or not money or money_access(r.user):
        field("athlete", "اسم اللاعب أو رقم القيد", "Name or registration number")
    field("batch", "مرجع الطلب", "Request reference")
    if money:
        if not report or money_access(r.user):
            field("reference", "مرجع البنك", "Bank reference")
        field(
            "employee",
            "الموظف",
            "Employee",
            [
                (u.username, u.get_full_name() or u.username)
                for u in User.objects.filter(is_staff=True).order_by("username")
            ],
            True,
        )
    if form.is_valid():
        d = form.cleaned_data
        for key, model in (("organization", Organization), ("season", Season)):
            if d.get(key) and model.objects.filter(name=d[key]).count() > 1:
                form.add_error(
                    key,
                    tr(
                        "الاسم مكرر. راجع مسؤول النظام.",
                        "Duplicate name. Contact the administrator.",
                    ),
                )
        if d.get("start") and d.get("end") and d["start"] > d["end"]:
            form.add_error("end", tr("راجع الفترة", "Invalid range"))
    return form


def filtered(form, tab):
    if not form.is_valid():
        return []
    d = form.cleaned_data
    q = batches()
    for k, lookup in [
        ("season", "season__name"),
        ("organization", "org__name"),
        ("region", "org__region"),
        ("start", "submitted__date__gte"),
        ("end", "submitted__date__lte"),
        ("batch", "ref__icontains"),
    ]:
        if d.get(k):
            q = q.filter(**{lookup: d[k]})
    kind = tab if tab in ("new", "renew", "multi") else d.get("kind")
    if kind == "renew":
        q = q.filter(selection__isnull=True)
    if kind == "multi":
        q = q.filter(selection__isnull=False)
    result = []
    for b in q:
        payments(b)
        status = d.get("status")
        if status == "short":
            if not b.short:
                continue
        elif status == "replaced":
            if not any(p.replaced for p in b.attempts):
                continue
        elif status and status != b.payment_state:
            continue
        if tab == "receipts" and not (b.paid and b.paid.receipt_id):
            continue
        if d.get("reference") and not any(
            d["reference"].casefold() in p.reference.casefold() for p in b.attempts
        ):
            continue
        items = list(b.item_set.all())
        b.size = len(items)
        b.kinds = (
            tr("تجديد جماعي", "Batch renewal")
            if hasattr(b, "selection")
            else " · ".join(sorted({state(i.kind) for i in items}))
        )
        employee = d.get("employee")
        if employee and not any(
            p.verifier_id and p.verifier.username == employee for p in b.attempts
        ):
            if tab != "reports":
                continue
            items = [
                i
                for i in items
                if employee
                in (
                    getattr(i.reviewer, "username", None),
                    getattr(i.approved_by, "username", None),
                )
            ]
        b.selected = []
        for i in items:
            if kind in ("new", "renew") and i.kind != kind:
                continue
            if tab in ("cards", "delivery") and not i.approved:
                continue
            a = i.athlete
            name = d.get("athlete")
            if (
                name
                and name.casefold() not in a.name.casefold()
                and not any(name == n.value for n in a.identifier_set.all())
            ):
                continue
            approval = d.get("approval")
            if approval == "actionable":
                from .clearance import seal

                if i.approved or i.question:
                    continue
                if (
                    i.status == "reviewed"
                    and i.clearance == seal(i)
                    and not (b.paid and b.paid.receipt_id)
                    and documents_ready(i, True)
                ):
                    continue
            elif approval and (
                i.approved if approval == "open" else i.status != approval
            ):
                continue
            i.batch = b
            b.selected.append(i)
        if b.selected:
            result.append(b)
    return result


@require_GET
def queue(r, tab):
    from .seasonal import custody, forecast

    money = tab in ("payments", "transactions", "receipts")
    if money:
        finance_access(r.user)
    elif tab == "delivery":
        check(r.user, "deliver")
    elif tab == "cards":
        check(r.user, "issue", "deliver")
    else:
        admin_access(r.user)
    form = controls(r, tab)
    rows = filtered(form, tab)
    if tab == "transactions" and r.GET.get("projection"):
        rows = [
            b for b in rows if not b.paid and any(i.kind == "renew" for i in b.selected)
        ]
    if not money:
        rows = [i for b in rows for i in b.selected]
    if tab in ("cards", "delivery") and r.GET.get("custody"):
        rows = [
            i for i in rows if custody(getattr(i, "card", None)) == r.GET["custody"]
        ]
    pages = Paginator(rows, 20).get_page(r.GET.get("page"))
    if not money and tab not in ("cards", "delivery"):
        for i in pages:
            i.complete = documents_ready(i)
            from .clearance import reason, seal

            i.reviewable = not reason(i, review=True) and (
                i.status != "reviewed" or i.clearance != seal(i)
            )
    extra = {}
    if (
        tab == "review"
        and can(r.user, "review")
        and (r.user.is_superuser or not can(r.user, "finance"))
    ):
        extra["claims"] = claims(r)
    extra["drafts"] = Item.objects.none()
    if (
        tab in ("all", "new")
        and form.is_valid()
        and not any(
            form.cleaned_data.get(k) for k in ("start", "end", "approval", "employee")
        )
        and form.cleaned_data.get("kind") in ("", None, "new")
    ):
        d = form.cleaned_data
        drafts = Item.objects.filter(kind="new", batch__submitted=None).select_related(
            "batch__org", "athlete"
        )
        if d.get("season"):
            drafts = drafts.filter(season__name=d["season"])
        if d.get("organization"):
            drafts = drafts.filter(batch__org__name=d["organization"])
        if d.get("region"):
            drafts = drafts.filter(batch__org__region=d["region"])
        if d.get("athlete"):
            drafts = drafts.filter(athlete__name__icontains=d["athlete"])
        if d.get("batch"):
            drafts = drafts.filter(batch__ref__icontains=d["batch"])
        extra["drafts"] = drafts
    if tab == "transactions" and r.GET.get("projection") and form.is_valid():
        d = form.cleaned_data
        season = Season.objects.filter(name=d.get("season")).first()
        org = (
            Organization.objects.filter(name=d.get("organization")).first()
            if d.get("organization")
            else None
        )
        if season:
            extra["projection"] = forecast(season, org, d.get("region"))
    return render(
        r, "queue.html", dict(tab=tab, money=money, pages=pages, filters=form, **extra)
    )


from .analytics import reports
