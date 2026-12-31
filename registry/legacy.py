"""A proposal never changes an athlete until evidence is verified by staff."""

import json, time
from django import forms
from django.db import IntegrityError, transaction
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods
from .models import (
    Athlete,
    Item,
    HistoricalRegistration,
    IdentityUpdate,
    Organization,
    HeldIdentity,
    cipher,
    timezone,
)
from .services import digest, notify
from .guard import can, log
from .registration import tr, decode_id
from .workflow import age, sync_documents
from .storage import store


class Proposal(forms.Form):
    name = forms.CharField(max_length=160)
    national = forms.CharField(
        max_length=14, widget=forms.PasswordInput(render_value=False)
    )
    proof = forms.FileField()

    def clean_national(self):
        return decode_id(self.cleaned_data["national"])[0]


def encode(data):
    return cipher().encrypt(json.dumps(data, ensure_ascii=False).encode())


@sensitive_post_parameters()
@require_http_methods(["GET", "POST"])
def update(r, pk):
    u = r.user
    if not u.is_authenticated:
        raise PermissionDenied
    if u.is_staff and not (can(u, "review") and can(u, "correct")):
        raise PermissionDenied
    if u.is_staff and time.time() - r.session.get("mfa", 0) > 300:
        return render(r, "challenge.html", status=403)
    item = get_object_or_404(
        Item, pk=pk, batch__submitted__isnull=False, approved=None, kind="renew"
    )
    a = item.athlete
    if not u.is_staff and (
        not a.org_id
        and a.owner_id != u.pk
        or a.org_id != u.org_id
        or item.batch.org_id != u.org_id
    ):
        raise PermissionDenied
    record = get_object_or_404(
        HistoricalRegistration, athlete=a, needs_update=True, pending_affiliation=False
    )
    pending = IdentityUpdate.objects.filter(record=record, status="pending").first()
    form = (
        Proposal(r.POST or None, r.FILES or None, initial={"name": a.name})
        if not u.is_staff and not pending
        else None
    )
    if form:
        form.fields["name"].label = tr("الاسم الصحيح", "Correct name")
        form.fields["national"].label = tr("الرقم القومي الصحيح", "Correct national ID")
        form.fields["proof"].label = tr(
            "مستند رسمي يثبت التصحيح", "Supporting identity document"
        )
    error = ""
    if r.method == "POST":
        try:
            with transaction.atomic():
                item = Item.objects.select_for_update().get(pk=pk, approved=None)
                a = Athlete.objects.select_for_update().get(pk=item.athlete_id)
                record = HistoricalRegistration.objects.select_for_update().get(
                    pk=record.pk, needs_update=True
                )
                if (
                    a.org_id != item.batch.org_id
                    or not u.is_staff
                    and (a.org_id != u.org_id or not a.org_id and a.owner_id != u.pk)
                ):
                    raise PermissionDenied
                if u.is_staff:
                    if not pending or r.POST.get("proposal") != str(pending.pk):
                        raise PermissionDenied
                    pending = IdentityUpdate.objects.select_for_update().get(
                        pk=pending.pk, status="pending", record=record
                    )
                    decision = r.POST.get("decision")
                    reason = r.POST.get("reason", "").strip()
                    if (
                        decision not in ("approved", "returned")
                        or not 0 < len(reason) <= 400
                    ):
                        raise ValidationError(
                            tr("أدخل سبب القرار.", "Explain the decision.")
                        )
                    if decision == "approved":
                        if not r.POST.get("verified"):
                            raise ValidationError(
                                tr(
                                    "تحقق من الهوية والمستندات.",
                                    "Verify the identity and evidence.",
                                )
                            )
                        data = json.loads(cipher().decrypt(pending.proposal))
                        n, birth, sex = decode_id(data["national"])
                        if (
                            Athlete.objects.exclude(pk=a.pk)
                            .filter(digest=digest(n))
                            .exists()
                            or HeldIdentity.objects.filter(
                                fingerprint=digest(n)
                            ).exists()
                        ):
                            raise ValidationError(
                                tr(
                                    "تعارض في الهوية. أحل الحالة للمراجعة.",
                                    "Identity conflict. Refer for review.",
                                )
                            )
                        old = dict(
                            name=a.name,
                            national=cipher().decrypt(a.identity).decode(),
                            birth=str(a.birth),
                            gender=a.gender,
                            issues=record.issues,
                        )
                        new = dict(
                            name=data["name"],
                            national=n,
                            birth=str(birth),
                            gender=sex,
                            issues=[],
                        )
                        pending._changes = encode(dict(previous=old, corrected=new))
                        a.name = data["name"]
                        a.identity = cipher().encrypt(n.encode())
                        a.digest = digest(n)
                        a.birth = birth
                        a.gender = sex
                        a.save()
                        record.needs_update = False
                        record.save(update_fields=["needs_update"])
                        item.athlete = a
                        item.guardian = (
                            age(
                                birth,
                                timezone.localtime(
                                    (item.origin or item.batch).created
                                ).date(),
                            )
                            < item.season.guardian_under
                        )
                        item.reviewer = None
                        item.clearance = ""
                        item.status = "pending"
                        item.save()
                        sync_documents(item, True)
                        notify(
                            item.batch,
                            "تم التحقق من تحديث الهوية، استكمل المستندات / Identity updated. Complete documents",
                        )
                    else:
                        notify(
                            item.batch,
                            "يلزم تصحيح الهوية / Identity correction required · "
                            + reason,
                        )
                    pending.status = decision
                    pending.reviewer = u
                    pending.decided = timezone.now()
                    pending.reason = reason
                    pending.save()
                    log(r, "identity " + decision, pending, "item " + str(pk))
                    return redirect(f"/review/{pk}/")
                if not form:
                    raise PermissionDenied
                if form.is_valid():
                    d = form.cleaned_data
                    proposal = IdentityUpdate.objects.create(
                        record=record,
                        requested_by=u,
                        proposal=encode(dict(name=d["name"], national=d["national"])),
                        proof=store(d["proof"]),
                    )
                    log(r, "identity submitted", proposal, "item " + str(pk))
                    return redirect("/")
        except (
            IntegrityError,
            Item.DoesNotExist,
            HistoricalRegistration.DoesNotExist,
            IdentityUpdate.DoesNotExist,
        ):
            error = tr("تغيرت الحالة. راجع الطلب.", "Conflict. Reload the application.")
        except ValidationError as e:
            error = " ".join(e.messages)
    proposed = None
    if pending and u.is_staff:
        proposed = json.loads(cipher().decrypt(pending.proposal))
        log(r, "inspect identity proposal", pending)
    return render(
        r,
        "identity_update.html",
        dict(
            athlete=a,
            proposal_form=form,
            proposed=proposed,
            pending=pending,
            problem=error,
        ),
    )
