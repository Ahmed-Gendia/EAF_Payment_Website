"""Read cached workbook values only. Never evaluate formulas or log row contents."""

from collections import Counter, defaultdict
import datetime, hashlib, re, json
from django.core.exceptions import ValidationError
from django.db import transaction
from .models import (
    Region,
    Organization,
    Athlete,
    Identifier,
    HistoricalRegistration,
    cipher,
    HeldIdentity,
)
from .services import digest
from .registration import decode_id

HEADERS = {
    "قائمة اللاعبين": "رقم القيد|الاسم|الرقم القومي|النوع|المرحلة السنية|تاريخ الميلاد|النادي|كود النادي|نوع الهيئة|منطقة ألعاب القوى|موسم القيد|حالة قيد 2026|موسم التجديد المقبل",
    "دليل الأندية": "كود النادي|اسم النادي في الدليل أو Excel|نوع الهيئة|منطقة ألعاب القوى|اسم النادي في قائمة اللاعبين|عدد لاعبي 2026|حالة المطابقة مع الدليل|صفحة الدليل",
    "مناطق ألعاب القوى": "منطقة ألعاب القوى|المقر المذكور بالدليل|عدد الهيئات بالدليل|عدد الأندية بالسجل|عدد اللاعبين 2026|صفحة الدليل",
}


def read(path):
    import openpyxl

    w = openpyxl.load_workbook(path, read_only=True, data_only=True, keep_links=False)
    result = []
    try:
        for name, header in HEADERS.items():
            rows = w[name].values
            if tuple(header.split("|")) != next(rows):
                raise ValueError("Workbook header mismatch")
            result.append(
                [(n, r) for n, r in enumerate(rows, 2) if any(x is not None for x in r)]
            )
    finally:
        w.close()
    return result


def literal(v):
    return str(v if v is not None else "").removeprefix("'")


@transaction.atomic
def load_directory(clubs, areas):
    regions = {}
    for n, r in areas:
        if not str(r[0]).startswith("منطقة "):
            continue
        if r[0] in regions:
            raise ValueError("Repeated region")
        regions[r[0]] = Region.objects.get_or_create(name=r[0])[0]
    directory = {}
    for n, (code, name, kind, area, alias, total, *_) in clubs:
        if (
            code in directory
            or not re.fullmatch("EAF-[0-9]+", str(code))
            or not name
            or kind != "نادي"
            or area not in regions
        ):
            raise ValueError(f"Directory conflict row {n}")
        org, new = Organization.objects.get_or_create(
            code=code,
            defaults=dict(
                name=name, region=area, sporting_region=regions[area], active=True
            ),
        )
        if (
            org.name != name
            or org.region != area
            or org.sporting_region_id != regions[area].pk
        ):
            raise ValueError(f"Existing organization conflict row {n}")
        directory[code] = (org, alias)
    return directory


@transaction.atomic
def ingest(path, commit=False):
    players, clubs, areas = read(path)
    issues = defaultdict(list)
    directory = load_directory(clubs, areas)
    codes = Counter(r[7] for _, r in players)
    for n, r in clubs:
        if codes[r[0]] != r[5]:
            issues["directory count mismatch"].append(n)
    numbers = Counter(literal(r[0]) for _, r in players)
    ids = Counter(literal(r[2]) for _, r in players)
    old = dict(HistoricalRegistration.objects.values_list("number", "source_hash"))
    used = set(Identifier.objects.values_list("value", flat=True))
    existing = set(Athlete.objects.values_list("digest", flat=True))
    new_players = []
    history = []
    legacy = []
    reused = 0
    held = {}
    resolved = []
    for n, r in players:
        (
            number,
            name,
            identity,
            gender,
            category,
            birth,
            club,
            code,
            kind,
            region,
            year,
            state,
            nxt,
        ) = r
        key = hashlib.sha256(
            json.dumps(r, default=str, ensure_ascii=False).encode()
        ).hexdigest()
        number, identity = literal(number), literal(identity)
        errors = []
        if not name or not category or gender not in ("ذكور", "اناث"):
            errors.append("missing fields")
        if not re.fullmatch("[0-9]+", number) or numbers[number] != 1:
            errors.append("registration")
        if (year, state, nxt) != (2026, "مقيد", 2027):
            errors.append("season")
        org = None
        if kind == "لاعب حر":
            if code or region or club != kind:
                errors.append("independent affiliation")
        elif (
            kind == "نادي"
            and code == "EAF-0140"
            and code not in directory
            and club == "المشروع القومى للموهبه"
        ):
            errors.append("affiliation pending")
        elif kind != "نادي" or code not in directory:
            errors.append("unknown code")
        else:
            org, alias = directory[code]
            if club not in (alias, org.name):
                errors.append("club alias")
            if region != org.region:
                errors.append("region mismatch")
        try:
            dob = datetime.datetime.fromisoformat(str(birth)).date()
        except ValueError:
            errors.append("birth date")
            dob = None
        try:
            identity, encoded, sex = decode_id(identity)
            if encoded != dob:
                errors.append("birth mismatch")
            if sex != ("M" if gender == "ذكور" else "F"):
                errors.append("gender mismatch")
        except ValidationError:
            errors.append("invalid ID" if identity else "missing ID")
        if ids[identity] != 1:
            errors.append("duplicate ID")
        for problem in errors:
            issues[problem].append(n)
        if set(errors) - {
            "affiliation pending",
            "invalid ID",
            "missing ID",
            "birth date",
            "birth mismatch",
            "gender mismatch",
            "club alias",
        }:
            continue
        if old.get(number) == key:
            reused += 1
            continue
        fingerprint = digest(identity if identity else "missing:" + number)
        if number in used or fingerprint in existing:
            issues["existing record conflict"].append(n)
            continue
        resolved.append(fingerprint)
        a = Athlete(
            name=name,
            org=org,
            digest=fingerprint,
            identity=cipher().encrypt(identity.encode()),
            birth=dob,
            gender="M" if gender == "ذكور" else "F",
        )
        new_players.append(a)
        legacy.append(Identifier(athlete=a, value=number, modern=False))
        history.append(
            HistoricalRegistration(
                athlete=a,
                number=number,
                organization=org,
                region=org.sporting_region if org else None,
                season=year,
                next_season=nxt,
                category=category,
                source_hash=key,
                original=cipher().encrypt(
                    json.dumps(r, default=str, ensure_ascii=False).encode()
                ),
                issues=errors,
                needs_update=bool(errors),
                pending_affiliation="affiliation pending" in errors,
            )
        )
    HeldIdentity.objects.bulk_create(held.values(), ignore_conflicts=True)
    for idx in range(0, len(resolved), 400):
        HeldIdentity.objects.filter(fingerprint__in=resolved[idx : idx + 400]).delete()
    Athlete.objects.bulk_create(new_players, batch_size=75)
    Identifier.objects.bulk_create(legacy, batch_size=150)
    HistoricalRegistration.objects.bulk_create(history, batch_size=75)
    totals = dict(
        rows=len(players),
        clubs=len(directory),
        regions=len({o.region for o, _ in directory.values()}),
        independent=sum(r[8] == "لاعب حر" for _, r in players),
        created=len(history),
        reused=reused,
        held=len(players) - len(history) - reused,
        accepted_free=HistoricalRegistration.objects.filter(
            organization=None, pending_affiliation=False
        ).count(),
        exceptions={k: len(v) for k, v in issues.items()},
    )
    if not commit:
        transaction.set_rollback(True)
    return totals, dict(issues)
