import uuid
from django.db import models as m
from django.contrib.auth.models import AbstractUser
from django.conf import settings
from cryptography.fernet import Fernet
from django.utils import timezone
from decimal import Decimal
from django.core.validators import MinValueValidator


def string(n=160, **kw):
    return m.CharField(max_length=n, **kw)


def fk(t, **kw):
    return m.ForeignKey(t, on_delete=m.PROTECT, **kw)


def money():
    return m.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )


def cipher():
    return Fernet(settings.KEY)


class Named(m.Model):
    name = string()

    def __str__(self):
        return self.name

    class Meta:
        abstract = True


class Blob(m.Model):
    id = m.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kind = string()
    payload = m.BinaryField()
    created = m.DateTimeField(auto_now_add=True)


class Region(Named):
    class Meta:
        constraints = [m.UniqueConstraint(fields=["name"], name="official_region_name")]


class Organization(Named):
    official_count = m.PositiveIntegerField(null=True, editable=False)
    sporting_region = fk(Region, null=True, blank=True)

    code = string(null=True, blank=True, unique=True)
    created = m.DateTimeField(null=True, editable=False)

    def save(self, *args, **kwargs):
        if self._state.adding and self.created is None:
            self.created = timezone.now()
        super().save(*args, **kwargs)

    governorate = string()
    region = string()
    address = string(400)
    active = m.BooleanField(default=False)


class User(AbstractUser):
    org = fk(Organization, null=True, blank=True)
    code = string(blank=True)
    department = string(blank=True)
    title = string(blank=True)
    phone = string(blank=True)
    identity = m.BinaryField(null=True)
    authority = fk(Blob, null=True, blank=True)
    otp = m.BinaryField(null=True)
    last_step = m.BigIntegerField(default=0)
    epoch = m.PositiveIntegerField(default=0)


class Season(Named):
    delegation_open = m.BooleanField("فتح طلبات تفويض الأندية", default=False)

    active = m.BooleanField(default=False, unique=False)
    start = m.DateField()
    end = m.DateField()
    new = m.BooleanField(default=False)
    renew = m.BooleanField(default=False)
    transfer = m.BooleanField(default=False)
    override = m.BooleanField(default=False)
    free_new = money()
    free_renew = money()
    club_new = money()
    club_renew = money()
    guardian_under = m.PositiveSmallIntegerField()

    def opened(self, kind):
        return (
            self.active
            and getattr(self, kind)
            and (self.override or self.start <= timezone.localdate() <= self.end)
        )

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["delegation_open"],
                condition=m.Q(delegation_open=True),
                name="one_delegation_window",
            ),
            m.UniqueConstraint(
                fields=["active"], condition=m.Q(active=True), name="one_active"
            ),
            m.CheckConstraint(condition=m.Q(start__lte=m.F("end")), name="ordered"),
        ]


class Policy(Named):
    applies = string(
        20,
        choices=[
            (x, x)
            for x in ["new", "renew", "guardian", "transfer", "school", "identity"]
        ],
    )
    enabled = m.BooleanField(default=True)
    template = fk(Blob, null=True, blank=True)


class Retention(Named):
    days = m.PositiveIntegerField(null=True, blank=True)
    authority = string(blank=True)


class Bank(Named):
    beneficiary = m.CharField(max_length=160, blank=True)
    instructions = m.TextField(blank=True)
    instructions_en = m.TextField(blank=True)
    account = string(unique=True)
    active = m.BooleanField(default=True)


class Athlete(Named):
    id = m.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = fk(User, null=True, blank=True)
    org = fk(Organization, null=True, blank=True)
    digest = string(unique=True)
    identity = m.BinaryField()
    birth = m.DateField(null=True)
    gender = string(1, choices=[("M", "ذكر / Male"), ("F", "أنثى / Female")])
    governorate = string()
    phone = string()
    state = string(
        default="active",
        choices=[(s, s) for s in ["active", "retired", "deceased", "suspended"]],
    )

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["owner"], condition=m.Q(owner__isnull=False), name="one_free"
            )
        ]

    @property
    def number(self):
        return (
            self.identifier_set.filter(modern=True)
            .values_list("value", flat=True)
            .first()
            or ""
        )


