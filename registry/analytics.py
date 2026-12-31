"""One filtered dataset for the screen, workbook and printable report."""

from collections import Counter
from decimal import Decimal
import io, os, sys, subprocess, shutil
from pathlib import Path
from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import render
from django.template.loader import render_to_string
from django.utils import timezone, translation
from django.views.decorators.http import require_GET
from .models import Item, Season, Athlete
from .guard import log, can
from .details import money_access
from .registration import tr
from .wording import state
from .templatetags.portal import option


def sections():
    return dict(
        admin=tr("التقرير الإداري", "Administrative report"),
        finance=tr("التقرير المالي", "Financial report"),
        people=tr("تقرير الأندية والمؤسسات", "Organizations"),
        cards=tr("تقرير الكارنيهات والتسليم", "Cards and handover"),
        history=tr("مقارنة المواسم", "Season comparison"),
        staff=tr("تقرير أداء الموظفين", "Employee performance"),
    )


def dataset(batches, d, section, financial):
    items = [i for b in batches for i in b.selected]
    athletes = {i.athlete_id: i.athlete for i in items}
    approved = [i for i in items if i.approved]
    renew = {i.athlete_id for i in approved if i.kind == "renew"}
    seasons = Season.objects.order_by("start")
    if d.get("season"):
        seasons = seasons.filter(name=d["season"])
    from .seasonal import custody, registered, outstanding_roster, forecast
    from .models import Organization

    season = seasons.first() if d.get("season") else None
    club = (
        Organization.objects.filter(name=d["organization"]).first()
        if d.get("organization")
        else None
    )
    broad = not any(
        d.get(k)
        for k in (
            "batch",
            "reference",
            "status",
            "approval",
            "kind",
            "employee",
            "start",
            "end",
            "athlete",
        )
    )
    remaining = len({i.athlete_id for i in items if i.kind == "renew"} - renew)
    projection = None
    if broad and season and season.active:
        pending_roster = outstanding_roster(season, club)
        if d.get("region"):
            pending_roster = pending_roster.filter(org__region=d["region"])
        remaining = pending_roster.count()
        if section == "finance":
            projection = forecast(season, club, d.get("region"))
    if section == "people":
        people = registered(Athlete.objects.all(), season)
        if d.get("region"):
            people = people.filter(org__region=d["region"])
        if not broad:
            people = people.filter(pk__in=athletes.keys())
        elif club:
            people = people.filter(org=club)
        athletes = {a.pk: a for a in people.select_related("org")}
    total = sum((i.fee for i in items), Decimal(0))
    paid = sum((i.fee for i in items if i.batch.paid), Decimal(0))
    fees = Counter()
    volume = Counter()
    for s in seasons:
        fees[s.name] = 0
        volume[s.name] = 0
    for i in items:
        volume[i.season.name] += 1
        if i.batch.paid:
            fees[i.season.name] += i.fee
    attempts = [p for b in batches for p in b.attempts]
    cards = [i.card for i in items if hasattr(i, "card")]
    final = sum(custody(c) == "delivered" for c in cards)
    metrics = []
    charts = []
    rows = []
    currency = tr("ج.م", "EGP")

    def enabled(group):
        return section in group.split()

    def metric(group, ar, en, n, unit=""):
        if enabled(group) and (financial or unit != currency):
            metrics.append((tr(ar, en), n, unit))

    def plot(group, ar, en, values, kind="bar", unit=""):
        if enabled(group) and (financial or unit != currency):
            charts.append(
                dict(
                    title=tr(ar, en),
                    labels=list(values),
                    values=list(values.values()),
                    kind=kind,
                    unit=unit,
                    empty=not any(values.values()),
                )
            )

    drafts = 0
    if broad and section == "admin":
        new = Item.objects.filter(kind="new", batch__submitted=None)
        if season:
            new = new.filter(season=season)
        if club:
            new = new.filter(batch__org=club)
        if d.get("region"):
            new = new.filter(batch__org__region=d["region"])
        drafts = new.count()
    new_count = sum(i.kind == "new" for i in items) + drafts
    metric("admin history", "طلبات القيد الجديد", "New registrations", new_count)
    metric(
        "admin history",
        "طلبات التجديد",
        "Renewal applications",
        sum(i.kind == "renew" for i in items),
    )
    if drafts:
        metric(
            "admin",
            "مسودات ضمن القيد الجديد",
            "New registration drafts included",
            drafts,
        )
    historical = 0
    if broad and season:
        from .models import HistoricalRegistration

        history = HistoricalRegistration.objects.filter(season=season.start.year)
        if club:
            history = history.filter(organization=club)
        if d.get("region"):
            history = history.filter(region__name=d["region"])
        historical = history.count()
    metric("admin", "ساري القيد", "Current", len(approved) + historical)
    metric("admin people", "اللاعبون الذين تم تجديدهم", "Renewed players", len(renew))
    metric("admin", "قيد المراجعة", "Under review", len(items) - len(approved))
    metric("admin people", "لم يجددوا القيد", "Still to renew", remaining)
    if section == "people":
        metrics.insert(
            0, (tr("إجمالي اللاعبين", "Registered athletes"), len(athletes), "")
        )
    metric("finance history", "رسوم الطلبات المقدمة", "Submitted fees", total, currency)
    metric("finance history", "الرسوم المحصلة", "Collected fees", paid, currency)
    metric("finance", "الرصيد غير المسدد", "Outstanding", total - paid, currency)
    metric(
        "finance",
        "نسبة التحصيل",
        "Collection rate",
        round(100 * paid / total, 2) if total else "—",
        "%" if total else "",
    )
    metric(
        "finance",
        "المعاملات قيد التحقق",
        "Awaiting verification",
        sum(b.payment_state == "pending" for b in batches),
    )
    metric("finance", "اللاعبون المجددون", "Renewed players", len(renew))
    metric("finance", "لم يجددوا القيد", "Still to renew", remaining)
    if projection:
        metric(
            "finance",
            "إجمالي رسوم التجديد المتوقعة",
            "Projected renewal fees",
            projection["projected"],
            currency,
        )
        metric(
            "finance",
            "المتبقي لاستكمال التجديد",
            "Remaining to renew",
            projection["remaining"],
            currency,
        )
    metric("cards", "الكارنيهات الصادرة", "Issued cards", len(cards))
    metric("cards", "الكارنيهات المسلمة", "Delivered cards", final)
    metric(
        "cards", "الكارنيهات بانتظار التسليم", "Awaiting handover", len(cards) - final
    )
    metric("staff", "اعتمادات إدارية", "Administrative approvals", len(approved))
    if financial:
        metric(
            "staff",
            "اعتمادات مالية",
            "Financial approvals",
            sum(bool(b.paid) for b in batches),
        )
    plot(
        "admin",
        "القيد والتجديد",
        "Registration requests",
        {
            state("new"): new_count,
            state("renew"): sum(i.kind == "renew" for i in items),
        },
    )
    plot(
        "people",
        "اللاعبون حسب النوع",
        "Athletes by gender",
        {state(k): sum(a.gender == k for a in athletes.values()) for k in ("M", "F")},
        "doughnut",
    )
    free = tr("حر", "Free")
    affiliations = set()
    if section == "people":
        from .seasonal import unassigned

        detached = set(
            Athlete.objects.filter(unassigned()).values_list("pk", flat=True)
        )
        affiliations = {
            (
                a.pk,
                (
                    str(a.org)
                    if a.org
                    else tr("دون جهة", "Unassigned") if a.pk in detached else free
                ),
            )
            for a in athletes.values()
        }
        plot(
            "people",
            "نوع الجهة",
            "Affiliation",
            Counter(
                tr("نادي", "Club") if a.org_id else free
                for a in athletes.values()
                if a.pk not in detached
            ),
            "doughnut",
        )
    plot(
        "people",
        "اللاعبون حسب الهيئة",
        "Athletes by organization",
        Counter(sorted(o for _, o in affiliations)),
    )
    plot(
        "people admin",
        "حالة التجديد",
        "Renewal status",
        {
            tr("ساري القيد", "Current"): len(approved),
            tr("لم يجددوا", "Not renewed"): remaining,
        },
        "doughnut",
    )
    plot(
        "finance",
        "الرسوم والتحصيل",
        "Expected and verified",
        {tr("المتوقع", "Expected"): total, tr("المؤكد", "Verified"): paid},
        "bar",
        currency,
    )
    plot(
        "finance",
        "توزيع المستحقات",
        "Collection balance",
        {tr("المؤكد", "Verified"): paid, tr("المتبقي", "Outstanding"): total - paid},
        "doughnut",
        currency,
    )
    plot(
        "history finance",
        "الإيراد حسب الموسم",
        "Verified revenue by season",
        fees,
        "line",
        currency,
    )
    plot("history admin", "الطلبات حسب الموسم", "Entries by season", volume, "line")
    plot(
        "cards",
        "حركة الكارنيهات",
        "Card delivery",
        {
            tr("تم التسليم", "Delivered"): final,
            tr("لم يتم التسليم", "Ready"): len(cards) - final,
        },
        "doughnut",
    )
    approvals = Counter(str(i.approved_by) for i in approved if i.approved_by_id)
    if financial:
        approvals.update(str(b.paid.verifier) for b in batches if b.paid)
    plot("staff", "الاعتمادات حسب الموظف", "Approvals by employee", approvals)
    if enabled("history"):
        for name, count in volume.items():
            rows.append(
                (
                    name,
                    f"{count} · {fees[name]:,.2f} {currency}" if financial else count,
                )
            )
    if enabled("admin"):
        rows.extend(
            (tr("المدرب", "Coach") + " / " + k, n)
            for k, n in Counter(i.coach for i in items).items()
        )
    if enabled("finance") and financial:
        rows.extend(
            (
                b.ref + " · " + p.reference,
                state(p.status)
                + (" · " + tr("مستبدل", "Replaced") if p.replaced else ""),
            )
            for b in batches
            for p in b.attempts
        )
    return dict(metrics=metrics, charts=charts, rows=rows)


