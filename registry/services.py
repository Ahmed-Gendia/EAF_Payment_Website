import hashlib, hmac, re, datetime
from django.core.exceptions import ValidationError, PermissionDenied
from django.db import transaction, IntegrityError
from .models import *
from .guard import can, log, operational
from .workflow import *
from . import clearance
from .storage import store
from .registration import decode_id, tr


def require(ok, msg=None):
    if not ok:
        raise ValidationError(
            msg
            or tr(
                "الإجراء غير متاح في الحالة الحالية.",
                "Action unavailable in the current state.",
            )
        )


def scope(u):
    if u.is_staff or (u.org_id and not u.org.active):
        raise PermissionDenied
    return dict(org=u.org) if u.org_id else dict(org=None, user=u)


def a_match(a, u):
    return a.org_id == u.org_id and (u.org_id or a.owner_id == u.pk)


def historical_match(claim):
    """Only an independently verified staff decision may link a damaged legacy ID."""
    candidates = Athlete.objects.filter(
        org=None, owner=None, identifier__value=claim.number
    ).exclude(historicalregistration__pending_affiliation=True)
    if candidates.filter(digest=claim.digest).exists():
        return candidates.filter(digest=claim.digest).first()
    if Athlete.objects.filter(digest=claim.digest).exists():
        return None
    manual = candidates.filter(
        historicalregistration__needs_update=True,
        historicalregistration__number=claim.number,
    )
    return manual.first() if manual.count() == 1 else None


def roster(u):
    if u.is_staff:
        if not can(u, "roster"):
            raise PermissionDenied
        return Athlete.objects.all()
    return (
        Athlete.objects.filter(org=u.org)
        if u.org_id
        else Athlete.objects.filter(org=None, owner=u)
    )


def notify(b, msg):
    for u in (User.objects.filter(org=b.org, is_active=True) if b.org_id else [b.user]):
        Notice.objects.create(user=u, body=f"{msg} · {b.ref}")


def digest(n):
    return hmac.new(
        settings.SECRET_KEY.encode(), n.encode(), hashlib.sha256
    ).hexdigest()


def validate(n, birth, gender):
    require(decode_id(n) == (n, birth, gender))


def allocate(a):
    if a.number:
        return a.number
    suffix = cipher().decrypt(a.identity).decode()[-4:]
    i = -1
    while True:
        value = ("1" if a.gender == "M" else "2") + ("" if i < 0 else str(i)) + suffix
        i += 1
        if (
            Identifier.objects.filter(value=value).exists()
            or HeldIdentity.objects.filter(legacy_number=value).exists()
        ):
            continue
        try:
            with transaction.atomic():
                Identifier.objects.create(athlete=a, value=value, modern=True)
            return value
        except IntegrityError:
            if a.number:
                return a.number
            if not Identifier.objects.filter(value=value).exists():
                raise


def fee(s, u, kind):
    return getattr(s, ("club_" if u.org_id else "free_") + kind)


def add(u, d, kind, athlete=None, batch=None):
    s = Season.objects.select_for_update().get(active=True)
    require(s.opened(kind), tr("فترة التقديم مغلقة.", "Submission window is closed."))
    if not u.org_id:
        User.objects.select_for_update().get(pk=u.pk, is_active=True)
        require(free_state(u, s)[0] == kind)
    if kind == "new":
        n = d["national"]
        validate(n, d["birth"], d["gender"])
        require(
            not HeldIdentity.objects.filter(fingerprint=digest(n)).exists(),
            tr(
                "راجع الاتحاد للتحقق من بيانات القيد.",
                "Contact the federation for registration review.",
            ),
        )
        a = Athlete.objects.create(
            org=u.org,
            owner=None if u.org_id else u,
            digest=digest(n),
            identity=cipher().encrypt(n.encode()),
            **{k: d[k] for k in ["name", "gender", "birth", "governorate", "phone"]},
        )
        coach, stage = d["coach"], d["stage"]
    else:
        a = roster(u).select_for_update().get(pk=athlete, state="active")
        require(
            not Case.objects.filter(
                athlete=a, category="exclude", status__in=["pending", "more"]
            ).exists(),
            tr(
                "يوجد طلب استبعاد قيد المراجعة.",
                "An exclusion request is under review.",
            ),
        )
        require(
            (
                not hasattr(a, "historicalregistration")
                or s.start.year >= a.historicalregistration.next_season
            )
            and a.identifier_set.exists()
            and not a.item_set.filter(approved=None).exists()
            and not a.item_set.filter(season=s).exists()
        )
        previous = profile(a)
        # Missing historical fields must be completed by staff before final approval.
        coach, stage = (previous.coach, previous.stage) if previous else ("", "")
    if not batch:
        batch = Batch.objects.select_for_update().filter(
            user=u,
            org=u.org,
            season=s,
            submitted=None,
            selection__isnull=True,
            item__kind=kind,
        ).first() or Batch.objects.create(user=u, org=u.org, season=s, total=0)
    require(batch.season_id == s.pk and (u.org_id or not batch.item_set.exists()))
    minor = bool(
        a.birth
        and age(a.birth, timezone.localtime(batch.created).date()) < s.guardian_under
    )
    i = Item.objects.create(
        batch=batch,
        season=s,
        athlete=a,
        kind=kind,
        coach=coach,
        stage=stage,
        guardian=minor,
        fee=fee(s, u, kind),
    )
    sync_documents(i)
    if d.get("photo"):
        image = store(d["photo"])
        require(
            image.kind == "jpeg",
            tr("اختر صورة شخصية بصيغة JPG أو PNG.", "Choose a JPG or PNG photo."),
        )
        require(PHOTO in rules(i))
        i.document_set.filter(label=PHOTO).update(file=image, status="pending")
    batch.total += i.fee
    batch.save(update_fields=["total"])
    return i


