"""Shared checks for the single application and batch payment routes."""

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction, IntegrityError
from django.shortcuts import render, redirect
from django.utils.crypto import salted_hmac
from django.views.decorators.http import require_POST, require_http_methods
from django.contrib import messages
from .models import Batch, Item, Payment, Selection, Athlete
from .workflow import documents_ready, applicable, rules
from .registration import tr
from .guard import can, log
from .templatetags.portal import language
from . import sessions


def seal(i):
    a = i.athlete
    values = (
        i.pk,
        i.season_id,
        i.kind,
        str(i.fee),
        i.stage,
        i.coach,
        i.guardian,
        a.pk,
        a.org_id,
        a.owner_id,
        a.digest,
        a.name,
        a.gender,
        a.birth,
        a.phone,
        a.governorate,
        sorted(rules(i).items()),
        sorted((d.pk, d.file_id, d.status) for d in applicable(i)),
    )
    return salted_hmac(
        "approved-application", repr(values), algorithm="sha256"
    ).hexdigest()


def reason(i, review=False):
    a = i.athlete
    if (
        i.approved
        or not i.batch.submitted
        or i.season_id != i.batch.season_id
        or a.org_id != i.batch.org_id
        or (not a.org_id and a.owner_id != i.batch.user_id)
        or i.kind not in ("renew", "new")
        or a.state != "active"
        or i.fee <= 0
    ):
        return tr("يلزم الرجوع إلى الاتحاد", "Contact the federation")
    if not review:
        return ""
    if getattr(getattr(a, "historicalregistration", None), "needs_update", False):
        return tr("البيانات تحتاج إلى تحديث", "Data update required")
    if i.question:
        return i.question
    if not i.coach.strip() or not i.stage.strip():
        return tr("استكمال بيانات اللاعب", "Complete athlete details")
    docs = applicable(i)
    missing = [
        language(d.label) for d in docs if not d.file_id or d.status == "correction"
    ]
    if missing:
        return (
            tr("مطلوب استيفاء البيانات", "Corrections needed")
            + " — "
            + "، ".join(missing)
        )
    if not documents_ready(i, True):
        return tr("بانتظار مراجعة المستندات", "Awaiting document approval")
    return ""


def inspect_batch(b, lock=False):
    items = b.item_set.order_by("pk")
    if lock:
        items = items.select_for_update()
        list(
            Athlete.objects.select_for_update()
            .filter(pk__in=b.item_set.values("athlete"))
            .order_by("pk")
        )
    rows = list(items)
    for i in rows:
        i.blocker = reason(i)
    b.lines = rows
    b.blocked = [i for i in rows if i.blocker]
    b.eligible = bool(
        rows
        and len({i.kind for i in rows}) == 1
        and not b.combined_into_id
        and not b.blocked
        and b.total > 0
        and b.total == sum(i.fee for i in rows)
    )
    b.payable = (
        b.eligible
        and not b.payment_set.filter(status__in=["verified", "pending"]).exists()
    )
    b.can_split = bool(b.org_id and len(rows) > 1 and not b.payment_set.exists())
    return b


def reference_conflict(key, exclude=None):
    live = Payment.objects.filter(status__in=["pending", "verified"]).exclude(
        pk=exclude
    )
    if not key or live.filter(reference_key=key).exists():
        return True
    # Imported or colliding historical rows may lack the unique comparison key.
    unkeyed = live.filter(reference_key__isnull=True).values_list(
        "reference", flat=True
    )
    return any(ref.strip() == key for ref in unkeyed.iterator())


def require_payment(b, data):
    inspect_batch(b, True)
    if not b.payable:
        raise PermissionDenied
    if data["amount"] != b.total:
        raise ValidationError(
            tr("يلزم سداد إجمالي الرسوم بالكامل.", "The full amount is required.")
        )
    ids = data.pop("confirmed_items", [])
    if (len(b.lines) > 1 or hasattr(b, "selection")) and (
        sorted(ids) != sorted(str(i.pk) for i in b.lines)
    ):
        raise ValidationError(
            tr(
                "راجع القائمة وأكد المبلغ الإجمالي.",
                "Confirm the listed athletes and total.",
            )
        )
    key = data["reference"].strip()
    if reference_conflict(key):
        raise ValidationError(
            tr(
                "راجع الرقم المرجعي، لا يجوز استخدامه مرتين.",
                "Check the reference. Duplicate use is prohibited.",
            )
        )
    data["reference_key"] = key


@require_POST
def approve_many(r):
    from .services import process

    if not can(r.user, "review") or sessions.now() - r.session["mfa"] > 300:
        raise PermissionDenied
    ids = r.POST.getlist("items")
    if (
        not ids
        or len(ids) > 100
        or len(set(ids)) != len(ids)
        or not all(x.isdecimal() and len(x) < 19 for x in ids)
        or not r.POST.get("checked")
    ):
        raise PermissionDenied
    try:
        with transaction.atomic():
            for pk in sorted(map(int, ids)):
                result = process(
                    r,
                    "review",
                    pk,
                    dict(checked=True, guardian=str(pk) in r.POST.getlist("guardian")),
                )
                log(r, "review", result, "bulk")
        messages.success(
            r,
            tr("تم اعتماد أهلية اللاعبين المحددين.", "Selected applications approved."),
        )
    except (Item.DoesNotExist, ValidationError, IntegrityError):
        messages.error(
            r,
            tr(
                "لم يعتمد أي طلب. راجع أهلية كل لاعب والمستندات وموافقة ولي الأمر.",
                "No approvals saved. Check eligibility, documents and guardians.",
            ),
        )
    return redirect("/?view=review")