def export(r, ctx, kind):
    if not can(r.user, "export"):
        raise PermissionDenied
    if kind == "xlsx":
        from openpyxl import Workbook

        book = Workbook()
        ws = book.active
        ws.sheet_view.rightToLeft = not ctx["en"]
        ws.column_dimensions["A"].width = 54
        ws.column_dimensions["B"].width = 42

        def add(*values):
            ws.append(list(values))
            for cell in ws[ws.max_row]:
                if isinstance(cell.value, str):
                    cell.data_type = "s"
                if isinstance(cell.value, Decimal):
                    cell.number_format = "#,##0.00"

        add("EAF", ctx["title"])
        add(tr("تاريخ التقرير", "Generated"), ctx["generated"])
        for k, v in ctx["summary"]:
            add(k, v)
        for row in ctx["metrics"]:
            add(*row)
        for graph in ctx["charts"]:
            add(graph["title"], graph["unit"])
            for k, v in zip(graph["labels"], graph["values"]):
                add(k, v)
        for row in ctx["rows"]:
            add(*row)
        out = io.BytesIO()
        book.save(out)
        response = HttpResponse(
            out.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    else:
        for c in ctx["charts"]:
            c["pairs"] = list(zip(c["labels"], c["values"]))
        ctx["printing"] = kind == "print"
        markup = render_to_string("print_report.html", ctx)
        if kind == "print":
            log(r, "export", ctx["section"], "print")
            return HttpResponse(markup)
        bundled = Path(sys.executable).parent.parent / "node" / "bin" / "node.exe"
        node = str(bundled) if bundled.exists() else shutil.which("node")
        if not node:
            return HttpResponse(
                tr("محرك الطباعة غير متاح", "Print engine unavailable"), status=503
            )
        env = dict(
            os.environ,
            NODE_PATH=os.pathsep.join(
                [
                    str(Path(node).parent.parent / "node_modules"),
                    str(Path(node).parent / "node_modules"),
                    os.getenv("NODE_PATH", ""),
                ]
            ),
        )
        try:
            pdf = subprocess.run(
                [node, str(settings.BASE / "print_pdf.cjs")],
                input=markup.encode(),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=45,
                check=True,
                env=env,
            ).stdout
            if not pdf.startswith(b"%PDF"):
                raise ValueError()
        except (subprocess.SubprocessError, OSError, ValueError):
            return HttpResponse(
                tr("تعذر إنشاء الملف، استخدم الطباعة.", "PDF unavailable. Use Print."),
                status=503,
            )
        response = HttpResponse(pdf, content_type="application/pdf")
    response["Content-Disposition"] = (
        f'attachment; filename="EAF-{ctx["section"]}.{kind}"'
    )
    log(r, "export", ctx["section"], kind)
    return response


@require_GET
def reports(r):
    from .operations import controls, filtered, check

    check(r.user, "reports")
    section = r.GET.get("section", "admin")
    names = sections()
    if not money_access(r.user):
        names.pop("finance")
        if section == "finance" or any(k in r.GET for k in ("status", "reference")):
            raise PermissionDenied
    if section not in names:
        return HttpResponseBadRequest()
    form = controls(r, "reports")
    data = filtered(form, "reports")
    ctx = (
        dataset(data, form.cleaned_data, section, money_access(r.user))
        if form.is_valid()
        else dict(metrics=[], charts=[], rows=[])
    )
    comparison = None
    if section == "history" and form.is_valid() and form.cleaned_data.get("season"):
        current = Season.objects.get(name=form.cleaned_data["season"])
        comparison = (
            Season.objects.filter(start__lt=current.start).order_by("-start").first()
        )
        if comparison:
            previous = controls(r, "reports", comparison)
            older = dataset(
                filtered(previous, "reports"),
                previous.cleaned_data,
                section,
                money_access(r.user),
            )
            for chart, prior in zip(ctx["charts"], older["charts"]):
                chart["labels"] = prior["labels"] + chart["labels"]
                chart["values"] = prior["values"] + chart["values"]
                chart["empty"] = not any(chart["values"])
    summary = (
        [(tr("مقارنة مع", "Compared with"), comparison.name)] if comparison else []
    )
    for f in form:
        value = f.value()
        if value and hasattr(f.field, "choices"):
            value = dict(f.field.choices).get(value, "—")
        if value or f.name in ("season", "start", "end"):
            summary.append((f.label, value or tr("الكل", "All")))
    ctx.update(
        filters=form,
        section=section,
        sections=names,
        title=names[section],
        summary=summary,
        generated=timezone.localtime().strftime("%Y-%m-%d %H:%M %Z"),
        en=translation.get_language() == "en",
    )
    log(r, "report", section)
    for kind in ("xlsx", "pdf", "print"):
        if r.GET.get(kind):
            if not form.is_valid():
                return HttpResponseBadRequest()
            return export(r, ctx, kind)
    return render(r, "analytics.html", ctx)