def capture_changes(target, previous, data):
    import json

    changes = {
        field: [old, data[field]]
        for field, old in previous.items()
        if old != data[field]
    }
    if changes:
        target._changes = cipher().encrypt(
            json.dumps(changes, ensure_ascii=False).encode()
        )


def payment_bank():
    banks = Bank.objects.filter(active=True)
    if settings.STAGE and not settings.BANK_CONFIRMED:
        return None
    try:
        bank = banks.get()
    except (Bank.DoesNotExist, Bank.MultipleObjectsReturned):
        return None
    if getattr(settings, "DEMO", False):
        return bank if bank.account == "NO-BANK-DEMO" else None
    if not bank.beneficiary.strip():
        return None
    return bank


@transaction.atomic
def renew_to_payment(r, action, ids, season):
    u = r.user
    if not season or not ids or (action == "multi" and not u.org_id):
        raise PermissionDenied
    current = User.objects.select_for_update().get(
        pk=u.pk, is_active=True, is_staff=False, org_id=u.org_id, epoch=u.epoch
    )
    if not operational(current):
        raise PermissionDenied
    s = Season.objects.select_for_update().get(pk=season.pk, active=True)
    if not s.opened("renew"):
        raise PermissionDenied
    selected = set(roster(u).filter(pk__in=ids).values_list("pk", flat=True))
    if len(selected) != len(ids):
        raise PermissionDenied
    existing = set(Item.objects.filter(
        season=s, athlete_id__in=selected
    ).values_list("batch_id", flat=True))
    if existing:
        if len(existing) != 1:
            raise PermissionDenied
        b = Batch.objects.select_for_update().get(pk=existing.pop(), season=s, **scope(u))
        if (b.combined_into_id or b.item_set.exclude(kind="renew").exists()
                or set(b.item_set.values_list("athlete_id", flat=True)) != selected):
            raise PermissionDenied
    elif action == "multi":
        b = process(r, action, "0", {"athletes": sorted(selected)})
        log(r, action, b)
    else:
        b = Batch.objects.create(user=u, org=u.org, season=s, total=0)
        item = add(u, {}, "renew", selected.pop(), b)
        log(r, action, item)
    if not b.submitted:
        b = process(r, "submit", b.pk, {"total": b.total})
        log(r, "submit", b)
    if not clearance.inspect_batch(b).payable:
        raise PermissionDenied
    return b