@require_http_methods(["GET", "POST"])
def selection(r):
    from .services import scope

    if not r.user.is_authenticated or r.user.is_staff or not r.user.org_id:
        raise PermissionDenied
    scope(r.user)
    q = Batch.objects.filter(
        org=r.user.org,
        submitted__isnull=False,
        combined_into=None,
        payment__isnull=True,
        item__approved=None,
        item__athlete__org=r.user.org,
    ).distinct()
    rows = []
    for b in q.select_related("season"):
        lines = inspect_batch(b).lines
        if all(i.athlete.org_id == r.user.org_id and not i.approved for i in lines):
            rows.extend(lines)
    if r.method == "POST":
        ids = r.POST.getlist("items")
        if (
            not ids
            or len(ids) > 500
            or len(ids) != len(set(ids))
            or any(not x.isdecimal() or len(x) > 18 for x in ids)
        ):
            return render(
                r,
                "payment_select.html",
                dict(lines=rows, error=tr("اختر اللاعبين.", "Select athletes.")),
                status=400,
            )
        selected = [i for i in rows if str(i.pk) in ids]
        if len(selected) != len(ids):
            raise PermissionDenied
        for i in rows:
            i.selected = str(i.pk) in ids
        if (
            any(i.blocker for i in selected)
            or len({(i.season_id, i.kind) for i in selected}) != 1
        ):
            return render(
                r,
                "payment_select.html",
                dict(
                    lines=rows,
                    error=tr(
                        "تعذر تجميع الطلبات المحددة. اختر نفس الموسم ونوع الطلب.",
                        "Select eligible entries of one season and type.",
                    ),
                ),
                status=400,
            )
        with transaction.atomic():
            parents = list(
                Batch.objects.select_for_update()
                .filter(org=r.user.org, pk__in={i.batch_id for i in selected})
                .order_by("pk")
            )
            for parent in parents:
                inspect_batch(parent, True)
                if (
                    any(
                        i.athlete.org_id != r.user.org_id or i.approved
                        for i in parent.lines
                    )
                    or parent.combined_into_id
                    or parent.payment_set.exists()
                    or parent.total != sum(i.fee for i in parent.lines)
                ):
                    raise PermissionDenied
            chosen = [i for b in parents for i in b.lines if str(i.pk) in ids]
            if (
                len(chosen) != len(ids)
                or any(i.blocker for i in chosen)
                or len({(i.season_id, i.kind) for i in chosen}) != 1
            ):
                raise PermissionDenied
            if len(parents) == 1 and len(chosen) == len(parents[0].lines):
                dest = parents[0]
            else:
                dest = Batch.objects.create(
                    user=r.user,
                    org=r.user.org,
                    season=parents[0].season,
                    submitted=max(b.submitted for b in parents),
                    total=sum(i.fee for i in chosen),
                    is_group=len(chosen) > 1,
                )
                if len(chosen) > 1 and chosen[0].kind == "renew":
                    Selection.objects.create(batch=dest)
                for i in chosen:
                    i.origin_id = i.origin_id or i.batch_id
                    i.batch = dest
                    i.save(update_fields=["origin", "batch"])
                for b in parents:
                    rest = [i for i in b.lines if i not in chosen]
                    if rest:
                        b.total = sum(i.fee for i in rest)
                    else:
                        b.combined_into = dest
                    b.save(update_fields=["total", "combined_into"])
                    log(
                        r,
                        "payment selection",
                        b,
                        dest.ref + " " + ",".join(str(i.pk) for i in chosen),
                    )
        return redirect(f"/do/payment/{dest.pk}/")
    return render(r, "payment_select.html", dict(lines=rows))


@require_POST
@transaction.atomic
def cancel_renewal(r, pk):
    from django.utils import timezone
    from django.shortcuts import get_object_or_404
    from .guard import operational
    from .models import User, Notice

    if not r.user.is_authenticated or r.user.is_staff:
        raise PermissionDenied
    u = get_object_or_404(User.objects.select_for_update(), pk=r.user.pk,
                          org_id=r.user.org_id, is_active=True, epoch=r.user.epoch)
    if not operational(u) or r.POST.get("no_transfer") != "yes":
        raise PermissionDenied
    from .services import scope
    b = get_object_or_404(Batch.objects.select_for_update(), pk=pk, **scope(u),
                          combined_into=None, submitted__isnull=False)
    inspect_batch(b, True)
    if b.payment_set.exists() or not b.payable or any(i.kind != "renew" for i in b.lines):
        raise PermissionDenied
    ids = {str(i.pk) for i in b.lines}
    if set(r.POST.getlist("lines")) != ids:
        raise PermissionDenied
    remove = set(r.POST.getlist("remove"))
    if r.POST.get("all") == "yes":
        remove = ids
    if not remove or not remove <= ids:
        raise PermissionDenied
    stamp = timezone.now()
    old = b.total
    b.item_set.filter(pk__in=remove).update(cancelled_at=stamp)
    b.total = sum(i.fee for i in b.lines if str(i.pk) not in remove)
    if not b.total:
        b.cancelled_at = stamp
    b.save(update_fields=["total", "cancelled_at"])
    r.session.pop(f"picked-{u.pk}-{u.org_id}-{b.season_id}-last", None)
    log(r, "cancel renewal", b, f"{b.ref} {old} -> {b.total}; no transfer confirmed")
    for i in b.lines:
        if str(i.pk) in remove:
            log(r, "remove renewal", i, b.ref)
    Notice.objects.create(user=u, body=f"تحديث طلب التجديد / Renewal updated · {b.ref}")
    return redirect("/?view=requests")
