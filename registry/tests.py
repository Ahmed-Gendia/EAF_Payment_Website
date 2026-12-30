from .services import *
from django.test import TestCase, Client, override_settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.contrib.auth.models import Permission
from pypdf import PdfWriter
import io, time, pyotp, secrets


def photo():
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (6, 6)).save(buffer, "PNG")
    return SimpleUploadedFile("test.png", buffer.getvalue())


def pdf():
    buf = io.BytesIO()
    p = PdfWriter()
    p.add_blank_page(100, 100)
    p.write(buf)
    return SimpleUploadedFile("test.pdf", buf.getvalue())


today = timezone.localdate()


def client(u):
    c = Client(HTTP_HOST="127.0.0.1:8001" if u.is_staff else "localhost:8000")
    c.force_login(u)
    s = c.session
    from .sessions import begin

    begin(s, User.objects.get(pk=u.pk))
    s.save()
    return c


def call(c, k, obj=None, expected=200, **d):
    res = c.post("/api/v1/" + k + "/" + str(getattr(obj, "pk", 0)) + "/", d)
    assert res.status_code == expected, (k, res.status_code, res.content[:400])
    if expected == 200:
        return res.json()["id"]


class Flow(TestCase):
    def setUp(self):
        self.s = Season.objects.create(
            name="S",
            active=True,
            start=today,
            end=today,
            new=True,
            renew=True,
            transfer=True,
            guardian_under=18,
            club_new=120,
            club_renew=80,
            free_new=90,
            free_renew=60,
        )
        self.org = Organization.objects.create(name="A", active=True)
        self.other = Organization.objects.create(name="B", active=True)
        self.user = User.objects.create(username="club", org=self.org)
        self.c = client(self.user)
        self.x = client(User.objects.create(username="other", org=self.other))
        self.f = client(
            User.objects.create(username="finance", is_staff=True, is_superuser=True)
        )
        self.r = client(
            User.objects.create(username="reviewer", is_staff=True, is_superuser=True)
        )
        self.bank = Bank.objects.create(name="test", account="synthetic")
        self.d = dict(
            name="اختبار وهمي لاعب محلي",
            birth="2000-01-01",
            gender="M",
            national="30001010101234",
            coach="C",
            stage="خريج",
            phone="1",
            governorate="القاهرة",
        )

    def test_id_extraction(self):
        data = self.d.copy()
        del data["birth"], data["gender"]
        data["national"] = "٣٠٠٠٢٢٩٠١٠١٢٤٤"
        response = self.c.post("/do/new/0/", data)
        self.assertEqual(response.status_code, 302)
        athlete = Athlete.objects.get()
        self.assertEqual(athlete.birth, datetime.date(2000, 2, 29))
        self.assertEqual(athlete.gender, "F")
        self.assertEqual(athlete.digest, digest("30002290101244"))

    def test_id_errors(self):
        for value in [
            "300010101012345",
            "30002310101234",
            "40001010101234",
            "29913010101234",
            "39901010101234",
        ]:
            result = self.c.post("/api/v1/new/0/", dict(self.d, national=value))
            self.assertIn("national", result.json())
        response = self.c.post(
            "/api/v1/new/0/",
            dict(self.d, birth="2000-01-02", gender="F", name="test", phone="abc"),
        )
        self.assertEqual(set(response.json()), {"name", "birth", "gender", "phone"})
        self.assertFalse(Athlete.objects.exists())

    def test_club_fields(self):
        c = Client(HTTP_HOST="localhost:8000")
        page = c.post(
            "/club/",
            dict(
                national="300010101012345",
                email="bad",
                file=SimpleUploadedFile("bad.txt", b"bad"),
            ),
        )
        self.assertContains(page, "خطاب التفويض الرسمي من النادي")
        self.assertContains(page, "١٤ رقمًا فقط")
        self.assertContains(page, "أدخل بريدًا إلكترونيًا صالحًا")
        self.assertContains(page, "اختر خطاب التفويض بصيغة")
        self.assertContains(page, "registration.js")
        self.assertNotContains(page, "أدخل قيمة صحيحة.")

    def draft(self):
        i = Item.objects.get(pk=call(self.c, "new", **self.d))
        for doc in i.document_set.all():
            call(self.c, "upload", doc, file=photo() if doc.label == PHOTO else pdf())
        return i

    def approve(self, i):
        for doc in i.document_set.all():
            call(self.r, "document", doc, status="accepted")
        call(self.r, "review", i, checked=True, guardian=i.guardian)

    def pay(self, b, amount="120", **kw):
        return call(
            self.c,
            "payment",
            b,
            method="InstaPay",
            date=today,
            reference=kw.pop("reference", " 001 "),
            bank=self.bank.pk,
            file=pdf(),
            amount=amount,
            **kw
        )

    def test_full(self):
        i = self.draft()
        b = i.batch
        self.assertEqual(self.c.get("/").status_code, 200)
        self.assertNotContains(self.c.get("/roster/"), i.athlete.name)
        self.assertNotContains(self.x.get("/roster/"), i.athlete.name)
        call(self.x, "submit", b, 403, total=120)
        call(self.c, "submit", b, total=120)
        self.s.new = False
        self.s.club_new = 999
        self.s.save()
        b.refresh_from_db()
        self.assertEqual(b.total, 120)
        self.pay(b, expected=403)
        self.approve(i)
        self.pay(b, "100", expected=400)
        self.pay(b)
        p = Payment.objects.get()
        self.assertEqual(p.reference, " 001 ")
        call(self.f, "verify", p, 400, received=100, checked=True)
        call(self.f, "reject", p, reason="incorrect")
        self.pay(b)
        p = Payment.objects.last()
        self.pay(b, expected=403)
        call(self.r, "finalize", i, 400, checked=True)
        call(self.f, "verify", p, checked=True, received=120)
        call(self.r, "finalize", i, 400, checked=True)
        call(self.f, "receipt", p, file=pdf())
        call(self.f, "finalize", i, 400, checked=True)
        call(self.r, "finalize", i, checked=True)
        self.assertEqual(i.athlete.number, "11234")
        self.s.club_new = 888
        self.s.save()
        p.refresh_from_db()
        b.refresh_from_db()
        i.refresh_from_db()
        self.assertEqual((p.amount, b.total, i.fee), (120, 120, 120))
        call(self.f, "verify", p, 400, checked=True, received=120)
        call(self.r, "issue", i, file=pdf())
        call(
            self.r,
            "ship",
            b,
            recipient="R",
            address="A",
            phone="P",
            tracking="T",
            date=today,
        )
        call(self.c, "handover", i, 403, receiver="A", confirmation="ok")
        call(self.r, "deliver", i, 400, receiver="R", confirmation="ok")
        self.assertTrue(
            Delivery.objects.filter(
                card__item=i, actor__is_staff=True, final=False
            ).exists()
        )
        call(self.c, "transfer", i.athlete, destination=self.other.pk, file=pdf())
        self.assertEqual(Athlete.objects.get().org, self.org)
        call(self.r, "decide", Transfer.objects.get(), decision="approved", reason="ok")
        self.assertEqual(Athlete.objects.get().org, self.other)
        self.assertEqual(Athlete.objects.get().number, "11234")
        self.assertContains(self.r.get("/reports/"), "المدرب / C</td><td>1")
        self.assertEqual(self.r.get("/reports/?xlsx=1").status_code, 200)
        self.assertTrue(Event.objects.filter(action="finalize").exists())

    def test_isolation(self):
        i = self.draft()
        doc = i.document_set.first()
        for c, expected in [(self.c, 200), (self.x, 403)]:
            self.assertEqual(
                c.get("/file/" + str(doc.file_id) + "/").status_code, expected
            )
        call(self.x, "upload", doc, 403, file=pdf())
        call(self.x, "transfer", i.athlete, 403, destination=self.other.pk, file=pdf())
        call(self.c, "submit", i.batch, total=120)
        self.approve(i)
        self.pay(i.batch)
        self.assertNotContains(self.x.get("/"), str(i.batch_id))
        self.assertEqual(
            self.x.get(
                "/file/" + str(Payment.objects.get().proof_id) + "/"
            ).status_code,
            403,
        )
        call(
            client(User.objects.create(username="empty", is_staff=True)),
            "finalize",
            i,
            403,
            checked=True,
        )

    def test_batch(self):
        i = self.draft()
        call(self.c, "new", None, 400, **self.d)
        self.d["national"] = "30001010201234"
        j = self.draft()
        self.assertEqual(j.batch.total, 240)
        call(self.c, "submit", j.batch, 400, total=120)
        call(self.c, "submit", j.batch, total=240)

    def test_upload(self):
        with self.assertRaises(ValidationError):
            store(SimpleUploadedFile("test.pdf", b"bad"))
        with override_settings(STAGE=True):
            with self.assertRaises(ValidationError):
                store(pdf())

    def test_collision(self):
        for j in range(15):
            a = Athlete.objects.create(
                digest=str(j),
                gender="M",
                birth=today,
                identity=cipher().encrypt(b"1234"),
            )
            self.assertEqual(allocate(a), "1" + (str(j - 1) if j else "") + "1234")
        a = Athlete.objects.create(
            digest="f", gender="F", birth=today, identity=cipher().encrypt(b"1234")
        )
        Identifier.objects.create(athlete=a, value="21234")
        self.assertEqual(allocate(a), "201234")

    def test_legacy(self):
        n = self.d["national"]
        a = Athlete.objects.create(
            digest=digest(n),
            org=self.org,
            gender="M",
            birth=datetime.date(2000, 1, 1),
            identity=cipher().encrypt(n.encode()),
        )
        Identifier.objects.create(athlete=a, value="009")
        d = dict(athlete=str(a.pk))
        call(self.x, "renew", None, 403, **d)
        call(self.c, "renew", **d)
        self.assertFalse(a.number)
        call(self.c, "renew", None, 403, **d)

    def test_multi(self):
        ids = []
        for j in range(2):
            n = "3000101030" + str(j) + "234"
            a = Athlete.objects.create(
                name="test",
                org=self.org,
                digest=digest(n),
                gender="M",
                birth=datetime.date(2000, 1, 1),
                identity=cipher().encrypt(n.encode()),
            )
            Identifier.objects.create(athlete=a, value=str(j))
            ids.append(str(a.pk))
        i = self.draft()
        call(self.x, "multi", None, 400, athletes=ids, coach="x", stage="s")
        call(self.c, "multi", athletes=ids, coach="x", stage="s")
        batch = Selection.objects.get().batch
        self.assertEqual(batch.total, 160)
        self.assertEqual(i.batch.total, 120)
        for doc in Document.objects.filter(item__batch=batch):
            call(self.c, "upload", doc, file=pdf())
        call(self.c, "submit", batch, total=160)

    def test_guardian(self):
        self.d.update(birth="2018-01-01", national="31801010101234")
        self.d["consent"] = False
        i = self.draft()
        self.assertEqual(i.document_set.count(), 4)
        self.assertTrue(i.guardian)
        self.assertContains(self.c.get("/"), "هوية وموافقة ولي الأمر")
        call(self.c, "submit", i.batch, total=120)
        call(self.r, "review", i, 400, checked=True)
        for doc in i.document_set.all():
            call(self.r, "document", doc, status="accepted")
        call(self.r, "review", i, 400, checked=True)
        call(self.r, "review", i, checked=True, guardian=True)

    def test_auth(self):
        c = Client(HTTP_HOST="127.0.0.1:8001")
        key = pyotp.random_base32()
        pw = secrets.token_urlsafe()
        User.objects.create_user(
            "staff", password=pw, is_staff=True, otp=cipher().encrypt(key.encode())
        )
        d = dict(username="staff", password=pw, otp="bad")
        self.assertEqual(c.post("/", d).status_code, 200)
        remaining = 30 - time.time() % 30
        if remaining < 4:
            time.sleep(remaining + 0.2)
        d["otp"] = pyotp.TOTP(key).now()
        self.assertEqual(c.post("/", d).status_code, 302)
        self.assertEqual(c.get("/").status_code, 200)
        c.post("/exit/")
        self.assertEqual(c.post("/", d).status_code, 200)

    def test_accounts(self):
        c = Client(HTTP_HOST="localhost:8000")
        d = dict(
            username="org",
            password=secrets.token_urlsafe(),
            email="test@example.org",
            name="x",
            phone="1",
            title="admin",
            organization="test",
            address="addr",
            region="region",
            governorate="القاهرة",
            national="30001010101234",
            file=pdf(),
        )
        self.assertEqual(c.post("/club/", d).status_code, 302)
        v = User.objects.get(username="org")
        self.assertFalse(v.is_active)
        call(self.r, "authorize", v, decision="approved")
        v.refresh_from_db()
        self.assertTrue(v.is_active and v.org.active)
        self.assertEqual(self.r.get("/control/registry/user/add/").status_code, 200)
        call(self.r, "template", Policy.objects.first(), file=pdf())
        self.assertTrue(Policy.objects.first().template_id)

    def test_club_bulk_new(self):
        first = self.draft()
        self.d["national"] = "30001010401234"
        second = self.draft()
        self.assertEqual(first.batch_id, second.batch_id)
        b = first.batch
        call(self.c, "submit", b, total=240)
        for item in [first, second]:
            self.approve(item)
        self.pay(b, amount="240", confirm=True, confirmed_items=[first.pk, second.pk])
        self.assertEqual(b.payment_set.get().amount, 240)

    def test_reference(self):
        b = self.draft().batch
        call(self.c, "submit", b, total=120)
        self.approve(b.item_set.get())
        self.pay(b)
        self.c = self.x
        self.d["national"] = "30001010401234"
        second = self.draft().batch
        call(self.c, "submit", second, total=120)
        self.approve(second.item_set.get())
        self.pay(second, reference="001", expected=400)

    def test_free(self):
        self.c = client(User.objects.create(username="solo"))
        i = self.draft()
        self.assertEqual(i.fee, 90)
        call(self.c, "submit", i.batch, total=90)
        call(
            self.x,
            "payment",
            i.batch,
            403,
            method="InstaPay",
            date=today,
            reference="001",
            bank=self.bank.pk,
            file=pdf(),
            amount="90",
        )

    def test_signup(self):
        c = Client(HTTP_HOST="localhost:8000")
        d = dict(
            username="free",
            password=secrets.token_urlsafe(),
            email="test@example.org",
            name="x",
            phone="1",
        )
        response = c.post("/free/", d)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(c.post("/", d).status_code, 302)
        self.assertEqual(c.get("/do/new/0/").status_code, 200)