def process(r, action, key, d):
    u = r.user
    lock = lambda model: model.objects.select_for_update()
    task = actions[action]
    perm = task[0]
    if perm:
        if not can(u, perm):
            raise PermissionDenied
    else:
        scope(u)
    if not u.is_staff:
        current = lock(User).get(
            pk=u.pk, is_active=True, is_staff=False, org_id=u.org_id, epoch=u.epoch
        )
        if not operational(current):
            raise PermissionDenied
        scope(current)
    if action == "new":
        return add(u, d, action)
    if action == "renew":
        pk = d.get("athlete") if u.org_id else roster(u).get().pk
        return add(u, {}, action, pk)
    if action == "claim":
        require(not u.org_id and free_state(u, None)[0] == "new")
        number, _, _ = decode_id(d["national"])
        return Claim.objects.create(
            user=u, number=d["number"], digest=digest(number), proof=store(d["file"])
        )
    if action == "link":
        claim = lock(Claim).get(pk=key, status="pending")
        user = lock(User).get(
            pk=claim.user_id, is_active=True, is_staff=False, org=None
        )
        if d["decision"] == "approved":
            require(d["checked"] and not Athlete.objects.filter(owner=user).exists())
            match = historical_match(claim)
            require(match is not None)
            athlete = lock(Athlete).get(pk=match.pk, owner=None, org=None)
            if athlete.digest != claim.digest:
                require(
                    d.get("independent")
                    and HistoricalRegistration.objects.filter(
                        athlete=athlete,
                        needs_update=True,
                        number=claim.number,
                        pending_affiliation=False,
                    ).exists()
                )
                log(r, "independent legacy verification", claim)

            require(
                not HistoricalRegistration.objects.filter(
                    athlete=athlete, pending_affiliation=True
                ).exists()
            )
            require(athlete.identifier_set.filter(value=claim.number).exists())
            require(
                not Case.objects.filter(
                    athlete=athlete, category="exclude", status="approved"
                ).exists()
            )
            athlete.owner = user
            athlete.save(update_fields=["owner"])
            user.epoch += 1
            user.save(update_fields=["epoch"])
        claim.reason = d["reason"]
        claim.status = d["decision"]
        claim.employee = u
        claim.save()
        Notice.objects.create(
            user=user,
            body="تمت مراجعة طلب الربط / Identity review completed · " + claim.reason,
        )
        return claim
    if action == "profile":
        a = lock(Athlete).get(pk=key)
        require(not a.item_set.filter(approved=None).exists())
        old = profile(a)
        capture_changes(
            a, dict(coach=old.coach if old else "", stage=old.stage if old else ""), d
        )
        Profile.objects.update_or_create(
            athlete=a, defaults=dict(coach=d["coach"], stage=d["stage"], editor=u)
        )
        return a
    if action == "multi":
        ids = d["athletes"]
        require(u.org_id and ids and len(ids) == len(set(ids)))
        s = lock(Season).get(active=True)
        b = Batch.objects.create(user=u, org=u.org, season=s, total=0, is_group=True)
        Selection.objects.create(batch=b)
        for pk in sorted(ids):
            add(u, {}, "renew", pk, b)
        return b
    if action == "template":
        if not u.is_superuser:
            raise PermissionDenied
        p = lock(Policy).get(pk=key)
        if not template_allowed(p):
            raise PermissionDenied
        p.template = store(d["file"], True)
        p.save()
        return p
    if action == "authorize":
        return decide_org(u, key, d)
    if action == "transfer":
        a = roster(u).select_for_update().get(pk=key)
        require(
            u.org_id
            and not a.item_set.filter(approved=None).exists()
            and a.identifier_set.exists()
            and Season.objects.get(active=True).opened("transfer")
            and d["destination"] != u.org
            and not Case.objects.filter(
                athlete=a, category="exclude", status__in=["pending", "more"]
            ).exists()
            and not Transfer.objects.filter(athlete=a, decision="pending").exists()
        )
        t = Transfer.objects.create(
            athlete=a,
            source=u.org,
            destination=d["destination"],
            file=store(d["file"], True),
        )
        for v in User.objects.filter(org=u.org):
            Notice.objects.create(user=v, body="طلب انتقال / Transfer pending")
        return t
    if action == "decide":
        t = lock(Transfer).get(pk=key, decision="pending")
        a = lock(Athlete).get(pk=t.athlete_id, org=t.source)
        t.employee = u
        t.decision = d["decision"]
        if t.decision == "approved":
            require(
                t.destination.active and not a.item_set.filter(approved=None).exists()
            )
            a.org = t.destination
            a.save()
            t.effective = timezone.localdate()
        t.save()
        for v in User.objects.filter(org__in=[t.source, t.destination]):
            Notice.objects.create(
                user=v,
                body=(
                    "تم اعتماد الانتقال / Transfer approved"
                    if t.decision == "approved"
                    else "رُفض الانتقال / Transfer declined"
                ),
            )
        return t
    if action in ["submit", "payment", "ship"]:
        b = lock(Batch).get(pk=key, **({} if perm else scope(u)))
        if action == "submit":
            s = lock(Season).get(pk=b.season_id)
            require(
                not b.submitted
                and b.item_set.exists()
                and b.total == sum(it.fee for it in b.item_set.all()),
                tr(
                    "تحقق من إجمالي الطلب.",
                    "Check the request total.",
                ),
            )
            require(
                all(
                    s.opened(i.kind) and i.fee > 0 and a_match(i.athlete, u)
                    for i in b.item_set.all()
                )
                and b.total == d["total"],
                tr("راجع الرسوم والفترة.", "Check fees and window."),
            )
            b.submitted = timezone.now()
            b.save()
            notify(
                b, "تم التقديم، يمكنك الآن سداد الرسوم / Submitted, payment available"
            )
            return b
        require(b.submitted)
        if action == "ship":
            require(b.org_id)
            cards = Card.objects.filter(
                item__batch=b, shipment=None, delivery__isnull=True
            )
            require(cards.exists())
            ship = Shipment.objects.create(org=b.org, **d)
            require(ship.date <= timezone.localdate())
            for card in cards.select_for_update():
                card.shipment = ship
                card.save(update_fields=["shipment"])
                Delivery.objects.create(
                    card=card,
                    actor=u,
                    receiver=ship.recipient,
                    confirmation=ship.tracking,
                    final=False,
                )
            notify(b, "تم الشحن / Shipped · " + ship.tracking)
            return ship
        require(d["date"] <= timezone.localdate() and d["reference"].strip())
        clearance.require_payment(b, d)
        bank = payment_bank()
        require(bank is not None)
        d.update(method="InstaPay", bank=bank)
        proof = store(d.pop("file"))
        require(
            proof.kind == "jpeg",
            tr("ارفع صورة التحويل بصيغة JPG أو PNG.", "Upload a JPG or PNG transfer image."),
        )
        payment = Payment.objects.create(batch=b, proof=proof, **d)
        notify(
            b,
            "تم استلام إثبات السداد وهو قيد المراجعة المالية / Evidence received for financial review",
        )
        return payment
    if action in ["verify", "receipt", "reject", "returnproof"]:
        p = lock(Payment).get(pk=key)
        b = lock(Batch).get(pk=p.batch_id)
        if action == "receipt":
            require(u.is_superuser or can(u,"receipt"))
            require(p.status == "verified" and not p.receipt_id)
            p.receipt = store(d["file"], True)
            msg = "الإيصال متاح / Receipt ready"
        else:
            require(p.status == "pending")
            capture_changes(
                p,
                dict(status=p.status),
                dict(status="verified" if action == "verify" else "invalid"),
            )
            if action == "verify":
                require(
                    clearance.inspect_batch(b, True).eligible
                    and can(u, "reconcile")
                    and p.amount == b.total
                    and b.submitted
                    and b.total > 0
                    and b.total == sum(i.fee for i in b.item_set.all())
                    and d["received"] == b.total,
                    tr("السداد الكامل مطلوب.", "Full payment is required."),
                )
                key = p.reference.strip()
                require(
                    not clearance.reference_conflict(key, p.pk),
                    tr(
                        "تعارض في الرقم المرجعي. راجع محاولات السداد.",
                        "Reference conflict. Review payment history.",
                    ),
                )
                p.reference_key = key
                p.verifier = u
                p.status = "verified"
                p.verified_at = timezone.now()
                msg = "تم اعتماد السداد بالكامل / Payment verified"
            else:
                p.status = "invalid"
                if p.amount != b.total:
                    d["reason"] = (
                        tr(
                            f"المطلوب {b.total} ج.م والمقدم {p.amount} ج.م",
                            f"Required {b.total} EGP, submitted {p.amount} EGP",
                        )
                        + " — "
                        + d["reason"]
                    )
                p.note = d["reason"][:160]
                p.verifier = u
                msg = (
                    "تصحيح السداد / Payment correction · "
                    if action == "returnproof"
                    else "رفض الإثبات / Evidence rejected · "
                ) + d["reason"]
        p.save()
        notify(b, msg)
        return p
    if action in ["upload", "document"]:
        doc = lock(Document).get(pk=key)
        i = lock(Item).get(pk=doc.item_id)
        b = lock(Batch).get(pk=i.batch_id, **({} if perm else scope(u)))
        require(not i.approved and doc.label in rules(i))
        if action == "upload":
            require(
                a_match(i.athlete, u)
                and (not b.submitted or not doc.file_id or doc.status == "correction")
            )
            doc.file = store(d["file"])
            require(
                doc.label != PHOTO or doc.file.kind == "jpeg",
                tr("اختر صورة شخصية بصيغة JPG أو PNG.", "Choose a JPG or PNG photo."),
            )
            doc.status = "pending"
        else:
            require(
                b.submitted
                and doc.file_id
                and (
                    doc.status == "pending"
                    or (doc.status == "accepted" and d["status"] == "correction")
                )
            )
            capture_changes(doc, dict(status=doc.status), d)
            doc.status = d["status"]
            if doc.status == "correction":
                require(
                    d.get("reason", "").strip(),
                    tr("أدخل سبب طلب التصحيح.", "Enter a reason for the correction."),
                )
                i.status = "pending"
                i.reviewer = None
                i.save()
                notify(
                    b,
                    "مطلوب تصحيح المستند / Replace document · "
                    + doc.label
                    + " — "
                    + d["reason"],
                )
        doc.save()
        return doc
    i = lock(Item).get(
        pk=key,
        batch__submitted__isnull=False,
        **({} if perm else {"batch__org": u.org}),
    )
    b = lock(Batch).get(pk=i.batch_id)
    a = lock(Athlete).get(pk=i.athlete_id)
    if action in ("ask", "answer"):
        require(not i.approved and a.org_id == b.org_id)
        if action == "ask":
            require(not i.question)
            sync_documents(i, True)
            i.question = d["reason"]
            i.answer = ""
            i.status = "pending"
            i.reviewer = None
            notify(b, "مطلوب توضيح / Clarification requested · " + i.question)
        else:
            require(a_match(a, u) and i.question)
            i.answer = d["reason"]
            i.question = ""
        i.save()
        return i
    if action in ["review", "correct", "finalize"]:
        require(not i.question)
        require(not i.approved and a.org_id == b.org_id)
        if action == "review":
            require(i.status != "reviewed" or i.clearance != clearance.seal(i))
            sync_documents(i, True)
            blocker = clearance.reason(i, review=True)
            require(not blocker, blocker)
            require(
                not i.guardian or d["guardian"],
                tr(
                    "يلزم التحقق من هوية ولي الأمر وموافقته.",
                    "Verify guardian identity and consent.",
                ),
            )
            i.clearance = clearance.seal(i)
            i.status = "reviewed"
            i.reviewer = u
        elif action == "correct":
            require(
                not any(
                    field in r.POST
                    for field in (
                        "kind",
                        "org",
                        "organization",
                        "fee",
                        "season",
                        "total",
                        "category",
                    )
                ),
                tr(
                    "لا يسمح بتغيير نوع الطلب أو بياناته الثابتة.",
                    "Request type and fixed fields cannot be edited.",
                ),
            )
            require(re.fullmatch(r"[ء-ي]+(?: +[ء-ي]+){3}", d["name"]))
            capture_changes(
                i,
                dict(
                    name=a.name,
                    phone=a.phone,
                    governorate=a.governorate,
                    coach=i.coach,
                    stage=i.stage,
                ),
                d,
            )
            a.name = d["name"]
            a.phone = d["phone"]
            a.governorate = d["governorate"]
            a.save()
            i.coach = d["coach"]
            i.stage = d["stage"]
            i.status = "pending"
            i.reviewer = None
            sync_documents(i, True)
            notify(b, "تعديل / Updated · " + d["reason"])
        else:
            p = Payment.objects.get(batch=b, status="verified", receipt__isnull=False)
            require(
                a.state == "active"
                and i.status == "reviewed"
                and p.amount == b.total
                and b.total == sum(row.fee for row in b.item_set.all())
                and p.verifier_id != u.pk
                and p.verifier_id
                and i.clearance == clearance.seal(i)
                and i.reviewer_id
                and i.coach.strip()
                and i.stage.strip()
                and documents_ready(i, True),
                tr(
                    "يلزم استكمال جميع الإجراءات المطلوبة قبل الاعتماد النهائي.",
                    "Complete all required steps before final approval.",
                ),
            )
            old = ", ".join(
                a.identifier_set.filter(modern=False).values_list("value", flat=True)
            )
            first = not a.number
            number = allocate(a)
            i.approved = timezone.now()
            i.approved_by = u
            i.status = "approved"
            notify(
                b,
                (
                    f"تم تحديث رقم القيد من {old} إلى / Registration updated from {old} to · "
                    if first and old
                    else "تم الاعتماد / Approved · "
                )
                + number,
            )
        i.save()
        if action == "review":
            notify(b, "تم اعتماد الأهلية الإدارية / Eligibility approved · " + a.name)

        return i
    require(i.approved)
    if action == "issue":
        require(
            not HistoricalRegistration.objects.filter(
                athlete=a, needs_update=True
            ).exists()
        )
        card = Card.objects.create(item=i, issuer=u, file=store(d["file"], True))
        notify(b, "البطاقة متاحة / Card ready")
        return card
    c = lock(Card).get(item=i)
    require(action == "deliver" and not c.delivery_set.exists() and not c.shipment_id)
    delivery = Delivery.objects.create(card=c, actor=u, final=not b.org_id, **d)
    notify(b, "تم التسليم / Delivered")
    return delivery