class Identifier(m.Model):
    athlete = fk(Athlete)
    value = string(db_index=True)
    modern = m.BooleanField(default=False)
    created = m.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["athlete"], condition=m.Q(modern=True), name="one_modern"
            ),
            m.UniqueConstraint(
                fields=["value"], condition=m.Q(modern=True), name="number_unique"
            ),
        ]


class ReferenceSequence(m.Model):
    """Reserve public numbers independently of business keys."""

    issued = m.DateTimeField(auto_now_add=True)


class Referenced(m.Model):
    ref = string(48, unique=True, null=True, editable=False)

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        from django.db import transaction
        from django.core.exceptions import ValidationError

        with transaction.atomic():
            if self._state.adding:
                prefix = self.prefix
                year = timezone.localdate().year
                if isinstance(self, Batch):
                    year = self.season.start.year
                    if getattr(self, "is_group", False):
                        prefix = "BATCH"
                if isinstance(self, Case) and self.category == "correct":
                    prefix = "FIX"
                self.ref = (
                    f"EAF-{prefix}-{year}-{ReferenceSequence.objects.create().pk:05d}"
                )
            elif self.ref != type(self).objects.values_list("ref", flat=True).get(
                pk=self.pk
            ):
                raise ValidationError("Immutable reference")
            super().save(*args, **kwargs)


class ActiveRequests(m.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(cancelled_at=None)


class Batch(Referenced):
    objects = ActiveRequests()
    cancelled_at = m.DateTimeField(null=True, editable=False)
    combined_into = fk("self", null=True, related_name="sources")
    prefix = "REQ"
    is_group = False

    def __init__(self, *args, **kwargs):
        self.is_group = kwargs.pop("is_group", False)
        super().__init__(*args, **kwargs)

    id = m.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = fk(User)
    org = fk(Organization, null=True)
    season = fk(Season)
    created = m.DateTimeField(auto_now_add=True)
    submitted = m.DateTimeField(null=True)
    total = money()


class Item(m.Model):
    objects = ActiveRequests()
    cancelled_at = m.DateTimeField(null=True, editable=False)
    clearance = m.CharField(max_length=64, blank=True, editable=False)
    origin = fk(Batch, null=True, related_name="original_items")
    question = string(blank=True)
    answer = string(blank=True)
    batch = fk(Batch)
    season = fk(Season)
    athlete = fk(Athlete)
    kind = string()
    coach = string()
    stage = string()
    guardian = m.BooleanField()
    fee = money()
    status = string(default="pending")
    reviewer = fk(User, null=True, related_name="+")
    approved_by = fk(User, null=True, related_name="+")
    approved = m.DateTimeField(null=True)

    class Meta:
        constraints = [m.UniqueConstraint(fields=["season", "athlete"], condition=m.Q(cancelled_at=None), name="once_active")]


class Document(m.Model):
    item = fk(Item)
    label = string()
    file = fk(Blob, null=True)
    status = string(default="missing")


class Payment(m.Model):
    reference_key = m.CharField(max_length=160, null=True, editable=False)
    verified_at = m.DateTimeField(null=True, editable=False)
    note = string(blank=True)
    submitted = m.DateTimeField(null=True, default=timezone.now)
    batch = fk(Batch)
    method = string(
        30, choices=[(x, x) for x in ["InstaPay", "Bank app", "Deposit", "Transfer"]]
    )
    bank = fk(Bank)
    reference = string()
    date = m.DateField()
    amount = money()
    proof = fk(Blob, related_name="+")
    receipt = fk(Blob, null=True, related_name="+")
    status = string(default="pending")
    verifier = fk(User, null=True)

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["batch"],
                condition=m.Q(status__in=["verified", "pending"]),
                name="one_live",
            ),
            m.UniqueConstraint(
                fields=["reference_key"],
                condition=m.Q(status__in=["pending", "verified"]),
                name="live_transfer_reference",
            ),
            m.UniqueConstraint(
                fields=["bank", "reference"],
                condition=m.Q(status__in=["pending", "verified"]),
                name="claim",
            ),
        ]


