"""Common season definitions used by lists, totals and reports."""

from decimal import Decimal
from django.db.models import Exists, OuterRef, Q
from .models import Athlete, Item, Case, Identifier
from .workflow import open_exclusion
from .registration import tr


def registered(q, s):
    q = q.filter(Exists(Identifier.objects.filter(athlete=OuterRef("pk"))))
    if s and not s.active:
        q = q.filter(
            Q(
                pk__in=Item.objects.filter(
                    season__start__lte=s.start, approved__isnull=False
                ).values("athlete")
            )
            | Q(historicalregistration__season__lte=s.start.year)
        )
    return q


def unassigned():
    return Q(
        pk__in=Athlete.objects.filter(
            historicalregistration__pending_affiliation=True
        ).values("pk")
    ) | Q(
        org=None,
        pk__in=Case.objects.filter(category="exclude", status="approved").values(
            "athlete"
        ),
    )


def renewals(s, org=None):
    if not s:
        return Athlete.objects.none()
    q = (
        registered(Athlete.objects.all(), s)
        .exclude(unassigned())
        .exclude(historicalregistration__next_season__gt=s.start.year)
    )
    if org:
        q = q.filter(org=org)
    return (
        q.filter(state="active")
        .exclude(pk__in=Item.objects.filter(season=s, kind="new").values("athlete"))
        .exclude(open_exclusion())
    )


def outstanding_roster(s, org=None):
    return renewals(s, org).exclude(
        pk__in=Item.objects.filter(season=s, approved__isnull=False).values("athlete")
    )


def unsubmitted(s, org=None):
    return renewals(s, org).exclude(
        pk__in=Item.objects.filter(season=s, batch__submitted__isnull=False).values(
            "athlete"
        )
    )


def finance_batches(s, org=None):
    from .models import Batch

    q = Batch.objects.filter(season=s, submitted__isnull=False, combined_into=None)
    if org:
        q = q.filter(org=org)
    return q.prefetch_related("item_set", "payment_set")


def forecast(s, org=None, region=None):
    from .operations import payments

    charged = paid = future = zero = Decimal("0.00")
    sources = finance_batches(s, org)
    if region:
        sources = sources.filter(org__region=region)
    free_count = club_count = 0
    renewal_charges = renewal_paid = zero
    for batch in sources:
        payments(batch)
        charged += batch.total
        paid += batch.allocated
        for item in batch.item_set.all():
            if item.kind == "renew":
                renewal_charges += item.fee
                if batch.paid:
                    renewal_paid += item.fee
    if s and s.active:
        missing = unsubmitted(s, org)
        if region:
            missing = missing.filter(org__region=region)
        free_count = missing.filter(org=None).count()
        club_count = missing.exclude(org=None).count()
        future = free_count * s.free_renew + club_count * s.club_renew
    return dict(
        projected=renewal_charges + future,
        free_count=free_count,
        club_count=club_count,
        free_rate=s.free_renew if s else None,
        club_rate=s.club_renew if s else None,
        season_id=s.pk if s else None,
        org_id=org.pk if org else None,
        renewal_due=renewal_charges - renewal_paid,
        charged=charged,
        paid=paid,
        due=charged - paid,
        future=future,
        remaining=renewal_charges - renewal_paid + future,
        renewal_paid=renewal_paid,
    )


def custody(card):
    if not card:
        return "waiting"
    return "delivered" if card.shipment_id or card.delivery_set.all() else "ready"


def payment_label(b):
    if b.paid:
        return tr("تم اعتماد السداد بالكامل", "Paid in full")
    if not b.latest:
        return tr("غير مسدد الرسوم", "Unpaid")
    if b.payment_state == "invalid":
        return tr("إثبات مرفوض", "Evidence rejected")
    if b.difference:
        return tr(
            "المبلغ المقدم غير مطابق للرسوم المطلوبة",
            "Submitted amount does not match the required fee",
        )
    return tr(
        "المبلغ مطابق — بانتظار التحقق المالي", "Amount matches — awaiting verification"
    )


