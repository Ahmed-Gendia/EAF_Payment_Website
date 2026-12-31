"""Exercise the real demo seed and both portal routes in a disposable installation."""

import os, sys, tempfile, json, subprocess
from pathlib import Path
import pyotp, django
from django.core.management import call_command
from django.test import Client
from django.core.files.uploadedfile import SimpleUploadedFile


def exercise(home):
    from registry.tests import call, today
    from registry.models import (
        Athlete,
        User,
        Batch,
        Bank,
        Organization,
        Payment,
        Item,
        Season,
        Card,
        Delivery,
        Transfer,
        Event,
        Policy,
        Case,
        cipher,
    )
    from registry.workflow import (
        FORM,
        BIRTH,
        PHOTO,
        ID_CARD,
        GUARDIAN,
        profile,
        documents_ready,
    )

    call_command("seed_demo_data")
    call_command("seed_demo_data")
    counts = [
        m.objects.count() for m in (User, Athlete, Organization, Payment, Batch, Season)
    ]
    assert counts == [9, 9, 3, 7, 7, 2], counts
    print("Seed and repeat", counts)
    creds = json.loads(cipher().decrypt((home / "access.enc").read_bytes()))

    def login(name, pending=False):
        username = "demo." + name
        data = creds[username]
        key = data["key"]
        c = Client(HTTP_HOST="127.0.0.1:8101" if key else "localhost:8100")
        import time

        remaining = 30 - time.time() % 30
        if key and remaining < 5:
            time.sleep(remaining + 0.2)
        c.post(
            "/",
            dict(
                username=username,
                password=data["password"],
                otp=pyotp.TOTP(key).now() if key else "",
            ),
        )
        assert ("_auth_user_id" in c.session) == (not pending), name
        assert c.get("/").status_code == 200
        return c

    admin, fin, office, a, b, new, old = map(
        login, ("admin", "finance", "office", "clubA", "clubB", "new", "returning")
    )
    assert login("pending", True).get("/roster/").status_code == 403
    call(
        admin,
        "authorize",
        User.objects.get(username="demo.pending"),
        decision="approved",
    )
    assert login("pending").get("/roster/").status_code == 200
    print("Real logins, MFA, organization approval passed")
    s = Season.objects.get(active=True)
    org = Organization.objects.get(code="TEST-1")
    other = Organization.objects.get(code="TEST-2")

    def player(name):
        return Athlete.objects.get(name__startswith=name + " ")

    first, second, solo, waiting, issued, short, child, free = map(
        player, "آدم منى رامي سلمى مازن ليلى عمر سارة".split()
    )
    assert old.get(f"/athletes/{free.pk}/").status_code == 200
    assert new.get(f"/athletes/{free.pk}/").status_code == 404
    assert b.get(f"/athletes/{first.pk}/").status_code == 404
    assert (
        b.get(f"/file/{first.item_set.get().document_set.first().file_id}/").status_code
        == 403
    )
    assert fin.get(f"/athletes/{first.pk}/").status_code == 200
    assert admin.get(f"/organizations/{org.pk}/?tab=cards").status_code == 200
    assert fin.get(f"/organizations/{org.pk}/?tab=payments").status_code == 200
    assert office.get(f"/organizations/{org.pk}/?tab=payments").status_code == 403
    assert new.get(
        f"/file/{Policy.objects.get(name=FORM).template_id}/"
    ).content.startswith(b"%PDF")
    assert child.name.encode() not in admin.get("/roster/").content
    assert child.name.encode() in office.get("/?view=new").content
    assert child.name.encode() not in office.get("/?view=renew").content
    assert not child.identifier_set.exists()
    from registry.seasonal import forecast, custody

    projection = forecast(s, org)
    assert [
        projection[k]
        for k in ("projected", "charged", "paid", "due", "future", "remaining")
    ] == [s.club_renew * n for n in (5, 2, 1, 1, 3, 4)]
    assert custody(issued.item_set.get(season=s).card) == "delivered"
    assert admin.get("/reports/?section=history").status_code == 200
    from registry.analytics import sections

    for section in sections():
        page = admin.get("/reports/", dict(section=section))
        assert page.status_code == 200
        if section == "history":
            assert Season.objects.get(active=False).name.encode() in page.content
    print("Draft classification, projection, custody and six report views passed")
    report = fin.get(
        "/reports/", dict(season=s.name, organization=org.name, section="finance")
    )
    assert (
        report.status_code == 200
        and b"TEST-TXN-0006" in report.content
        and b"TEST-TXN-0007" not in report.content
    )
    assert b"TEST-TXN-0001" not in report.content
    timeline_url = f"/organizations/{org.pk}/?tab=history"
    previous_season = Season.objects.get(active=False)
    previous_batch = Payment.objects.get(reference="TEST-TXN-0001").batch
    current_batch = Payment.objects.get(reference="TEST-TXN-0006").batch
    current_history = admin.get(timeline_url).content
    assert (
        current_batch.ref.encode() in current_history
        and previous_batch.ref.encode() not in current_history
    )
    assert "تسليم الكارنيه".encode() in current_history
    archive = admin.get(timeline_url + f"&season={previous_season.pk}").content
    assert (
        previous_batch.ref.encode() in archive
        and current_batch.ref.encode() not in archive
    )
    assert "تجديد جماعي".encode() in archive
    complete = admin.get(timeline_url + "&season=all").content
    assert (
        current_batch.ref.encode() in complete
        and previous_batch.ref.encode() in complete
    )
    assert fin.get(timeline_url).status_code == 403
    print("Organization history, season selection, bulk renewals and delivery passed")
    previous = admin.get(
        f"/organizations/{org.pk}/?tab=payments&season={Season.objects.get(active=False).pk}"
    )
    assert (
        b"TEST-TXN-0001" in previous.content
        and b"TEST-TXN-0006" not in previous.content
    )
    assert a.get("/reports/").status_code == 403
    import io
    from pypdf import PdfReader

    for lang in ["ar", "en"]:
        fin.post("/language/", {"language": lang})
        res = fin.get(
            "/reports/",
            dict(pdf=1, section="finance", organization=org.name, season=s.name),
        )
        assert res.status_code == 200, res.status_code
        text = " ".join(
            page.extract_text() for page in PdfReader(io.BytesIO(res.content)).pages
        )
        assert "0006" in text and "0007" not in text and "114" in text, repr(text[:200])
        if os.environ.get("EAF_TEST_PDF"):
            (
                Path(os.environ["EAF_TEST_PDF"]) / ("finance-" + lang + ".pdf")
            ).write_bytes(res.content)
    print("Filtered Arabic and English PDF passed")
    assert a.get("/do/multi/0/").content.count(b'name="athletes"') >= 3
    print("Role, isolation, report, profile and PDF checks passed")

    def sample(n):
        path = next(Path("demo_uploads").glob(f"{n:02d}-*"))
        return SimpleUploadedFile(path.name, path.read_bytes())

    def upload_missing(c, batch):
        for i in batch.item_set.all():
            for d in i.document_set.filter(file=None):
                call(
                    c,
                    "upload",
                    d,
                    file=sample(
                        {FORM: 1, BIRTH: 2, PHOTO: 11, ID_CARD: 3, GUARDIAN: 4}.get(
                            d.label, 5
                        )
                    ),
                )

    def submit(c, batch):
        call(c, "submit", batch, total=batch.total)

    def pay(c, batch, ref, code=200):
        return call(
            c,
            "payment",
            batch,
            code,
            method="Deposit",
            date=today,
            bank=Bank.objects.get().pk,
            reference=ref,
            confirm=True,
            confirmed_items=list(batch.item_set.values_list("pk", flat=True)),
            amount=batch.total,
            file=sample(6),
        )

    def verify(p):
        call(office, "verify", p, 403, received=p.batch.total, checked=True)
        call(fin, "verify", p, received=p.batch.total, checked=True)
        call(fin, "receipt", p, file=sample(7))

    def approve(i):
        for d in i.document_set.all():
            call(office, "document", d, status="accepted", reason="TEST ONLY")
        if i.guardian:
            call(office, "review", i, 400, checked=True)
        call(office, "review", i, checked=True, guardian=i.guardian)

    def finish(i, c):
        call(office, "finalize", i, checked=True)
        i.refresh_from_db()
        assert i.approved and i.athlete.number
        call(office, "issue", i, file=sample(8))
        call(office, "deliver", i, receiver="TEST", confirmation="TEST")
        assert Delivery.objects.filter(card__item=i, actor__is_staff=True).count() == 1

    def complete(c, batch, ref):
        submit(c, batch)
        assert c.get(f"/do/payment/{batch.pk}/").status_code == 200
        verify(Payment.objects.get(pk=pay(c, batch, ref)))
        upload_missing(c, batch)
        for i in batch.item_set.all():
            approve(i)
        for i in batch.item_set.all():
            finish(i, c)

    d = dict(
        name="سامي اختبار رياضي محلي",
        national="30001010000910",
        coach="TEST",
        stage="خريج",
        phone="00000000000",
        governorate="القاهرة",
    )
    i = Item.objects.get(pk=call(new, "new", **d))
    form = i.document_set.get(label=FORM)
    assert (
        "تنزيل الاستمارة التجريبية"
        in new.get(f"/do/upload/{form.pk}/").content.decode()
    )
    complete(new, i.batch, "TEST-NEW")
    print("Free registration to final delivery passed")
    from registry.models import Claim

    legacy = Claim.objects.get()
    assert b"00989" in office.get("/?view=review").content
    call(
        office,
        "link",
        legacy,
        decision="approved",
        reason="Independent TEST check",
        checked=True,
    )
    linked = login("legacy")
    history = Athlete.objects.get(owner=legacy.user)
    assert not history.number
    renewal = Item.objects.get(pk=call(linked, "renew"))
    complete(linked, renewal.batch, "TEST-LEGACY")
    assert history.number and history.identifier_set.filter(value="00989").exists()
    print("Legacy claim and first renewal passed")
    single = Item.objects.get(pk=call(a, "renew", athlete=solo.pk))
    complete(a, single.batch, "TEST-SINGLE")
    call(a, "renew", None, 403, athlete=solo.pk)
    prior = [(profile(x).coach, profile(x).stage) for x in (first, second)]
    batch = Batch.objects.get(
        pk=call(a, "multi", athletes=[first.pk, second.pk], total=1, coach="WRONG")
    )
    assert batch.total == 2 * s.club_renew
    complete(a, batch, "TEST-BATCH")
    assert prior == [(profile(x).coach, profile(x).stage) for x in (first, second)]
    print(
        "Single, duplicate prevention, batch, preserved coach/stage and full payment passed"
    )
    i = child.item_set.get()
    assert not documents_ready(i)
    complete(b, i.batch, "TEST-MINOR")
    p = Payment.objects.get(reference="TEST-TXN-0007")
    call(fin, "verify", p, 400, received=p.amount, checked=True)
    call(fin, "reject", p, reason="Insufficient")
    approve(p.batch.item_set.get())
    pay(b, p.batch, "TEST-TXN-0004", 400)
    p = Payment.objects.get(reference="TEST-TXN-0006")
    approve(p.batch.item_set.get())
    verify(p)
    i = p.batch.item_set.get()
    path = a.post(
        f"/athletes/{waiting.pk}/correction/", dict(reason="coach", notes="test")
    ).url
    call(
        office,
        "correct",
        i,
        coach="TEST",
        stage=i.stage,
        reason="test",
        name=waiting.name,
        governorate=waiting.governorate,
        phone=waiting.phone,
    )
    assert office.post(path, dict(decision="approved")).status_code == 302
    p.refresh_from_db()
    assert p.status == "verified"
    call(office, "review", i, checked=True, guardian=i.guardian)
    finish(i, a)
    print("Minor checks, insufficient/duplicate payments and correction passed")
    num = issued.number
    original_doc = issued.item_set.get(season=s).document_set.first()
    call(
        a,
        "handover",
        issued.item_set.get(season=s),
        403,
        receiver="TEST",
        confirmation="TEST",
    )
    call(a, "transfer", issued, destination=other.pk, file=sample(10))
    call(office, "decide", Transfer.objects.get(), decision="approved", reason="TEST")
    issued.refresh_from_db()
    assert issued.org == other and issued.number == num and issued.item_set.count() == 2
    assert a.get(f"/athletes/{issued.pk}/").status_code == 404
    assert a.get(f"/file/{original_doc.file_id}/").status_code == 403
    assert b.get(f"/file/{original_doc.file_id}/").status_code == 403
    num = solo.number
    path = a.post(
        f"/athletes/{solo.pk}/exclude/", dict(reason="stopped", notes="TEST")
    ).url
    assert (
        office.post(path, dict(decision="approved", effective=today)).status_code == 200
    )
    assert fin.post(path, dict(decision="finance", reason="TEST")).status_code == 302
    assert (
        office.post(path, dict(decision="approved", effective=today)).status_code == 302
    )
    solo.refresh_from_db()
    assert not solo.org_id and solo.number == num and solo.item_set.count() == 2
    assert single.batch.payment_set.get().status == "verified"
    assert Event.objects.filter(
        action="case approved", actor__username="demo.office"
    ).exists()
    first_page = admin.get(timeline_url + "&season=all").content
    assert (
        "انتقال لاعب".encode() in first_page and "استبعاد لاعب".encode() in first_page
    )
    print(
        "Transfer and independent exclusion review with retained history and timeline passed"
    )


if __name__ == "__main__":
    if not __debug__ or os.getenv("EAF_STAGE", "0") != "0":
        raise RuntimeError("Local tests only")
    with tempfile.TemporaryDirectory() as tmp:
        from django.db import connections

        home = Path(tmp) / "eaf-sandbox" / "check"
        os.environ.update(
            EAF_HOME=str(home),
            EAF_STAGE="0",
            EAF_MODE="isolated-demo",
            DJANGO_SETTINGS_MODULE="demo_settings",
        )
        subprocess.run([sys.executable, "init.py"], check=True)
        (home / "demo-only").touch()
        (home / "prices.json").write_text("[570,570,57,57,18]")
        django.setup()
        try:
            call_command("migrate", verbosity=0)
            exercise(home)
        finally:
            connections.close_all()