class Shipment(m.Model):
    org = fk(Organization)
    recipient = string()
    phone = string()
    address = string(400)
    tracking = string(unique=True)
    date = m.DateField()


class Card(m.Model):
    item = m.OneToOneField(Item, on_delete=m.PROTECT)
    file = fk(Blob)
    issuer = fk(User)
    created = m.DateTimeField(auto_now_add=True)
    shipment = fk(Shipment, null=True)


class Delivery(m.Model):
    card = fk(Card)
    actor = fk(User)
    receiver = string()
    confirmation = string()
    created = m.DateTimeField(auto_now_add=True)
    final = m.BooleanField()

    class Meta:
        constraints = [m.UniqueConstraint(fields=["card", "final"], name="custody")]


class Transfer(Referenced):
    prefix = "TR"
    athlete = fk(Athlete)
    source = fk(Organization, related_name="+")
    destination = fk(Organization, related_name="+")
    file = fk(Blob)
    created = m.DateTimeField(auto_now_add=True)
    decision = string(default="pending")
    employee = fk(User, null=True)
    effective = m.DateField(null=True)


class Notice(m.Model):
    read_at = m.DateTimeField(null=True, editable=False)
    user = fk(User)
    body = string(500)
    created = m.DateTimeField(auto_now_add=True)
    sent = m.BooleanField(default=False)


class Event(m.Model):
    changes = m.BinaryField(null=True, editable=False)
    actor = fk(User, null=True)
    roles = string(500)
    action = string()
    target = string()
    detail = m.TextField()
    correlation = m.UUIDField(default=uuid.uuid4)
    created = m.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        permissions = [
            (p, p)
            for p in "roster review correct documents reconcile finance receipt finalize issue deliver move reports export seasons fees staff audit organizations".split()
        ]


class Attempt(m.Model):
    ip = string()
    created = m.DateTimeField(auto_now_add=True, db_index=True)


class Option(Named):
    category = string(choices=[("stage", "Education"), ("place", "Governorate")])
    english = string()
    suggested_min = m.PositiveSmallIntegerField(null=True, blank=True)
    suggested_max = m.PositiveSmallIntegerField(null=True, blank=True)
    student = m.BooleanField(default=False)
    enabled = m.BooleanField(default=True)

    class Meta:
        constraints = [
            m.UniqueConstraint(fields=["category", "name"], name="distinct_option")
        ]


class Requirement(m.Model):
    policy = m.OneToOneField(Policy, on_delete=m.PROTECT)
    kind = string(choices=[(s, s) for s in ("both", "new", "renew")], default="both")
    minimum_age = m.PositiveIntegerField(default=0)
    maximum_age = m.PositiveIntegerField(null=True, blank=True)
    audience = string(
        choices=[
            (v, v)
            for v in (
                "default",
                "all",
                "minor",
                "adult",
                "student",
                "minor_student",
                "adult_student",
                "never",
            )
        ],
        default="default",
    )
    reuse_days = m.PositiveIntegerField(default=0)

    def __str__(self):
        return self.policy.name


class Approval(m.Model):
    applicant = m.OneToOneField(User, on_delete=m.PROTECT)
    organization = fk(Organization)
    status = string(default="pending")
    reason = string(blank=True)
    employee = fk(User, null=True, related_name="+")
    decided = m.DateTimeField(null=True)


class Claim(m.Model):
    reason = string(blank=True)
    user = fk(User)
    number = string()
    digest = string()
    proof = fk(Blob)
    created = m.DateTimeField(auto_now_add=True)
    status = string(default="pending")
    employee = fk(User, null=True, related_name="+")

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["user"], condition=m.Q(status="pending"), name="one_claim"
            )
        ]


class Profile(m.Model):
    athlete = m.OneToOneField(Athlete, on_delete=m.PROTECT)
    coach = string()
    stage = string()
    editor = fk(User)
    updated = m.DateTimeField(auto_now=True)


class Selection(m.Model):
    batch = m.OneToOneField(Batch, on_delete=m.PROTECT)