def overview(u, s):
    from .guard import can
    from .templatetags.portal import egp

    org = u.org if not u.is_staff else None
    items = Item.objects.filter(season=s, batch__submitted__isnull=False)
    if org:
        items = items.filter(batch__org=org)
    metrics = []
    charts = []

    def metric(ar, en, n, url):
        metrics.append((tr(ar, en), n, url))

    def graph(ar, en, labels, values, money=False):
        charts.append(
            dict(
                title=tr(ar, en),
                labels=labels,
                values=values,
                kind="doughnut",
                unit=tr("ج.م", "EGP") if money else "",
                empty=not any(values),
            )
        )

    if org or can(u, "roster"):
        base = registered(
            Athlete.objects.filter(org=org) if org else Athlete.objects.all(), s
        )
        current = base.filter(
            Q(
                pk__in=Item.objects.filter(season=s, approved__isnull=False).values(
                    "athlete"
                )
            )
            | Q(historicalregistration__season=s.start.year)
        ).count()
        remaining = outstanding_roster(s, org).count()
        metric(
            "اللاعبون المجددون",
            "Renewed players",
            items.filter(kind="renew", approved__isnull=False).count(),
            "/roster/?renewal=renewed",
        )
        metric("إجمالي اللاعبين", "Registered athletes", base.count(), "/roster/")
        metric(
            "ساري القيد بالموسم",
            "Registered this season",
            current,
            "/roster/?registration=current",
        )
        metric(
            "لم يجددوا القيد",
            "Still to renew",
            remaining,
            "/roster/?registration=remaining",
        )
        graph(
            "القيد الموسمي",
            "Season registration",
            [tr("ساري القيد", "Current"), tr("لم يجدد القيد", "Still to renew")],
            [current, remaining],
        )
    if org or any(
        can(u, k) for k in ("review", "correct", "documents", "finalize", "roster")
    ):
        metric(
            "الطلبات قيد المراجعة",
            "Applications under review",
            items.filter(approved=None).count(),
            "/?view=requests&approval=open" if org else "/?view=all&approval=open",
        )
    if org or any(can(u, k) for k in ("finance", "receipt", "reconcile")):
        amounts = forecast(s, org)
        metric(
            "الرسوم المحصلة",
            "Collected fees",
            egp(amounts["paid"]),
            "/?view=payments&paid=1" if org else "/?view=transactions&status=verified",
        )
        metric(
            "رسوم الطلبات غير المسددة",
            "Outstanding submitted fees",
            egp(amounts["due"]),
            "/?view=payments" if org else "/?view=transactions",
        )
        metric(
            "إيراد تجديد محتمل لطلبات لم تقدم",
            "Potential unsubmitted renewals",
            egp(amounts["future"]),
            (
                "/?view=payments&projection=1"
                if org
                else "/?view=transactions&projection=1"
            ),
        )
        graph(
            "رسوم التجديد",
            "Renewal fees",
            [tr("المحصل", "Collected"), tr("المتبقي", "Remaining")],
            [amounts["renewal_paid"], amounts["renewal_due"]],
            True,
        )
    if org or can(u, "issue") or can(u, "deliver"):
        issued = (
            items.filter(approved__isnull=False, card__isnull=False)
            .select_related("batch", "card")
            .prefetch_related("card__delivery_set")
        )
        count = sum(custody(i.card) == "delivered" for i in issued)
        metric(
            "الكارنيهات المسلمة",
            "Cards delivered",
            count,
            "/?view=cards&custody=delivered",
        )
        metric(
            "الكارنيهات بانتظار التسليم",
            "Cards awaiting handover",
            len(issued) - count,
            "/?view=cards&custody=ready",
        )
        graph(
            "تسليم الكارنيهات",
            "Card delivery",
            [tr("تم التسليم", "Delivered"), tr("لم يتم التسليم", "Ready")],
            [count, len(issued) - count],
        )
    return metrics, charts
