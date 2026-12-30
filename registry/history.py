"""Read the organization timeline from existing business records and audit events."""

from django.db.models import Q
from django.utils import timezone
from .guard import can
from .models import Season, Transfer, Case, Event
from .registration import tr
from .wording import state
from .templatetags.portal import egp


def timeline(user, org, season, financial):
    periods = list(Season.objects.order_by("-start"))
    rows = []

    def add(
        kind,
        description,
        when,
        actor,
        status,
        detail,
        ref="",
        athlete=None,
        period=None,
        url=None,
    ):
        if not period and when:
            day = timezone.localdate(when)
            period = next((s for s in periods if s.start <= day <= s.end), None)
        if season and season != period:
            return
        rows.append(
            dict(
                kind=kind,
                description=description,
                when=when,
                actor=actor,
                status=status,
                detail=detail,
                ref=ref,
                athlete=athlete,
                season=period,
                url=url,
            )
        )

    batches = org.batch_set.select_related(
        "selection", "season", "user"
    ).prefetch_related(
        "item_set__athlete",
        "item_set__card__delivery_set__actor",
        "item_set__card__shipment",
    )
    if season:
        batches = batches.filter(season=season)
    if financial:
        batches = batches.prefetch_related("payment_set__verifier")
    review = any(
        can(user, k) for k in ("review", "correct", "documents", "finalize", "roster")
    )
    for b in batches:
        items = list(b.item_set.all())
        if review:
            for i in items:
                kind = (
                    tr("تجديد جماعي", "Batch renewal")
                    if hasattr(b, "selection")
                    else state(i.kind)
                )
                add(
                    kind,
                    (
                        tr("تقديم طلب اللاعب", "Athlete application submitted")
                        if b.submitted
                        else tr("إنشاء مسودة", "Draft created")
                    ),
                    b.submitted or b.created,
                    b.user,
                    state(i.status if b.submitted else "draft"),
                    tr("عدد اللاعبين في الطلب", "Athletes in request")
                    + f" · {len(items)}",
                    b.ref,
                    i.athlete,
                    b.season,
                    f"/review/{i.pk}/" if b.submitted else None,
                )
                if i.approved:
                    add(
                        kind,
                        tr("إتمام الاعتماد النهائي", "Final approval"),
                        i.approved,
                        i.approved_by,
                        state("approved"),
                        tr("اعتماد القيد للموسم", "Season registration approved"),
                        b.ref,
                        i.athlete,
                        b.season,
                        f"/review/{i.pk}/",
                    )
        if financial:
            for p in b.payment_set.all():
                detail = tr("المبلغ المقدم", "Submitted amount") + " " + egp(p.amount)
                url = f"/finance/{b.ref}/?from=transactions"
                name = items[0].athlete if len(items) == 1 and review else None
                add(
                    tr("السداد", "Payment"),
                    tr("رفع إثبات السداد", "Payment evidence uploaded"),
                    p.submitted,
                    b.user,
                    state(p.status),
                    detail,
                    b.ref,
                    name,
                    b.season,
                    url,
                )
                for event in Event.objects.filter(
                    action__in=["verify", "reject", "returnproof", "receipt"],
                    target=str(p.pk),
                ).select_related("actor"):
                    from .wording import caption

                    add(
                        tr("المراجعة المالية", "Finance review"),
                        caption(event.action),
                        event.created,
                        event.actor,
                        state(p.status),
                        detail,
                        b.ref,
                        name,
                        b.season,
                        url,
                    )
        if can(user, "deliver") or can(user, "issue"):
            for i in items:
                card = getattr(i, "card", None)
                if not card:
                    continue
                deliveries = list(card.delivery_set.all())
                for d in deliveries:
                    if d.final:
                        continue
                    add(
                        tr("تسليم الكارنيه", "Card delivery"),
                        (
                            tr("تسليم لشركة الشحن", "Courier handover")
                            if card.shipment_id
                            else tr(
                                "تسليم لمندوب الهيئة", "Club representative handover"
                            )
                        ),
                        d.created,
                        d.actor,
                        tr("تم التسليم", "Delivered"),
                        tr("المستلم", "Recipient") + " " + d.receiver,
                        b.ref,
                        i.athlete,
                        b.season,
                    )
                if card.shipment_id and not deliveries:
                    ship = card.shipment
                    event = Event.objects.filter(
                        action="ship", target=str(ship.pk)
                    ).first()
                    add(
                        tr("تسليم الكارنيه", "Card delivery"),
                        tr("تسليم لشركة الشحن", "Courier handover"),
                        event.created if event else None,
                        event.actor if event else None,
                        tr("تم التسليم", "Delivered"),
                        f"{ship.date} · {ship.tracking}",
                        b.ref,
                        i.athlete,
                        b.season,
                    )
    if can(user, "organizations"):
        for a in org.approval_set.select_related("employee", "applicant"):
            add(
                tr("اعتماد الهيئة", "Organization authorization"),
                tr("مراجعة تفويض ممثل الهيئة", "Representative authorization"),
                a.decided or a.applicant.date_joined,
                a.employee or a.applicant,
                state(a.status),
                a.reason or a.applicant.get_full_name() or a.applicant.username,
            )
    if can(user, "move"):
        for t in Transfer.objects.filter(
            Q(source=org) | Q(destination=org)
        ).select_related("source", "destination", "athlete", "employee"):
            submission = Event.objects.filter(
                action="transfer", target=str(t.pk)
            ).first()
            add(
                tr("انتقال لاعب", "Transfer"),
                tr("طلب انتقال", "Transfer request"),
                t.created,
                submission.actor if submission else None,
                state(t.decision),
                tr("من ", "From ")
                + str(t.source)
                + tr(" إلى ", " to ")
                + str(t.destination),
                t.ref,
                t.athlete,
            )
            event = Event.objects.filter(action="decide", target=str(t.pk)).first()
            if event:
                add(
                    tr("انتقال لاعب", "Transfer"),
                    tr("قرار الانتقال", "Transfer decision"),
                    event.created,
                    event.actor,
                    state(t.decision),
                    t.effective or t.destination,
                    t.ref,
                    t.athlete,
                )
    if can(user, "exclude"):
        for c in Case.objects.filter(
            organization=org, category="exclude"
        ).select_related("requester", "athlete", "reviewer"):
            add(
                tr("استبعاد لاعب", "Exclusion"),
                tr("تقديم طلب الاستبعاد", "Exclusion requested"),
                c.submitted,
                c.requester,
                state(c.status),
                c.notes,
                c.ref,
                c.athlete,
                url=f"/cases/{c.pk}/",
            )
            if c.reviewed:
                add(
                    tr("استبعاد لاعب", "Exclusion"),
                    tr("قرار الاستبعاد", "Exclusion decision"),
                    c.reviewed,
                    c.reviewer,
                    state(c.status),
                    c.reply or c.notes,
                    c.ref,
                    c.athlete,
                    url=f"/cases/{c.pk}/",
                )
    return sorted(
        rows,
        key=lambda row: row["when"].timestamp() if row["when"] else 0,
        reverse=True,
    )