class Case(Referenced):
    proposal = m.BinaryField(null=True, editable=False)
    prefix = "EX"
    category = string(choices=[("exclude", "Exclusion"), ("correct", "Correction")])
    athlete = fk(Athlete)
    organization = fk(Organization, null=True)
    requester = fk(User)
    reason = string()
    notes = m.TextField()
    evidence = fk(Blob, null=True)
    submitted = m.DateTimeField(auto_now_add=True)
    status = string(default="pending")
    reviewer = fk(User, null=True, related_name="+")
    reviewed = m.DateTimeField(null=True)
    reply = m.TextField(blank=True)
    effective = m.DateField(null=True)
    finance = fk(User, null=True, related_name="+")
    finance_at = m.DateTimeField(null=True)
    finance_note = m.TextField(blank=True)

    class Meta:
        permissions = [("exclude", "Review affiliation exclusions")]
        constraints = [
            m.UniqueConstraint(
                fields=["athlete", "category"],
                condition=m.Q(status__in=["pending", "more"]),
                name="one_open_case",
            )
        ]


class ExclusionRule(m.Model):
    reason = string(
        unique=True,
        choices=[
            (k, k)
            for k in (
                "retirement",
                "stopped",
                "termination",
                "death",
                "incorrect",
                "other",
            )
        ],
    )
    evidence_required = m.BooleanField(default=False)

    def __str__(self):
        return self.reason


class SessionPolicy(m.Model):
    role = m.CharField(
        primary_key=True,
        max_length=16,
        choices=[(k, k) for k in ("admin", "finance", "staff", "club", "athlete")],
    )
    idle_minutes = m.PositiveSmallIntegerField(default=30)
    lifetime_hours = m.PositiveSmallIntegerField(default=8)

    class Meta:
        constraints = [
            m.CheckConstraint(
                condition=m.Q(idle_minutes__range=(5, 30)), name="idle_security_limits"
            ),
            m.CheckConstraint(
                condition=m.Q(lifetime_hours__range=(1, 8)),
                name="absolute_security_limits",
            ),
        ]


class HistoricalRegistration(m.Model):
    original = m.BinaryField(null=True)
    issues = m.JSONField(default=list)
    needs_update = m.BooleanField(default=False)
    pending_affiliation = m.BooleanField(default=False)

    athlete = m.OneToOneField(Athlete, on_delete=m.PROTECT)
    organization = fk(Organization, null=True)
    region = fk(Region, null=True)
    season = m.PositiveIntegerField()
    next_season = m.PositiveIntegerField()
    category = string()
    number = string(unique=True)
    source_hash = string()
    imported = m.DateTimeField(auto_now_add=True)


class Delegation(m.Model):
    @property
    def reference(self):
        return f"EAF-DEL-{self.season.start.year}-{self.pk:06d}"

    org = fk(Organization)
    season = fk(Season)
    representative = string(150)
    title = string()
    phone = string()
    email = m.EmailField()
    letter = fk(Blob)
    status = string(
        default="pending",
        choices=[
            ("pending", "قيد المراجعة"),
            ("more", "مطلوب استكمال"),
            ("approved", "معتمد"),
            ("rejected", "مرفوض"),
            ("suspended", "موقوف"),
            ("revoked", "ملغى"),
        ],
    )
    account = m.OneToOneField(User, on_delete=m.PROTECT, null=True)
    reviewer = fk(User, null=True, related_name="decided_delegations")
    created = m.DateTimeField(auto_now_add=True)
    decided = m.DateTimeField(null=True)
    expires = m.DateTimeField(null=True)
    reason = string(400, blank=True)


class HeldIdentity(m.Model):
    fingerprint = string(unique=True)
    legacy_number = string(db_index=True)


class IdentityUpdate(m.Model):
    record = fk(HistoricalRegistration)
    requested_by = fk(User, related_name="+")
    proof = fk(Blob)
    proposal = m.BinaryField()
    submitted = m.DateTimeField(auto_now_add=True)
    status = string(default="pending")
    reviewer = fk(User, null=True, related_name="+")
    decided = m.DateTimeField(null=True)
    reason = string(400, blank=True)

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["record"],
                condition=m.Q(status="pending"),
                name="one_pending_identity_update",
            )
        ]