from django import forms as f

T = f.CharField


def choice(*values):
    return f.ChoiceField(choices=[(v, v) for v in values])


def date():
    return f.DateField(widget=f.DateInput(attrs={"type": "date"}))


def amount():
    return f.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))


file = dict(file=f.FileField())
base = dict(
    national=T(min_length=14, max_length=14),
    coach=T(max_length=160),
    stage=T(max_length=160),
)
reason = dict(reason=T(max_length=140))
delivery = dict(receiver=T(max_length=160), confirmation=T(max_length=160))
actions = {
    "new": (
        "",
        "قيد جديد",
        dict(
            name=T(max_length=160),
            birth=date(),
            gender=choice("M", "F"),
            governorate=T(),
            photo=f.FileField(required=False),
            phone=T(),
            **base,
        ),
    ),
    "renew": ("", "تجديد", dict(athlete=f.UUIDField(required=False))),
    "claim": ("", "طلب ربط قيد سابق", dict(number=T(), national=T(), **file)),
    "link": (
        "review",
        "مراجعة ربط القيد",
        dict(
            decision=choice("approved", "declined", "more"),
            checked=f.BooleanField(required=False),
            independent=f.BooleanField(required=False),
            **reason,
        ),
    ),
    "profile": ("correct", "تصحيح بيانات اللاعب", dict(coach=T(), stage=T(), **reason)),
    "multi": (
        "",
        "تجديد جماعي",
        dict(athletes=f.MultipleChoiceField()),
    ),
    "upload": ("", "رفع المستند", file),
    "submit": ("", "تأكيد الإجمالي والتقديم", dict(total=amount())),
    "payment": (
        "",
        "إثبات الدفع",
        dict(
            reference=T(strip=False, max_length=160),
            date=date(),
            amount=amount(),
            **file,
        ),
    ),
    "verify": (
        "finance",
        "مطابقة كشف البنك واعتماد",
        dict(received=amount(), checked=f.BooleanField()),
    ),
    "returnproof": ("reconcile", "طلب تصحيح إثبات الدفع", reason),
    "reject": ("reconcile", "طلب تصحيح الدفع", reason),
    "receipt": ("receipt", "رفع إيصال مختوم", file),
    "document": (
        "documents",
        "مراجعة المستند",
        dict(status=choice("accepted", "correction"), **reason),
    ),
    "ask": ("review", "طلب استكمال بيانات", dict(**reason)),
    "answer": ("", "إرسال التوضيح", dict(**reason)),
    "review": (
        "review",
        "تأكيد الهوية والبيانات",
        dict(checked=f.BooleanField(), guardian=f.BooleanField(required=False)),
    ),
    "correct": (
        "correct",
        "تعديل",
        dict(name=T(), phone=T(), governorate=T(), coach=T(), stage=T(), **reason),
    ),
    "finalize": ("finalize", "اعتماد نهائي", dict(checked=f.BooleanField())),
    "issue": ("issue", "إصدار البطاقة", file),
    "ship": (
        "deliver",
        "شحن على نفقة الجهة",
        dict(recipient=T(), address=T(), phone=T(), tracking=T(), date=date()),
    ),
    "deliver": ("deliver", "تسليم الاتحاد", delivery),
    "transfer": (
        "",
        "طلب انتقال",
        dict(
            destination=f.ModelChoiceField(Organization.objects.filter(active=True)),
            **file,
        ),
    ),
    "decide": (
        "move",
        "قرار الانتقال",
        dict(decision=choice("approved", "declined"), **reason),
    ),
    "authorize": (
        "organizations",
        "اعتماد التفويض",
        dict(
            decision=choice("approved", "more", "declined"),
            reason=T(required=False, max_length=140),
        ),
    ),
    "template": ("staff", "استبدال النموذج", file),
}
