"""Compact, idempotent seed restricted to a dedicated training installation."""

import os, json, pyotp, secrets, datetime
from django.core.management.base import BaseCommand, CommandError
from django.core.management import call_command
from django.db import connection, transaction
from django.contrib.auth.models import Group, Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from registry.services import *
from registry.registration import decode_id


class Command(BaseCommand):
    help = "Initialize an explicitly isolated EAF demo. Use demo_local.py --reset for confirmed rotation."

    def handle(self, **kw):
        home = settings.HOME
        if not (
            os.getenv("EAF_MODE") == "isolated-demo"
            and os.getenv("EAF_STAGE") == "0"
            and settings.SETTINGS_MODULE == "demo_settings"
            and getattr(settings, "DEMO", False)
            and not settings.STAGE
            and connection.vendor == "sqlite"
            and home.parent.name == "eaf-sandbox"
            and (home / "demo-only").is_file()
            and (home / "sandbox.sqlite3").resolve() == connection.settings_dict["NAME"]
            and not (home / "sandbox.sqlite3").is_symlink()
        ):
            raise CommandError("Refused: dedicated local demo database required.")
        with transaction.atomic():
            if Event.objects.filter(action="DEMO INITIALIZED").exists():
                self.extend(home)
                self.stdout.write("Existing demo preserved.")
                return
            if any(
                model.objects.exists()
                for model in (
                    User,
                    Organization,
                    Athlete,
                    Season,
                    Bank,
                    Blob,
                    Batch,
                    Event,
                )
            ):
                raise CommandError("Refusing an unrecognized, populated database")
            self.create(home)
            self.extend(home)
            Event.objects.create(action="DEMO INITIALIZED", target="training")
        self.stdout.write(
            "Demo ready. Use the local Demo Access shortcut for enrollment."
        )

    def extend(self, home):
        marker = "DEMO OPERATIONS"
        if Event.objects.filter(action=marker).exists():
            return
        office = User.objects.get(username="demo.office")
        raw, birth, gender = decode_id("30001010008920")
        password = secrets.token_urlsafe(18)
        person = "هدى اختبار رياضي تجريبي"
        applicant = User.objects.create_user(
            "demo.legacy",
            password=password,
            first_name=person,
            email="legacy@example.invalid",
        )
        a = Athlete.objects.create(
            name=person,
            identity=cipher().encrypt(raw.encode()),
            digest=digest(raw),
            birth=birth,
            gender=gender,
            governorate="القاهرة",
            phone="00000000000",
        )
        Identifier.objects.create(athlete=a, value="00989")
        Profile.objects.create(athlete=a, editor=office, coach="نور", stage="خريج")

        def mock(n):
            path = next((settings.BASE / "demo_uploads").glob(f"{n:02d}-*"))
            return store(SimpleUploadedFile(path.name, path.read_bytes()), True)

        Claim.objects.create(
            user=applicant, number="00989", digest=a.digest, proof=mock(3)
        )
        prior = Payment.objects.get(reference="TEST-TXN-0002").batch.item_set.get()
        if not hasattr(prior, "card"):
            card = Card.objects.create(item=prior, file=mock(8), issuer=office)
            Delivery.objects.create(
                card=card,
                actor=office,
                receiver="TEST Club B",
                confirmation="TEST ONLY",
                final=False,
            )
            Delivery.objects.create(
                card=card,
                actor=prior.batch.user,
                receiver="TEST Athlete",
                confirmation="TEST ONLY",
                final=True,
            )
        path = home / "access.enc"
        creds = json.loads(cipher().decrypt(path.read_bytes()))
        creds[applicant.username] = {"password": password, "key": None}
        tmp = home / "access.new"
        tmp.write_bytes(cipher().encrypt(json.dumps(creds).encode()))
        tmp.replace(path)
        Event.objects.create(action=marker, target="training")

    def create(self, home):
        call_command("roles")
        today = timezone.localdate()
        now = timezone.now()
        prices = (
            json.loads((home / "prices.json").read_text())
            if (home / "prices.json").exists()
            else [90, 60, 120, 80, 18]
        )
        common = dict(
            zip(
                ["free_new", "free_renew", "club_new", "club_renew"],
                map(lambda x: Decimal(str(x)), prices[:4]),
            )
        )
        common["guardian_under"] = int(prices[4])
        previous = Season.objects.create(
            name="DEMO PREVIOUS",
            start=today - datetime.timedelta(days=370),
            end=today - datetime.timedelta(days=6),
            **common,
        )
        current = Season.objects.create(
            name="DEMO ACTIVE",delegation_open=True,
            active=True,
            start=today - datetime.timedelta(days=5),
            end=today + datetime.timedelta(days=365),
            new=True,
            renew=True,
            transfer=True,
            **common,
        )
        bank = Bank.objects.create(name="TEST ONLY", account="NO-BANK-DEMO")
        for name, low, high in [
            ("ابتدائي", 5, 13),
            ("إعدادي", 10, 17),
            ("ثانوي", 13, 21),
            ("جامعي", 15, None),
        ]:
            Option.objects.filter(name=name).update(
                suggested_min=low, suggested_max=high
            )
        ExclusionRule.objects.create(reason="incorrect", evidence_required=True)

        def sample(n):
            file = next((settings.BASE / "demo_uploads").glob(f"{n:02d}-*"))
            return store(SimpleUploadedFile(file.name, file.read_bytes()), n != 11)

        Policy.objects.filter(name=FORM).update(template=sample(1))
        orgs = [
            Organization.objects.create(
                name="نادي التجربة " + name,
                active=j < 2,
                code="TEST-" + str(j + 1),
                region="القاهرة",
                governorate="القاهرة",
                address="مقر تجريبي",
            )
            for j, name in enumerate(["الأول", "الثاني", "الثالث"])
        ]
        accounts = {}
        creds = {}
        for name, role, index in [
            ("admin", "super", None),
            ("finance", "Finance", None),
            ("office", "Secretariat", None),
            ("clubA", None, 0),
            ("clubB", None, 1),
            ("pending", None, 2),
            ("new", None, None),
            ("returning", None, None),
        ]:
            username = "demo." + name
            password = secrets.token_urlsafe(18)
            token = pyotp.random_base32() if role else None
            org = orgs[index] if index is not None else None
            u = User.objects.create_user(
                username,
                password=password,
                first_name="TEST " + name,
                email=name + "@example.invalid",
                phone="00000000000",
                is_staff=bool(role),
                is_superuser=role == "super",
                is_active=index != 2,
                org=org,
                authority=sample(9) if org else None,
                title="TEST",
                otp=cipher().encrypt(token.encode()) if token else None,
            )
            if role and role != "super":
                u.groups.add(Group.objects.get(name=role))
                perms = (
                    ["reports", "export"]
                    if role == "Finance"
                    else ["reports", "exclude", "deliver"]
                )
                u.user_permissions.add(
                    *Permission.objects.filter(
                        content_type__app_label="registry", codename__in=perms
                    )
                )
            accounts[name] = u
            creds[username] = {"password": password, "key": token}
            if org:
                Approval.objects.create(
                    applicant=u,
                    organization=org,
                    status="approved" if org.active else "pending",
                    employee=accounts["admin"] if org.active else None,
                    decided=now if org.active else None,
                )
        office = accounts["office"]
        finance = accounts["finance"]
        players = {}
        coaches = ["نور", "رامي", "هبة", "طارق", "ليلى", "آدم", "فاطمة", "حسام"]
        stages = [
            "خريج",
            "جامعي",
            "غير طالب",
            "خريج",
            "خريج",
            "خريج",
            "ابتدائي",
            "دراسات عليا",
        ]
        for j, name in enumerate(
            ["آدم", "منى", "رامي", "سلمى", "مازن", "ليلى", "عمر", "سارة"], 1
        ):
            # Synthetic fixture block 00. Never used for civil verification.
            raw = (
                ("3180101" if j == 7 else "3000101")
                + "00"
                + f"{j:03d}"
                + ("1" if j in (1, 3, 5, 7) else "2")
                + "0"
            )
            number, birth, gender = decode_id(raw)
            players[j] = Athlete.objects.create(
                name=name + " اختبار رياضي تجريبي",
                identity=cipher().encrypt(number.encode()),
                digest=digest(number),
                birth=birth,
                gender=gender,
                org=orgs[0] if j <= 5 else orgs[1] if j <= 7 else None,
                owner=accounts["returning"] if j == 8 else None,
                governorate="القاهرة",
                phone="00000000000",
            )
            if j != 7:
                allocate(players[j])

        def batch(ids, s, kind, approved=False, draft=False):
            a = players[ids[0]]
            u = a.owner or accounts["clubA" if a.org == orgs[0] else "clubB"]
            price = fee(s, u, kind)
            stamp = now - datetime.timedelta(days=20) if s == previous else now
            b = Batch.objects.create(
                is_group=len(ids) > 1,
                org=a.org,
                season=s,
                user=u,
                submitted=None if draft else stamp,
                total=price * len(ids),
            )
            b.created = stamp
            b.save(update_fields=["created"])
            if len(ids) > 1:
                Selection.objects.create(batch=b)
            for j in ids:
                a = players[j]
                item = Item.objects.create(
                    athlete=a,
                    season=s,
                    batch=b,
                    fee=price,
                    kind=kind,
                    coach=coaches[j - 1],
                    stage=stages[j - 1],
                    guardian=age(a.birth, timezone.localtime(stamp).date())
                    < s.guardian_under,
                    status="approved" if approved else "pending",
                    reviewer=office if approved else None,
                    approved_by=office if approved else None,
                    approved=stamp if approved else None,
                )
                sync_documents(item)
                for doc in item.document_set.all():
                    if draft and doc.label != PHOTO:
                        continue
                    n = {FORM: 1, BIRTH: 2, PHOTO: 11, ID_CARD: 3, GUARDIAN: 4}.get(
                        doc.label, 5
                    )
                    doc.file = sample(n)
                    doc.status = "accepted" if approved else "pending"
                    doc.save()
                if approved:
                    if not documents_ready(item, True):
                        raise CommandError("Missing seed documentation")
                    Event.objects.create(
                        actor=office,
                        action="finalize",
                        target=str(item.pk),
                        detail="DEMO",
                    )
            return b

        def payment(b, n, status="verified", short=False):
            verified = status == "verified"
            paid = b.total if not short else (b.total / 2).quantize(Decimal(".01"))
            if verified and paid != b.total:
                raise CommandError("Insufficient seed amount")
            p = Payment.objects.create(
                batch=b,
                method="Deposit",
                bank=bank,
                reference=f"TEST-TXN-{n:04d}",
                date=timezone.localtime(b.created).date(),
                amount=paid,
                proof=sample(6),
                receipt=sample(7) if verified else None,
                status=status,
                verifier=finance if verified else None,
            )
            Event.objects.create(
                actor=finance if verified or status == "invalid" else b.user,
                action={
                    "verified": "verify",
                    "pending": "payment",
                    "invalid": "reject",
                }[status],
                target=str(p.pk),
                detail="DEMO",
            )

        payment(batch([1, 2, 3, 4, 5], previous, "renew", True), 1)
        payment(batch([6], previous, "new", True), 2)
        payment(batch([8], previous, "new", True), 3)
        done = batch([5], current, "renew", True)
        payment(done, 4)
        card = Card.objects.create(
            item=done.item_set.get(), issuer=office, file=sample(8)
        )
        Delivery.objects.create(
            card=card,
            actor=office,
            receiver="TEST Club A",
            confirmation="TEST ONLY",
            final=False,
        )
        pending = batch([4], current, "renew")
        payment(pending, 5, "invalid")
        payment(pending, 6, "pending")
        payment(batch([6], current, "renew"), 7, "pending", True)
        batch([7], current, "new", draft=True)
        (home / "access.enc").write_bytes(cipher().encrypt(json.dumps(creds).encode()))
