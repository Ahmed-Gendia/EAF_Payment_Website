from .tests import client, call, photo, pdf, today
from .services import *
from django.test import TestCase, Client
from django.contrib.auth.models import Group
from django.core.management import call_command
import secrets, pyotp


class PortalTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("roles")
        cls.s = Season.objects.create(
            name="Synthetic",
            start=today,
            end=today,
            new=True,
            renew=True,
            transfer=True,
            active=True,
            guardian_under=18,
            free_new=110,
            free_renew=45,
            club_new=90,
            club_renew=Decimal("73.25"),
        )
        cls.org = Organization.objects.create(name="Test A", active=True)
        cls.other = Organization.objects.create(name="Test B", active=True)
        cls.club = User.objects.create(username="club", org=cls.org)
        cls.outside = User.objects.create(username="second", org=cls.other)
        cls.free = User.objects.create(username="free")
        cls.admin = User.objects.create(
            username="admin", is_staff=True, is_superuser=True
        )
        cls.sec = User.objects.create(username="secretary", is_staff=True)
        cls.finance = User.objects.create(username="cashier", is_staff=True)
        cls.sec.groups.add(Group.objects.get(name="Secretariat"))
        cls.finance.groups.add(Group.objects.get(name="Finance"))
        cls.bank = Bank.objects.create(name="Synthetic", account="NONE", beneficiary="Test beneficiary")
        cls.a = cls.historical(1, cls.org)
        cls.b = cls.historical(2, cls.org)
        cls.x = cls.historical(3, cls.other)
        cls.old = cls.historical(4, None)
        cls.already = cls.historical(5, cls.org)
        cls.wait = cls.historical(6, cls.org)
        for a, ok in [(cls.already, True), (cls.wait, False)]:
            batch = Batch.objects.create(
                season=cls.s,
                user=cls.club,
                org=cls.org,
                submitted=timezone.now(),
                total=cls.s.club_renew,
            )
            Item.objects.create(
                athlete=a,
                season=cls.s,
                batch=batch,
                kind="renew",
                coach="existing",
                stage="خريج",
                guardian=False,
                fee=batch.total,
                approved=timezone.now() if ok else None,
                status="approved" if ok else "pending",
            )

    @classmethod
    def historical(cls, j, org):
        n = f"3000101{j:05d}34"
        a = Athlete.objects.create(
            name=f"Runner {j:02d}",
            org=org,
            digest=digest(n),
            identity=cipher().encrypt(n.encode()),
            gender="M",
            birth=datetime.date(2000, 1, 1),
        )
        Identifier.objects.create(athlete=a, value=f"00{j}")
        Profile.objects.create(
            athlete=a,
            coach="Coach " + str(j),
            stage="جامعي" if j % 2 else "خريج",
            editor=cls.sec,
        )
        return a

    def setUp(self):
        self.c = client(self.club)
        self.xc = client(self.outside)
        self.staff = client(self.sec)
        self.super = client(self.admin)
        self.fin = client(self.finance)
        self.guest = Client(HTTP_HOST="localhost:8000")
        self.account = dict(username="applicant", password=secrets.token_urlsafe())

    def apply(self):
        # Grandfathered pending applications remain reviewable after public signup retires.
        from .storage import store

        org = Organization.objects.create(
            name="Pending", address="Test street", region="R", governorate="القاهرة"
        )
        v = User.objects.create_user(
            **self.account,
            first_name="Authorized",
            org=org,
            is_active=False,
            title="Official",
            email="test@example.org",
            phone="123",
            authority=store(pdf()),
            identity=cipher().encrypt(b"30001010101234"),
        )
        Approval.objects.create(applicant=v, organization=org)
        return v

    def test_seasonal_delegation(self):
        self.s.new = self.s.renew = False
        self.s.delegation_open = True
        self.s.save()
        self.org.code = "EAF-0999"
        self.org.sporting_region = Region.objects.create(name="منطقة اختبار")
        self.org.save()
        data = dict(
            code=self.org.code,
            title="Admin",
            phone="00000000000",
            name="Test Club Representative Sample",
            email="a@example.org",
        )
        self.assertNotContains(self.guest.get("/club/"), self.a.name)
        for decision in ("rejected", "approved"):
            self.assertContains(
                self.guest.post("/club/", dict(data, file=pdf())), "قيد المراجعة"
            )
            row = Delegation.objects.latest("pk")
            self.assertIsNone(row.account)
            self.assertEqual(self.fin.get("/delegations/").status_code, 403)
            self.assertEqual(self.xc.get(f"/file/{row.letter_id}/").status_code, 403)
            self.assertEqual(self.super.get(f"/file/{row.letter_id}/").status_code, 200)
            self.assertContains(self.super.get("/delegations/"), "EAF-0999")
            response = self.super.post(
                "/delegations/",
                dict(
                    request=row.pk,
                    decision=decision,
                    username="delegate",
                    reason="Test",
                ),
            )
            row.refresh_from_db()
            self.assertEqual(row.status, decision)
        temp = response.context["temporary"]
        self.assertContains(
            self.super.get(
                "/directory/", dict(status="approved", region=self.org.region)
            ),
            "EAF-0999",
        )
        self.assertEqual(self.fin.get("/directory/").status_code, 403)
        self.s.delegation_open = False
        self.s.save()
        self.assertNotContains(self.guest.get("/club/"), "EAF-0999")
        auth = dict(username="delegate", password=temp)
        self.assertEqual(self.guest.post("/", auth).url, "/first-password/")
        self.assertEqual(self.guest.get("/roster/").url, "/first-password/")
        first = self.guest.get("/first-password/")
        self.assertContains(first, "تغيير كلمة المرور عند تسجيل الدخول لأول مرة", count=2)
        self.assertNotContains(first, 'class="sidebar"')
        self.assertContains(first, 'name="next" value="/first-password/"')
        self.assertEqual(self.guest.get("/static/style.css").status_code, 200)
        self.assertEqual(self.guest.get("/static/session.js").status_code, 200)
        self.assertEqual(
            self.guest.post("/api/v1/renew/0/", dict(athlete=self.a.pk)).status_code,
            403,
        )
        pw = secrets.token_urlsafe()
        self.assertEqual(
            self.guest.post(
                "/first-password/",
                dict(old_password=temp, new_password1=pw, new_password2=pw),
            ).status_code,
            302,
        )
        self.assertEqual(self.guest.post("/", dict(auth, password=pw)).status_code, 302)
        self.assertContains(self.guest.get("/roster/"), self.a.name)
        self.assertEqual(self.guest.get(f"/athletes/{self.x.pk}/").status_code, 404)
        self.super.post(
            "/delegations/", dict(request=row.pk, decision="suspended", reason="Test")
        )
        self.assertEqual(self.guest.get("/roster/").status_code, 403)
        self.assertFalse(User.objects.get(username="delegate").is_active)
        self.super.post(
            "/delegations/", dict(request=row.pk, decision="reset", reason="Test")
        )
        row.refresh_from_db()
        self.assertTrue(operational(row.account))
        row.expires = timezone.now() - datetime.timedelta(minutes=1)
        row.save()
        self.assertFalse(operational(User.objects.get(username="delegate")))
        self.super.post(
            "/delegations/", dict(request=row.pk, decision="revoked", reason="Test")
        )
        self.assertFalse(User.objects.get(username="delegate").is_active)
        self.assertTrue(
            Event.objects.filter(
                action="delegation approved", actor=self.admin
            ).exists()
        )

    def test_official_import(self):
        from .official import ingest
        from unittest.mock import patch
        from .seasonal import outstanding_roster, forecast

        self.s.start = datetime.date(2027, 1, 1)
        self.s.end = datetime.date(2027, 12, 31)
        self.s.override = True
        self.s.save()
        source = (
            [
                (
                    2,
                    (
                        "00077",
                        "Test",
                        "'30001010999910",
                        "ذكور",
                        "A",
                        "2000-01-01",
                        "Club",
                        "EAF-0901",
                        "نادي",
                        "منطقة اختبار",
                        2026,
                        "مقيد",
                        2027,
                    ),
                )
            ],
            [(2, ("EAF-0901", "Club", "نادي", "منطقة اختبار", "Club", 1, None, None))],
            [(2, ("منطقة اختبار",))],
        )
        with patch("registry.official.read", return_value=source):
            self.assertEqual(ingest(None)[0]["created"], 1)
            self.assertFalse(HistoricalRegistration.objects.exists())
            self.assertEqual(ingest(None, True)[0]["created"], 1)
            self.assertEqual(ingest(None, True)[0]["reused"], 1)
            source[0].append((3, source[0][0][1]))
            self.assertEqual(ingest(None)[0]["held"], 2)
        row = HistoricalRegistration.objects.get()
        self.assertEqual(row.number, "00077")
        self.assertEqual(row.organization.code, "EAF-0901")
        self.assertEqual(row.region.name, "منطقة اختبار")
        self.assertEqual(row.season, 2026)
        self.assertFalse(row.athlete.item_set.exists())
        self.assertEqual(outstanding_roster(self.s, row.organization).count(), 1)
        self.assertFalse(Batch.objects.filter(org=row.organization).exists())
        self.assertContains(
            self.fin.get("/reports/", {"section": "people", "region": row.region.name}),
            "Club",
        )
        self.assertEqual(self.xc.get(f"/athletes/{row.athlete_id}/").status_code, 404)

    def test_independent_legacy_review(self):
        a = self.old
        HistoricalRegistration.objects.create(
            athlete=a,
            number="004",
            season=2026,
            next_season=2027,
            needs_update=True,
            issues=["invalid ID"],
        )
        c = client(self.free)
        call(c, "claim", number="004", national="30001010999910", file=pdf())
        claim = Claim.objects.get()
        data = dict(decision="approved", checked=True, reason="review")
        call(self.staff, "link", claim, 400, **data)
        call(self.staff, "link", claim, independent=True, **data)
        a.refresh_from_db()
        self.assertEqual(a.owner, self.free)
        self.assertTrue(a.historicalregistration.needs_update)

    def test_incomplete_legacy_payment_and_correction(self):
        from unittest.mock import patch
        from .official import ingest

        self.s.start = datetime.date(2027, 1, 1)
        self.s.end = datetime.date(2027, 12, 31)
        self.s.override = True
        self.s.save()
        code = "EAF-0901"
        source = (
            [
                (
                    2,
                    (
                        "00177",
                        "Test",
                        "30000000999910",
                        "ذكور",
                        "A",
                        "2000-01-01",
                        "Club",
                        code,
                        "نادي",
                        "منطقة اختبار",
                        2026,
                        "مقيد",
                        2027,
                    ),
                ),
                (
                    3,
                    (
                        "00178",
                        "Pending",
                        "30001010999810",
                        "ذكور",
                        "A",
                        "2000-01-01",
                        "المشروع القومى للموهبه",
                        "EAF-0140",
                        "نادي",
                        None,
                        2026,
                        "مقيد",
                        2027,
                    ),
                ),
            ],
            [(2, (code, "Club", "نادي", "منطقة اختبار", "Club", 1, None, None))],
            [(2, ("منطقة اختبار",))],
        )
        with patch("registry.official.read", return_value=source):
            self.assertEqual(ingest(None, True)[0]["created"], 2)
            self.assertEqual(ingest(None, True)[0]["created"], 0)
        self.assertFalse(Organization.objects.filter(code="EAF-0140").exists())
        self.assertTrue(
            HistoricalRegistration.objects.get(number="00178").pending_affiliation
        )
        h = HistoricalRegistration.objects.get(number="00177")
        self.assertTrue(h.needs_update)
        u = User.objects.create_user(username="replacement", org=h.organization)
        from .storage import store

        Delegation.objects.create(
            account=u,
            season=self.s,
            org=h.organization,
            letter=store(pdf()),
            status="approved",
        )
        club = client(u)
        self.assertContains(club.get("/roster/"), "البيانات تحتاج إلى تحديث")
        item = Item.objects.get(pk=call(club, "renew", athlete=h.athlete_id))
        b = item.batch
        call(club, "submit", b, total=b.total)
        self.assertContains(club.get("/?view=requests"), "/identity/")
        fields = dict(
            reference="000Legacy",
            date=today,
            method="Transfer",
            bank=self.bank.pk,
            amount=b.total,
        )
        p = Payment.objects.get(pk=call(club, "payment", b, file=photo(), **fields))
        call(self.fin, "verify", p, checked=True, received=b.total)
        call(self.fin, "receipt", p, file=pdf())
        call(self.staff, "review", item, 400, checked=True)
        call(self.staff, "finalize", item, 400, checked=True)
        call(self.staff, "issue", item, 400, file=pdf())
        url = f"/identity/{item.pk}/"
        self.assertEqual(self.xc.get(url).status_code, 403)
        for n in ("30001010000134", "30001010999910"):
            res = club.post(url, dict(name="Test", national=n, proof=pdf()))
            self.assertEqual(res.status_code, 302)
            req = IdentityUpdate.objects.latest("pk")
            self.assertEqual(self.xc.get(f"/file/{req.proof_id}/").status_code, 403)
            self.assertContains(self.staff.get(url), n)
            data = dict(
                proposal=req.pk, decision="approved", reason="test", verified=True
            )
            res = self.staff.post(url, data)
            if n.endswith("134"):
                self.assertContains(res, "تعارض")
                self.staff.post(url, dict(data, decision="returned"))
            else:
                self.assertEqual(res.status_code, 302)
        h.refresh_from_db()
        self.assertFalse(h.needs_update)
        self.assertEqual(
            cipher().decrypt(h.athlete.identity).decode(), "30001010999910"
        )
        self.assertIn("30000000999910", cipher().decrypt(h.original).decode())
        self.assertEqual(h.athlete.identifier_set.get().value, "00177")
        self.assertTrue(
            Event.objects.get(action="identity approved", actor=self.sec).changes
        )
        call(club, "payment", b, 403, file=photo(), **fields)
        self.assertEqual(b.payment_set.get().status, "verified")
        call(
            self.staff,
            "correct",
            item,
            name="لاعب اختبار محلي تجريبي",
            phone="00000000000",
            governorate="القاهرة",
            stage="خريج",
            coach="Test",
            reason="Missing details",
        )
        item.refresh_from_db()
        self.assertTrue(applicable(item))
        for doc in item.document_set.all():
            if doc.label not in rules(item):
                call(club,"upload",doc,403,file=pdf())
                continue
            call(club, "upload", doc, file=photo() if doc.label == PHOTO else pdf())
            call(self.staff, "document", doc, status="accepted")
        call(self.staff, "review", item, checked=True)
        call(self.staff, "finalize", item, checked=True)
        call(self.staff, "issue", item, file=pdf())
        self.assertTrue(
            item.athlete.identifier_set.filter(value="00177", modern=False).exists()
        )
        self.assertTrue(item.athlete.identifier_set.filter(modern=True).exists())
        self.assertEqual(b.payment_set.count(), 1)

    def test_pending_to_live(self):
        v = self.apply()
        profile = self.super.get(f"/organizations/{v.org_id}/")
        self.assertContains(profile, "بانتظار مراجعة خطاب التفويض")
        self.assertContains(profile, f"/do/authorize/{v.pk}/")
        self.assertContains(profile, f"/file/{v.authority_id}/?preview=1")
        self.assertNotContains(
            self.guest.post("/", dict(self.account, password="bad")), pending_message()
        )
        self.assertContains(self.guest.post("/", self.account), pending_message())
        self.assertEqual(self.guest.get("/roster/").status_code, 403)
        self.assertEqual(self.guest.get("/do/new/0/").status_code, 403)
        detail = f"/do/authorize/{v.pk}/"
        response = self.super.get(detail)
        for text in [
            "Authorized",
            "Test street",
            "Official",
            "example.org",
            "معاينة خطاب التفويض",
        ]:
            self.assertContains(response, text)
        self.assertNotContains(response, "30001010101234")
        path = f"/file/{v.authority_id}/?preview=1"
        self.assertTrue(
            self.super.get(path)["Content-Disposition"].startswith("inline")
        )
        self.assertEqual(self.c.get(path).status_code, 403)
        self.assertEqual(self.fin.get(detail).status_code, 403)
        self.staff.post(detail, {"decision": "approved"})
        v.refresh_from_db()
        self.assertFalse(v.is_active)
        self.assertContains(
            self.super.post(detail, {"decision": "more"}), "أدخل سبب القرار"
        )
        self.staff.post(detail, {"decision": "more", "reason": "New letter"})
        self.assertContains(self.guest.post("/", self.account), "New letter")
        self.assertContains(
            self.super.post(detail, {"decision": "approved"}, follow=True),
            "تم اعتماد حساب الهيئة الرياضية بنجاح.",
        )
        self.assertEqual(self.guest.post("/", self.account).status_code, 302)
        self.assertContains(self.guest.get("/"), "Pending")
        self.assertContains(
            self.guest.get("/do/multi/0/"),
            "لا يوجد لاعبون مقيدون بهذه الهيئة الرياضية.",
        )
        v.refresh_from_db()
        self.assertTrue(v.is_active and v.org.active and v.approval.decided)
        self.assertEqual(v.approval.employee, self.admin)
        self.assertTrue(v.notice_set.exists())
        self.assertTrue(
            Event.objects.filter(
                actor=self.admin, action="authorize", target=str(v.pk)
            ).exists()
        )

    def test_approval_notification_and_portal_language(self):
        from django.core import mail

        v = self.apply()
        call(self.super, "authorize", v, decision="approved")
        call_command("mailqueue")
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("تم اعتماد حساب الهيئة", mail.outbox[0].body)
        self.assertNotIn("30001010101234", mail.outbox[0].body)
        self.assertContains(self.guest.get("/", HTTP_ACCEPT_LANGUAGE="en"), 'dir="rtl"')
        self.guest.post("/language/", {"language": "en", "next": "/"})
        self.assertContains(self.guest.get("/"), 'dir="ltr"')

    def test_post_transfer_file_boundary(self):
        i = self.wait.item_set.get()
        doc = Document.objects.create(item=i, label="Evidence", file=store(pdf()))
        path = f"/file/{doc.file_id}/"
        self.assertEqual(self.c.get(path).status_code, 200)
        self.wait.org = self.other
        self.wait.save()
        for c in (self.c, self.xc):
            self.assertEqual(c.get(path).status_code, 403)

    def test_decline(self):
        v = self.apply()
        call(self.super, "authorize", v, 400, decision="declined")
        call(
            self.super, "authorize", v, decision="declined", reason="Missing signature"
        )
        self.assertContains(self.guest.post("/", self.account), "Missing signature")
        self.assertNotIn("_auth_user_id", self.guest.session)

    def test_free_states(self):
        c = client(self.free)
        self.assertContains(c.get("/"), "/do/new/")
        self.assertNotContains(c.get("/"), "/do/renew/")
        self.assertEqual(c.get("/do/renew/0/").status_code, 403)
        data = dict(
            name="اختبار لاعب حر محلي",
            national="30001010101234",
            governorate="الجيزة",
            stage="جامعي",
            coach="New coach",
            phone="123",
            school=False,
            identity=False,
            photo=photo(),
        )
        item = Item.objects.get(pk=call(c, "new", **data))
        self.assertFalse(item.athlete.identifier_set.exists())
        self.assertNotContains(self.super.get("/roster/"), data["name"])
        self.assertContains(self.staff.get("/?view=new"), data["name"])
        self.assertNotContains(self.staff.get("/?view=renew"), data["name"])
        self.assertEqual(
            [v for _, v, _ in self.super.get("/reports/").context["metrics"]][:3],
            [1, 2, 1],
        )
        self.assertContains(c.get("/"), "متابعة الطلب")
        self.assertNotContains(c.get("/"), "/do/new/")
        self.assertEqual(
            c.post("/do/new/0/", dict(data, national="30001010201234")).status_code, 403
        )
        self.assertEqual(item.document_set.count(), 4)
        self.assertTrue(item.document_set.get(label=PHOTO).file_id)
        self.assertFalse(documents_ready(item))
        call(c, "submit", item.batch, total=110)
        call(self.staff, "review", item, 400, checked=True)

    def test_linked(self):
        c = client(self.free)
        call(c, "claim", number="004", national="30001010000434", file=pdf())
        claim = Claim.objects.get()
        self.assertFalse(Athlete.objects.filter(owner=self.free).exists())
        self.assertEqual(c.get("/do/new/0/").status_code, 403)
        call(
            self.fin,
            "link",
            claim,
            403,
            decision="approved",
            checked=True,
            reason="checked",
        )
        call(self.staff, "link", claim, 400, decision="approved", reason="unchecked")
        call(
            self.staff,
            "link",
            claim,
            decision="approved",
            checked=True,
            reason="independent check",
        )
        self.free.refresh_from_db()
        c = client(self.free)
        self.assertContains(c.get("/"), "/do/renew/")
        self.assertNotContains(c.get("/"), "/do/new/")
        self.assertContains(c.get("/do/renew/0/"), "Coach 4")
        call(c, "renew", None, 403, athlete=str(self.x.pk))
        item = Item.objects.get(pk=call(c, "renew", coach="overwrite"))
        self.assertEqual(
            (item.athlete_id, item.coach, item.fee), (self.old.pk, "Coach 4", 45)
        )
        call(c, "renew", None, 403)
        self.assertEqual(c.get("/do/multi/0/").status_code, 403)

    def test_renewal_csrf(self):
        strict = Client(HTTP_HOST="localhost:8000", enforce_csrf_checks=True)
        strict.cookies = self.c.cookies
        for path, data in [
            ("/do/renew/0/", dict(athlete=self.a.pk)),
            ("/do/multi/0/", dict(pick="create", athletes=[self.a.pk, self.b.pk])),
        ]:
            self.assertContains(strict.get(path, follow=True), "متابعة للسداد")
            self.assertEqual(strict.post(path, data).status_code, 403)
        self.assertFalse(self.a.item_set.exists())

    def test_shared_proposals(self):
        self.old.owner = self.free
        self.old.save()
        for actor, a in [(self.c, self.a), (client(self.free), self.old)]:
            path = f"/athletes/{a.pk}/correction/"
            old = profile(a).coach
            form = actor.get(path)
            self.assertContains(form,old)
            self.assertNotContains(form,"textarea")
            data = dict(coach="Revised",org=self.other.pk,gender="F",number="0000")
            url = actor.post(path,data).url
            self.assertEqual(actor.post(path,data).url,url)
            self.assertEqual(profile(a).coach,old)
            self.assertContains(actor.get(url),"إلغاء طلب التعديل")
            cancel=dict(decision="cancel",confirm="yes")
            self.assertEqual(self.xc.post(url,cancel).status_code,404)
            self.assertEqual(actor.post(url,dict(decision="cancel")).status_code,403)
            self.assertEqual(actor.post(url,cancel).status_code,302)
            self.assertEqual(profile(a).coach,old)
            self.assertEqual(self.super.post(url,dict(decision="approved")).status_code,403)
            self.assertTrue(Case.objects.filter(athlete=a,status="cancelled").exists())
            next_url=actor.post(path,data).url
            self.assertNotEqual(next_url,url)
            self.assertEqual(self.super.post(next_url,dict(decision="approved")).status_code,302)
            self.assertEqual(actor.post(next_url,cancel).status_code,404)
            self.assertEqual(profile(a).coach,"Revised")
        self.assertEqual(Event.objects.filter(action="cancel profile changes").count(),2)

    def test_personal_new_direct(self):
        c=client(self.free)
        data=dict(name="اختبار لاعب حر محلي",national="30001010101234",governorate="الجيزة",
                  stage="جامعي",coach="Coach",phone="123",photo=photo())
        result=c.post("/do/new/0/",data)
        batch=Batch.objects.get(user=self.free)
        self.assertEqual(result.url,f"/do/payment/{batch.pk}/")
        self.assertTrue(batch.submitted)
        self.assertContains(c.get(result.url),"InstaPay")
        self.assertEqual(c.post("/do/new/0/",dict(data,photo=photo())).status_code,403)
        self.assertEqual(Batch.objects.filter(user=self.free).count(),1)

    def test_personal_workspace(self):
        self.old.owner=self.free
        self.old.save()
        c=client(self.free)
        home=c.get("/")
        for link in ["/do/multi/","/roster/","/club/","/do/transfer/"]:
            self.assertNotContains(home,link)
        self.assertEqual(c.get(f"/athletes/{self.a.pk}/").status_code,404)
        self.assertEqual(c.post("/do/renew/0/").status_code,302)
        b=self.old.item_set.get().batch
        detail=f"/?view=requests&request={b.ref}"
        self.assertEqual(self.c.get(detail).status_code,404)
        self.assertContains(c.get(detail),"إلغاء الطلب")
        self.assertNotContains(c.get("/?view=requests"),"/do/upload/")
        self.assertContains(c.get(detail), "سجل الطلب")
        self.assertEqual(c.post(f"/renewals/{b.pk}/cancel/",dict(
            lines=[b.item_set.get().pk],all="yes",no_transfer="yes")).status_code,302)
        self.assertContains(c.get("/"),"/do/renew/0/")

    def test_receipt_separation(self):
        self.c.post("/do/multi/0/",dict(pick="create",athletes=[self.a.pk,self.b.pk]))
        b=Selection.objects.get().batch
        self.c.post(f"/do/payment/{b.pk}/",dict(amount=b.total, date=today, file=photo(),
            reference="000901",confirmed_items=list(b.item_set.values_list("pk",flat=True))))
        payment=b.payment_set.get()
        call(self.fin,"verify",payment,checked=True,received=b.total)
        call(self.super,"receipt",payment,file=pdf())
        payment.refresh_from_db()
        self.assertContains(self.fin.get(f"/finance/{b.ref}/"),"رفع الإيصال")
        receipt=f"/file/{payment.receipt_id}/"
        listing=self.c.get("/?view=receipts")
        self.assertContains(listing,receipt)
        self.assertNotContains(listing,str(payment.proof_id))
        self.assertEqual(b.payment_set.count(),1)
        self.assertTrue(self.c.get(receipt+"?preview=1")["Content-Disposition"].startswith("inline"))
        self.assertTrue(self.c.get(receipt)["Content-Disposition"].startswith("attachment"))
        self.assertEqual(self.xc.get(receipt).status_code,403)
        self.assertEqual(self.staff.get(receipt).status_code,403)
        self.assertTrue(Event.objects.filter(actor=self.admin,action="receipt",target=str(payment.pk)).exists())

    def test_club_edit(self):
        url = f"/athletes/{self.a.pk}/"
        self.assertContains(self.c.get(url), "تعديل بيانات اللاعب", count=1)
        self.assertEqual(self.c.post(url+"exclude/").status_code, 403)
        self.assertEqual(self.xc.post(url+"correction/", {"coach":"bad"}).status_code, 404)
        d = dict(coach="New trainer", number="123", org=self.other.pk)
        path = self.c.post(url+"correction/",d).url
        self.c.post(url+"correction/",d)
        self.assertEqual(Case.objects.count(),1)
        self.assertEqual(profile(self.a).coach,"Coach 1")
        page = self.super.get(path)
        self.assertContains(page,"Coach 1")
        self.assertContains(page,"New trainer")
        self.assertEqual(self.super.post(path,dict(decision="approved")).status_code,302)
        self.a.refresh_from_db()
        self.assertEqual(self.a.org,self.org)
        self.assertEqual(profile(self.a).coach,"New trainer")
        self.assertTrue(Event.objects.filter(action="case approved").exists())
        self.assertContains(self.c.get("/"),path)

    def test_single_selection_and_finance_lock(self):
        path = "/do/multi/0/"
        data = dict(pick="create", athletes=[self.a.pk])
        url = self.c.post(path,data).url
        b = self.a.item_set.get().batch
        self.assertFalse(hasattr(b,"selection"))
        self.assertEqual(self.c.post(path,data).url,url)
        self.assertEqual(self.a.item_set.count(),1)
        self.assertEqual(self.c.post(url,dict(date=today, amount=b.total,
            reference="000555", file=photo())).status_code,302)
        payment = b.payment_set.get()
        call(self.fin,"verify",payment,checked=True,received=b.total)
        cancel = f"/renewals/{b.pk}/cancel/"
        self.assertEqual(self.c.post(cancel,dict(lines=[b.item_set.get().pk],
            all="yes",no_transfer="yes")).status_code,403)
        self.assertNotContains(self.c.get("/?view=requests"),cancel)
        self.assertEqual(b.payment_set.get().status,"verified")

    def test_club_cancel(self):
        path="/do/multi/0/"
        data=dict(pick="create",athletes=[self.a.pk,self.b.pk])
        self.c.post(path,data)
        b=Selection.objects.get().batch
        url=f"/renewals/{b.pk}/cancel/"
        self.assertContains(self.c.get("/?view=requests"),url)
        ids=list(b.item_set.values_list("pk",flat=True))
        d=dict(lines=ids,remove=[b.item_set.get(athlete=self.a).pk])
        self.assertEqual(self.c.post(url,d).status_code,403)
        d["no_transfer"]="yes"
        self.assertEqual(self.xc.post(url,d).status_code,404)
        self.assertEqual(self.c.post(url,d).status_code,302)
        b.refresh_from_db()
        self.assertEqual(b.total,Decimal("73.25"))
        self.assertEqual(b.item_set.count(),1)
        self.assertEqual(self.c.post(url,d).status_code,403)
        self.assertEqual(self.c.post(url,dict(lines=[b.item_set.get().pk],all="yes",no_transfer="yes")).status_code,302)
        self.assertFalse(Batch.objects.filter(pk=b.pk).exists())
        self.assertEqual(Item._base_manager.filter(batch=b,cancelled_at__isnull=False).count(),2)
        self.assertTrue(Event.objects.filter(action="cancel renewal").exists())
        self.assertContains(self.c.get("/?view=requests&q="+b.ref),"تم الإلغاء")
        self.assertEqual(self.c.post(path,data).status_code,302)
        self.assertEqual(self.a.item_set.count(),1)
        self.assertEqual(self.b.item_set.count(),1)

    def test_club_home(self):
        page=self.c.get("/")
        self.assertEqual(page.context["total_players"],4)
        Notice.objects.create(user=self.club, body="test")
        self.assertEqual(self.c.get("/").context["unread"],1)
        self.c.post("/?view=notices",dict(read="yes"))
        self.assertEqual(self.c.get("/").context["unread"],0)
        self.assertEqual(page.context["renewed_count"],1)
        self.assertEqual(page.context["remaining"],3)
        self.assertEqual(page.context["action_count"],1)
        self.assertEqual(len(page.context["navigation"]),8)
        self.assertNotContains(page,"/do/upload/")
        self.assertNotContains(page,"/exclude/")
        self.assertContains(self.c.get("/?view=payments"),"بانتظار السداد")
        self.assertEqual(self.c.get("/roster/").status_code,200)

    def test_direct_insta(self):
        path = "/do/renew/0/"
        data = dict(athlete=self.a.pk, total=1)
        response = self.c.post(path, data)
        b = self.a.item_set.get(season=self.s).batch
        self.assertTrue(b.submitted)
        self.assertEqual(b.total, Decimal("73.25"))
        url = f"/do/payment/{b.pk}/"
        self.assertEqual(response.url, url)
        self.assertEqual(self.c.post(path, data).url, url)
        self.assertEqual(self.xc.get(url).status_code, 403)
        page = self.c.get(url)
        self.assertContains(page, "Test beneficiary")
        self.assertContains(page, "عدد اللاعبين")
        self.assertNotContains(page, "{%")
        self.assertContains(page, "data-copy")
        self.assertNotContains(page, 'name="method"')
        self.assertNotContains(page, 'name="bank"')
        fields = dict(date=today, reference="000921", method="Deposit", bank=999)
        for amount, proof in [(1, photo()), (b.total, pdf())]:
            self.c.post(url, dict(fields, amount=amount, file=proof))
            self.assertFalse(b.payment_set.exists())
        self.assertEqual(self.c.post(url, dict(fields, amount=b.total, file=photo())).status_code, 302)
        p = b.payment_set.get()
        self.assertEqual(self.c.post(f"/renewals/{b.pk}/cancel/", dict(
            lines=[b.item_set.get().pk], all="yes", no_transfer="yes")).status_code,403)
        self.assertEqual((p.bank, p.method, p.status), (self.bank, "InstaPay", "pending"))
        self.assertEqual(self.c.post(path, data).status_code, 403)
        self.assertEqual(self.a.item_set.filter(season=self.s).count(), 1)
        other = self.wait.item_set.get().batch
        self.c.post(f"/do/payment/{other.pk}/", dict(fields, amount=other.total, file=photo()))
        self.assertFalse(other.payment_set.exists())

    def test_resume_existing_renewal(self):
        item = Item.objects.get(pk=call(self.c, "renew", athlete=self.a.pk))
        path = f"/do/submit/{item.batch_id}/"
        url = f"/do/payment/{item.batch_id}/"
        self.assertContains(self.c.get("/?view=requests"), path)
        self.assertEqual(self.c.post(path).url, url)
        self.assertEqual(self.c.post(path).url, url)
        self.assertContains(self.c.get("/do/multi/0/"), url)
        self.s.renew = False
        self.s.save()
        self.assertEqual(self.c.post("/do/renew/0/", dict(athlete=self.b.pk)).status_code, 403)

    def test_direct_free(self):
        self.old.owner = self.free
        self.old.save()
        c = client(self.free)
        path = "/do/renew/0/"
        self.assertEqual(c.post(path, dict(athlete=self.a.pk)).status_code, 403)
        response = c.post(path)
        b = self.old.item_set.get(season=self.s).batch
        self.assertEqual(response.url, f"/do/payment/{b.pk}/")
        self.assertEqual(c.post(path).url, response.url)
        self.assertEqual(b.total, 45)

    def test_direct_bulk(self):
        data = dict(pick="create", athletes=[self.a.pk, self.b.pk])
        path = "/do/multi/0/"
        response = self.c.post(path, data)
        b = Selection.objects.get().batch
        self.assertTrue(b.submitted)
        self.assertEqual(response.url, f"/do/payment/{b.pk}/")
        self.assertEqual(self.c.post(path, data).url, response.url)
        self.assertEqual(Selection.objects.count(), 1)
        page = self.c.get(response.url)
        self.assertContains(page, "146.50")
        self.assertNotContains(page, 'name="confirm"')
        self.assertEqual(self.c.post(response.url, dict(
            confirmed_items=list(b.item_set.values_list("pk", flat=True)),
            amount=b.total, date=today, reference="000922", file=photo()
        )).status_code, 302)
        self.assertEqual(b.payment_set.get().status, "pending")

    def test_individual(self):
        url = "/do/renew/0/?athlete=" + str(self.a.pk)
        self.assertEqual(self.c.get(url).url, "/do/multi/0/")
        self.assertNotContains(self.xc.get(url, follow=True), self.a.name)
        self.assertEqual(
            self.xc.post("/do/renew/0/", dict(athlete=self.a.pk)).status_code, 403
        )
        item = Item.objects.get(
            pk=call(
                self.c, "renew", athlete=self.a.pk, coach="not allowed", stage="wrong"
            )
        )
        self.assertEqual(item.coach, "Coach 1")
        self.assertEqual(item.stage, "جامعي")
        call(self.c, "renew", None, 403, athlete=self.a.pk)

    def test_batch_selection(self):
        for j in range(10, 31):
            self.historical(j, self.org)
        path = "/do/multi/0/"
        res = self.c.get(path)
        self.assertContains(res, "Runner 01")
        self.assertNotContains(res, self.x.name)
        self.assertContains(self.c.get(path + "?q=001"), "Runner 01")
        self.assertNotContains(self.c.get(path + "?gender=F"), "Runner 01")
        self.assertNotContains(self.c.get(path + "?status=eligible"), self.wait.name)
        self.assertEqual(
            self.c.post(path, dict(pick="create", athletes=[self.x.pk])).status_code,
            403,
        )
        self.c.post(path, dict(pick="save", athletes=[self.a.pk]))
        res = self.c.get(path + "?page=2")
        self.assertEqual(res.context["count"], 1)
        self.assertEqual(self.c.get(path + "?q=Runner").context["count"], 1)
        self.c.post(path, dict(pick="all"))
        self.assertEqual(self.c.get(path).context["count"], 23)
        self.c.post(path, dict(pick="clear"))
        self.assertEqual(self.c.get(path).context["count"], 0)
        self.assertEqual(
            self.c.post(
                path, dict(pick="create", athletes=[self.a.pk, self.b.pk])
            ).status_code,
            302,
        )
        self.assertEqual(Selection.objects.get().batch.total, Decimal("146.50"))

    def approve_items(self, b, actor=None):
        reviewer = actor or self.staff
        for item in b.item_set.all():
            sync_documents(item, True)
            for doc in item.document_set.all():
                if not doc.file_id:
                    call(self.c, "upload", doc, file=pdf())
                call(reviewer, "document", doc, status="accepted")
            call(reviewer, "review", item, checked=True, guardian=item.guardian)

    def test_full_batch(self):
        before = list(Athlete.objects.order_by("pk").values())
        for wrong in [self.x, self.wait, self.already]:
            call(self.c, "multi", None, 400, athletes=[self.a.pk, wrong.pk])
        self.assertFalse(Selection.objects.exists())
        b = Batch.objects.get(
            pk=call(
                self.c,
                "multi",
                athletes=[self.a.pk, self.b.pk],
                fee="1",
                coach="wrong",
                stage="wrong",
                org=self.other.pk,
            )
        )
        self.assertEqual(b.total, Decimal("146.50"))
        first = b.item_set.get(athlete=self.a)
        second = b.item_set.get(athlete=self.b)
        self.assertEqual(
            (first.coach, first.stage, second.coach, second.stage),
            ("Coach 1", "جامعي", "Coach 2", "خريج"),
        )
        self.assertEqual(first.document_set.count(), 2)
        self.assertEqual(second.document_set.count(), 1)
        for doc in Document.objects.filter(item__batch=b):
            call(self.c, "upload", doc, file=pdf())
        call(self.c, "submit", b, 400, total=1)
        call(self.c, "submit", b, total=b.total)
        doc = first.document_set.first()
        call(self.staff, "document", doc, 400, status="correction", reason="")
        call(self.staff, "document", doc, status="correction", reason="Rescan")
        self.assertTrue(
            Notice.objects.filter(user=self.club, body__contains="Rescan").exists()
        )
        call(self.c, "upload", doc, file=pdf())
        page = self.staff.get(f"/review/{first.pk}/")
        self.assertNotContains(page, "ج.م")
        page = self.fin.get(f"/review/{first.pk}/")
        self.assertContains(page, "146.50 ج.م")
        self.assertContains(page, "73.25 ج.م")
        self.assertContains(page, "طلب مستند مصحح")
        self.approve_items(b)
        self.assertContains(self.c.get(f"/do/payment/{b.pk}/"), "146.50")
        p = Payment.objects.get(
            pk=call(
                self.c,
                "payment",
                b,
                method="InstaPay",
                bank=self.bank.pk,
                date=today,
                amount=b.total,
                reference="0012",
                confirm=True,
                confirmed_items=[first.pk, second.pk],
                file=photo(),
            )
        )
        self.assertEqual(self.xc.get(f"/file/{p.proof_id}/").status_code, 403)
        call(self.fin, "verify", p, checked=True, received=b.total)
        call(self.fin, "receipt", p, file=pdf())
        for i in (first, second):
            call(self.staff, "finalize", i, checked=True)
        self.assertEqual(before, list(Athlete.objects.order_by("pk").values()))
        self.assertEqual(
            Event.objects.filter(action="finalize", actor=self.sec).count(), 2
        )
        self.assertEqual(
            Event.objects.filter(action="verify", actor=self.finance).count(), 1
        )
        self.assertContains(self.c.get("/?view=requests"), "146.50")

    def test_language_and_permissions(self):
        for path in ("/do/new/0/", "/do/multi/0/"):
            res = self.c.get(path)
            for name in ("consent", "school", "identity"):
                self.assertNotContains(res, f'name="{name}"')
        self.assertContains(self.c.get("/do/new/0/"), "دراسات عليا")
        self.assertContains(self.c.get("/"), "تجديد القيد")
        self.c.cookies["django_language"] = "en"
        self.assertContains(self.c.get("/"), "Renew registration")
        self.assertNotContains(self.c.get("/"), "التجديد الجماعي")
        self.assertNotContains(self.fin.get("/"), "سجل اللاعبين")
        self.assertEqual(self.fin.get("/roster/").status_code, 200)
        self.assertEqual(self.fin.get("/?view=applications").status_code, 403)
        self.assertEqual(self.staff.get("/?view=payments").status_code, 403)
        for role in ["Reporting", "Cards"]:
            user = User.objects.create(username=role, is_staff=True)
            user.groups.add(Group.objects.get(name=role))
            self.assertEqual(client(user).get("/").status_code, 200)
        csrf = Client(HTTP_HOST="localhost:8000", enforce_csrf_checks=True)
        self.assertEqual(csrf.post("/club/", {}).status_code, 403)
        self.assertEqual(self.c.get("/", HTTP_HOST="127.0.0.1:8001").status_code, 200)
        self.assertNotIn("_auth_user_id", self.c.session)

    def test_completed_free_renewal(self):
        self.old.owner = self.free
        self.old.save()
        c = client(self.free)
        i = Item.objects.get(pk=call(c, "renew"))
        b = i.batch
        for doc in i.document_set.all():
            call(c, "upload", doc, file=pdf())
        call(c, "submit", b, total=45)
        self.assertEqual(c.get(f"/do/payment/{b.pk}/").status_code, 200)
        self.approve_items(b, self.fin)
        self.assertContains(c.get(f"/do/payment/{b.pk}/"), "سداد الرسوم")
        p = Payment.objects.get(
            pk=call(
                c,
                "payment",
                b,
                method="Deposit",
                amount=45,
                date=today,
                bank=self.bank.pk,
                reference="002",
                file=photo(),
            )
        )
        call(self.fin, "verify", p, checked=True, received=45)
        call(self.fin, "receipt", p, file=pdf())
        p.refresh_from_db()
        call(self.staff, "finalize", i, checked=True)
        call(self.staff, "issue", i, file=pdf())
        call(self.super, "deliver", i, receiver="Test", confirmation="ok")
        res = c.get("/")
        self.assertContains(res, "معتمد لهذا الموسم")
        self.assertContains(res, "تم التسليم")
        self.assertContains(res, "10434")
        self.assertEqual(
            set(self.old.identifier_set.values_list("value", flat=True)),
            {"004", "10434"},
        )
        self.assertNotContains(res, "/do/renew/")
        self.assertNotContains(res, "/do/new/")
        for key in [i.card.file_id, p.receipt_id]:
            self.assertContains(res, f"/file/{key}/")
            self.assertEqual(c.get(f"/file/{key}/").status_code, 200)
            self.assertEqual(self.xc.get(f"/file/{key}/").status_code, 403)

    def test_reuse_and_missing_rules(self):
        previous = Season.objects.create(
            name="Previous",
            start=today,
            end=today,
            free_new=1,
            free_renew=1,
            club_new=1,
            club_renew=1,
            guardian_under=18,
        )
        batch = Batch.objects.create(
            season=previous,
            org=self.org,
            user=self.club,
            total=1,
            submitted=timezone.now(),
        )
        item = Item.objects.create(
            batch=batch,
            season=previous,
            athlete=self.a,
            stage="جامعي",
            coach="Alex",
            fee=1,
            approved=timezone.now(),
            guardian=False,
        )
        policy = Policy.objects.get(applies="identity")
        old = Document.objects.create(
            item=item, label=policy.name, status="accepted", file=store(pdf())
        )
        Requirement.objects.create(policy=policy, reuse_days=30)
        i = Item.objects.get(pk=call(self.c, "renew", athlete=self.a.pk))
        self.assertEqual(i.document_set.get(label=policy.name).file_id, old.file_id)
        self.assertEqual(i.document_set.get(label=policy.name).status, "pending")
        self.assertEqual(self.xc.get(f"/do/upload/{old.pk}/").status_code, 403)
        i.document_set.exclude(label=policy.name).delete()
        self.assertFalse(documents_ready(i, True))
        call(self.c, "submit", i.batch, total=i.fee)

    def test_pending_without_access(self):
        v = self.apply()
        self.assertEqual(self.guest.get("/do/multi/0/").status_code, 403)
        self.assertEqual(self.guest.get("/reports/").status_code, 403)
        self.assertEqual(self.guest.get(f"/file/{v.authority_id}/").status_code, 403)
        self.assertEqual(self.guest.post("/api/v1/new/0/", {}).status_code, 403)
        self.assertEqual(
            self.xc.get(
                f"/do/payment/{self.wait.item_set.get().batch_id}/"
            ).status_code,
            403,
        )
        self.assertEqual(self.xc.get(f"/do/transfer/{self.a.pk}/").status_code, 403)
        self.assertEqual(
            self.xc.get(f"/do/handover/{self.wait.item_set.get().pk}/").status_code, 403
        )

    def test_verified_reference_and_window(self):
        Payment.objects.create(
            batch=self.wait.item_set.get().batch,
            bank=self.bank,
            method="Deposit",
            reference="0007",
            amount=self.wait.item_set.get().fee,
            status="verified",
            proof=store(pdf()),
            date=today,
            verifier=self.finance,
        )
        call(
            self.c,
            "payment",
            self.already.item_set.get().batch,
            403,
            bank=self.bank.pk,
            method="Deposit",
            reference="0007",
            amount=self.already.item_set.get().fee,
            date=today,
            file=photo(),
        )
        self.s.renew = False
        self.s.save()
        self.assertNotContains(self.c.get("/"), "/do/multi/")
        self.assertContains(self.c.get("/"), "/do/new/")
        call(self.c, "multi", None, 403, athletes=[self.a.pk])
        call(self.c, "renew", None, 403, athlete=self.a.pk)

    def test_profiles_permissions_and_navigation(self):
        url = f"/organizations/{self.org.pk}/"
        self.assertContains(self.super.get("/?view=clubs"), url)
        for (
            tab
        ) in "info athletes requests payments receipts cards moves admins history".split():
            page = self.super.get(url + "?tab=" + tab)
            self.assertContains(page, 'href="/?view=clubs" aria-current="page"')
            self.assertEqual(
                [n for _, n in page.context["stats"]],
                [4, 1, 3, 0, 0, 0] if tab == "info" else [],
            )
        self.assertEqual(self.c.get(url).status_code, 403)
        self.assertEqual(self.fin.get(url + "?tab=admins").status_code, 403)
        self.assertEqual(self.staff.get(url + "?tab=payments").status_code, 403)
        detail = f"/athletes/{self.a.pk}/"
        for c in (self.c, self.staff):
            for _ in range(2):
                self.assertContains(
                    c.get(detail), 'href="/roster/" aria-current="page"'
                )
        self.assertEqual(self.xc.get(detail).status_code, 404)
        self.assertEqual(self.fin.get(detail).status_code, 200)
        self.assertContains(self.c.get("/roster/?renewal=eligible"), detail)
        self.assertNotContains(self.c.get("/roster/?renewal=pending"), detail)
        self.assertContains(
            self.c.get("/do/multi/0/"), 'href="/do/multi/0/" aria-current="page"'
        )
        self.assertContains(
            self.c.get("/?view=payments"), 'href="/?view=payments" aria-current="page"'
        )
        self.assertEqual(self.c.delete(detail).status_code, 405)
        self.assertEqual(
            self.super.get(
                f"/control/registry/athlete/{self.a.pk}/delete/"
            ).status_code,
            404,
        )

    def legacy_exclusion(self, athlete):
        from .storage import store
        row = Case.objects.create(category="exclude", athlete=athlete, organization=self.org,
                                  requester=self.club, reason="other", notes="test", evidence=store(pdf()))
        return f"/cases/{row.pk}/"

    def test_exclusion_decisions(self):
        from .models import Case, ExclusionRule

        url = f"/athletes/{self.a.pk}/exclude/"
        d = dict(reason="other", notes="test")
        self.assertEqual(self.xc.post(url, d).status_code, 403)
        ExclusionRule.objects.create(reason="other", evidence_required=True)
        self.c.post(url, d)
        self.assertFalse(Case.objects.exists())
        path = self.legacy_exclusion(self.a)
        case = Case.objects.get()
        self.assertEqual(self.fin.get(path).status_code, 404)
        call(self.c, "renew", None, 403, athlete=self.a.pk)
        self.assertEqual(self.xc.get(path).status_code, 404)
        self.assertEqual(self.xc.get(f"/file/{case.evidence_id}/").status_code, 403)
        self.assertEqual(self.super.get(f"/file/{case.evidence_id}/").status_code, 200)
        self.assertEqual(self.staff.get(path).status_code, 404)
        self.assertEqual(
            self.c.post(path, dict(decision="approved", effective=today)).status_code,
            404,
        )
        self.super.post(path, dict(decision="declined"))
        self.assertEqual(Case.objects.get().status, "pending")
        self.super.post(path, dict(decision="more", reason="explain"))
        self.assertEqual(Case.objects.get().status, "more")
        self.c.post(path, dict(decision="reply", reason="clarification"))
        self.super.post(path, dict(decision="declined", reason="wrong"))
        self.assertEqual(Case.objects.get().status, "declined")
        self.a.refresh_from_db()
        self.assertEqual(self.a.org, self.org)
        path = self.legacy_exclusion(self.a)
        self.assertEqual(
            self.super.post(
                path, dict(decision="approved", effective=today)
            ).status_code,
            302,
        )
        self.a.refresh_from_db()
        self.assertEqual(
            (self.a.org, self.a.identifier_set.get().value, self.a.state),
            (None, "001", "active"),
        )
        self.assertFalse(roster(self.club).filter(pk=self.a.pk).exists())
        self.assertTrue(
            Event.objects.filter(action="case approved", actor=self.admin).exists()
        )

    def test_exclusion_pending(self):
        path = self.legacy_exclusion(self.wait)
        for _ in range(2):
            self.assertEqual(
                self.super.post(
                    path, dict(decision="approved", effective=today)
                ).status_code,
                200,
            )
            self.fin.post(path, dict(decision="finance", reason="test"))
        self.wait.refresh_from_db()
        self.assertEqual(self.wait.org, self.org)

    def test_template_and_ages(self):
        from .workflow import FORM, BIRTH, ID_CARD, GUARDIAN, rules, education_warning
        from .models import Requirement

        self.assertContains(self.c.get("/do/new/0/"), "لم يتم إعداد")
        p = Policy.objects.get(name=FORM)
        call(self.staff, "template", p, 403, file=pdf())
        call(self.super, "template", p, file=pdf())
        p.refresh_from_db()
        url = f"/file/{p.template_id}/"
        self.assertContains(self.c.get("/do/new/0/"), url)
        self.assertEqual(self.c.get(url)["Content-Type"], "application/pdf")
        self.assertEqual(self.guest.get(url).status_code, 403)
        call(self.super, "template", p, file=pdf())
        self.assertEqual(self.c.get(url).status_code, 403)
        data = dict(
            name="اختبار وهمي لاعب محلي",
            coach="C",
            stage="خريج",
            phone="1",
            governorate="القاهرة",
        )
        for raw, minor in [("30001010000910", False), ("31801010000910", True)]:
            i = Item.objects.get(pk=call(self.c, "new", national=raw, **data))
            self.assertTrue({FORM, PHOTO} <= set(rules(i)))
            self.assertEqual(BIRTH in rules(i), minor)
            self.assertEqual(GUARDIAN in rules(i), minor)
            self.assertEqual(ID_CARD in rules(i), not minor)
            call(self.c, "submit", i.batch, total=i.fee)
        Option.objects.filter(category="stage", name=i.stage).update(suggested_min=20)
        self.assertTrue(education_warning(i.athlete, i.stage))
        Requirement.objects.update_or_create(
            policy=Policy.objects.get(name=ID_CARD),
            defaults=dict(audience="minor", kind="new", maximum_age=17),
        )
        self.assertIn(ID_CARD, rules(i))
        Requirement.objects.create(policy=p, kind="both")
        self.assertIn(FORM, rules(self.wait.item_set.get()))
        Requirement.objects.create(policy=Policy.objects.get(name=PHOTO), kind="renew")
        self.assertNotContains(self.c.get("/do/new/0/"), 'name="photo"')

    def test_reference_and_templates(self):
        b = self.wait.item_set.get().batch
        self.assertRegex(b.ref, r"^EAF-REQ-\d{4}-\d{5,}$")
        self.assertContains(self.c.get("/"), b.ref)
        self.assertNotContains(self.c.get("/"), str(b.pk) + " ·")
        b.ref = "modified"
        self.assertRaises(ValidationError, b.save)
        batch = Batch.objects.get(
            pk=call(self.c, "multi", athletes=[self.a.pk, self.b.pk])
        )
        self.assertTrue(batch.ref.startswith("EAF-BATCH-"))
        self.assertNotContains(self.super.get("/"), "/do/template/")
        self.assertEqual(self.staff.get("/settings/templates/").status_code, 403)
        page = self.super.get("/settings/templates/")
        self.assertContains(page, "/do/template/", count=1)
        p = Policy.objects.get(name=PHOTO)
        call(self.super, "template", p, 403, file=pdf())
        self.assertEqual(self.super.get(f"/do/template/{p.pk}/").status_code, 403)

    def test_operations_separation(self):
        i = self.wait.item_set.get()
        b = i.batch
        url = f"/review/{i.pk}/"
        self.assertContains(self.staff.get("/?view=review"), url)
        self.assertEqual(self.fin.get(url).status_code, 200)
        self.assertEqual(self.fin.get("/?view=review").status_code, 200)
        self.assertNotContains(self.super.get(url), "/do/verify/")
        self.assertNotContains(self.super.get(url), "/do/ship/")
        call(self.staff, "ask", i, reason="question")
        call(self.staff, "review", i, 400, checked=True)
        call(self.xc, "answer", i, 403, reason="wrong")
        call(self.c, "answer", i, reason="answer")
        self.approve_items(b)
        p = Payment.objects.create(
            batch=b,
            method="Transfer",
            bank=self.bank,
            reference="000EXACT",
            date=today,
            amount=Decimal(1),
            proof=store(pdf()),
        )
        url = f"/finance/{b.ref}/"
        self.assertContains(self.fin.get("/?view=payments"), url)
        self.assertEqual(self.staff.get(url).status_code, 403)
        self.assertNotContains(self.super.get(url), "/do/correct/")
        self.assertNotContains(self.super.get(url), "/do/verify/")
        call(self.fin, "verify", p, 400, received=b.total, checked=True)
        call(self.fin, "reject", p, reason="bad")
        self.assertNotContains(self.fin.get("/?view=payments"), url)
        self.assertContains(self.fin.get("/?view=payments&status=invalid"), url)
        self.assertContains(
            self.fin.get("/?view=payments&status=unpaid"),
            self.already.item_set.get().batch.ref,
        )

    def test_report_allocations(self):
        i = self.wait.item_set.get()
        b = i.batch
        for k in ["invalid", "verified"]:
            Payment.objects.create(
                batch=b,
                method="Transfer",
                bank=self.bank,
                reference="000EXACT",
                date=today,
                amount=b.total,
                status=k,
                verifier=self.finance,
                proof=store(pdf()),
            )
        card = Card.objects.create(
            item=self.already.item_set.get(), issuer=self.sec, file=store(pdf())
        )
        Delivery.objects.create(
            card=card, actor=self.sec, final=False, receiver="club", confirmation="ok"
        )
        r = self.super.get("/reports/?section=finance")
        self.assertEqual(len(r.context["sections"]), 6)
        self.assertEqual(
            [n for _, n, _ in r.context["metrics"]][:4],
            [Decimal("146.50"), b.total, b.total, 50],
        )
        self.assertEqual(
            [
                n
                for _, n, _ in self.super.get("/reports/?section=cards").context[
                    "metrics"
                ]
            ],
            [1, 1, 0],
        )
        self.assertContains(r, '<option value="Synthetic" selected>')
        self.assertContains(r, 'type="date"')
        self.assertContains(r, 'class="searchable"')
        self.assertEqual(
            self.super.get("/reports/", dict(organization=self.other.name)).context[
                "metrics"
            ][0][1],
            0,
        )
        self.assertEqual(
            self.super.get("/reports/?section=people").context["metrics"][0][1],
            Athlete.objects.filter(identifier__isnull=False).distinct().count(),
        )
        self.assertEqual(self.staff.get("/reports/?xlsx=1").status_code, 403)
        import io, openpyxl

        x = self.super.get("/reports/", dict(xlsx=1, batch=b.ref, section="finance"))
        values = list(openpyxl.load_workbook(io.BytesIO(x.content)).active.values)
        self.assertTrue(any(row[1] == b.ref for row in values))
        self.assertTrue(any(row[1] == 73.25 for row in values))
        self.assertContains(self.super.get("/reports/?print=1"), "print.js")
        self.assertEqual(Event.objects.filter(action="export").count(), 2)

    def test_legacy_correction(self):
        c = client(self.free)
        call(c, "claim", number="004", national="30001010000434", file=pdf())
        claim = Claim.objects.get()
        self.assertContains(self.staff.get("/?view=review"), "Runner 04")
        self.assertNotContains(self.staff.get("/?view=review"), "30001010000434")
        call(self.staff, "link", claim, decision="more", reason="clearer proof")
        call(c, "claim", number="004", national="30001010000434", file=pdf())
        self.assertEqual(Claim.objects.filter(status="pending").count(), 1)

    def test_finance_evidence_return_and_case_refs(self):
        i = self.wait.item_set.get()
        b = i.batch
        p = Payment.objects.create(
            batch=b,
            bank=self.bank,
            reference="000 unused ",
            amount=b.total,
            method="Transfer",
            date=today,
            proof=store(pdf()),
        )
        self.assertContains(self.fin.get(f"/do/verify/{p.pk}/"), b.ref)
        self.assertContains(self.fin.get(f"/finance/{b.ref}/"), "/do/returnproof/")
        call(self.staff, "returnproof", p, 403, reason="no")
        call(self.fin, "returnproof", p, reason="replace")
        p.refresh_from_db()
        self.assertEqual(
            (p.status, p.reference, p.note), ("invalid", "000 unused ", "replace")
        )
        self.assertTrue(
            Event.objects.filter(action="returnproof", actor=self.finance).exists()
        )
        self.legacy_exclusion(self.a)
        from .models import Case

        self.assertTrue(Case.objects.get().ref.startswith("EAF-EX-"))
        t = Transfer.objects.create(
            athlete=self.b, source=self.org, destination=self.other, file=store(pdf())
        )
        self.assertTrue(t.ref.startswith("EAF-TR-"))

    def test_report_scope_and_allocation(self):
        from django.contrib.auth.models import Permission

        self.sec.user_permissions.add(Permission.objects.get(codename="deliver"))
        self.assertEqual(self.staff.get("/roster/").status_code, 403)
        self.staff = client(self.sec)
        self.assertEqual(self.staff.get("/reports/?pdf=1").status_code, 403)
        self.assertEqual(self.staff.get("/reports/?print=1").status_code, 403)
        batch = Batch.objects.get(
            pk=call(self.c, "multi", athletes=[self.a.pk, self.b.pk])
        )
        for d in Document.objects.filter(item__batch=batch):
            call(self.c, "upload", d, file=pdf())
        call(self.c, "submit", batch, total=batch.total)
        p = Payment.objects.create(
            batch=batch,
            bank=self.bank,
            method="Transfer",
            date=today,
            reference="000BATCH",
            amount=batch.total,
            proof=store(pdf()),
        )
        self.approve_items(batch)
        call(self.fin, "verify", p, checked=True, received=batch.total)
        r = self.super.get(
            "/reports/", dict(athlete="001", kind="multi", section="finance")
        )
        self.assertEqual(
            [v for _, v, _ in r.context["metrics"]][:3],
            [Decimal("73.25"), Decimal("73.25"), 0],
        )
        self.assertNotContains(self.staff.get("/reports/"), "000BATCH")
        self.assertContains(
            self.super.get(
                "/reports/",
                dict(reference="000BATCH", employee="cashier", section="finance"),
            ),
            "000BATCH",
        )
        self.assertNotContains(
            self.super.get("/reports/", dict(start=today + datetime.timedelta(days=1))),
            "000BATCH",
        )

    def test_renewal_projection_acceptance(self):
        from .seasonal import forecast, custody
        from .operations import payments

        self.historical(7, self.org)
        self.s.club_renew = Decimal("57.00")
        self.s.save()
        for a, amount, verified in [(self.already, 57, True), (self.wait, 57, False)]:
            i = a.item_set.get()
            i.fee = 57
            i.save()
            b = i.batch
            b.total = 57
            b.save()
            for n in range(2):
                p = Payment.objects.create(
                    batch=b,
                    bank=self.bank,
                    method="Transfer",
                    reference="TEST-" + str(a.number or a.name),
                    date=today,
                    amount=amount,
                    status=("verified" if verified else "pending") if n else "invalid",
                    verifier=self.finance if verified else None,
                    proof=store(pdf()),
                )
            b.refresh_from_db()
            self.assertEqual(payments(b).difference, 0)
            self.assertEqual(
                b.payment_label,
                (
                    "تم اعتماد السداد بالكامل"
                    if verified
                    else "المبلغ مطابق — بانتظار التحقق المالي"
                ),
            )
        result = forecast(self.s, self.org)
        self.assertEqual(
            [
                result[k]
                for k in ("projected", "charged", "paid", "due", "future", "remaining")
            ],
            [285, 114, 57, 57, 171, 228],
        )
        self.assertEqual(
            self.c.get("/roster/?registration=unsubmitted")
            .context["pages"]
            .paginator.count,
            3,
        )
        home = self.super.get("/")
        self.assertEqual(len(home.context["navigation"]), 8)
        self.assertEqual(len(home.context["charts"]), 3)
        self.assertEqual(len(home.context["metrics"]), 10)
        for portal in (self.super, self.c):
            for _, _, url in portal.get("/").context["metrics"]:
                response = portal.get(url)
                self.assertEqual(response.status_code, 200, url)
                if response.context.get("filters"):
                    self.assertTrue(response.context["filters"].is_valid())
        self.assertEqual(
            self.super.get(
                "/reports/", dict(organization=self.org.name, section="finance")
            ).context["metrics"][-1][1],
            228,
        )
        self.assertEqual(
            self.c.get("/roster/?registration=remaining")
            .context["pages"]
            .paginator.count,
            4,
        )
        self.assertEqual(
            self.c.get("/roster/?payment=pending").context["pages"].paginator.count, 1
        )
        self.assertEqual(
            self.c.get("/roster/?payment=paid").context["pages"].paginator.count, 1
        )
        self.assertEqual(
            self.super.get("/roster/?affiliation=free")
            .context["pages"]
            .paginator.count,
            1,
        )
        self.assertContains(self.super.get("/roster/?affiliation=free"), "لاعب حر")
        self.assertContains(self.c.get("/roster/"), "30001010000134")
        self.assertNotContains(
            self.xc.get("/roster/", dict(organization=self.org.pk)), "30001010000134"
        )
        self.assertContains(self.staff.get(f"/review/{i.pk}/"), "30001010000634")
        self.assertNotContains(self.fin.get(f"/finance/{b.ref}/"), "30001010000634")
        p.amount = Decimal("28.50")
        p.save()
        self.assertEqual(
            payments(b).payment_label, "المبلغ المقدم غير مطابق للرسوم المطلوبة"
        )
        call(self.fin, "verify", p, 400, received=57, checked=True)
        approved = self.already.item_set.get()
        call(self.staff, "issue", approved, file=pdf())
        call(self.super, "deliver", approved, receiver="club", confirmation="signed")
        self.assertEqual(custody(approved.card), "delivered")
        call(
            self.c, "handover", approved, 403, receiver="athlete", confirmation="signed"
        )

    def test_session_clocks(self):
        from unittest.mock import patch
        from .sessions import role

        for actor, group in [
            (self.admin, "admin"),
            (self.finance, "finance"),
            (self.sec, "staff"),
            (self.club, "club"),
            (self.free, "athlete"),
        ]:
            self.assertEqual(role(actor), group)
            c = client(actor)
            start = c.session["started"]
            token = c.session["rights"]
            with patch("registry.sessions.now") as clock:
                for elapsed in [1200, 2400, 3600]:
                    clock.return_value = start + elapsed
                    self.assertTrue(c.get("/").wsgi_request.user.is_authenticated)
                clock.return_value = start + 5400
                self.assertEqual(
                    c.post("/session/extend/", {"binding": token}).status_code, 401
                )
                self.assertNotIn("_auth_user_id", c.session)
            c = client(actor)
            start = c.session["started"]
            with patch("registry.sessions.now") as clock:
                for offset in range(1500, 28800, 1500):
                    clock.return_value = start + offset
                    self.assertEqual(
                        c.post(
                            "/session/extend/", {"binding": c.session["rights"]}
                        ).status_code,
                        200,
                    )
                clock.return_value = start + 28800
                self.assertEqual(
                    c.post("/session/extend/", {"binding": token}).status_code, 401
                )
                self.assertNotIn("_auth_user_id", c.session)

    def test_session_settings(self):
        from .models import SessionPolicy
        from .sessions import limits

        uri = "/settings/security/"
        self.assertContains(self.super.get(uri), "إعدادات الأمان")
        self.assertEqual(self.fin.get(uri).status_code, 403)
        self.assertEqual(self.c.get(uri).status_code, 403)
        data = {
            role + field: n
            for role, _ in SessionPolicy._meta.get_field("role").choices
            for field, n in [("idle_minutes", 30), ("lifetime_hours", 8)]
        }
        self.assertEqual(
            self.super.post(uri, {**data, "financeidle_minutes": 31}).status_code, 200
        )
        self.assertFalse(SessionPolicy.objects.exists())
        data.update(financeidle_minutes=6, financelifetime_hours=2)
        self.assertEqual(self.super.post(uri, data).status_code, 302)
        self.assertEqual(limits(self.finance), (360, 7200))
        self.assertEqual(limits(self.club), (1800, 28800))
        self.assertTrue(
            Event.objects.filter(
                actor=self.admin, action="session policy", target="finance"
            ).exists()
        )
        self.sec.groups.clear()
        self.assertEqual(self.staff.get("/roster/").status_code, 403)
        self.assertNotIn("_auth_user_id", self.staff.session)
        self.club.is_active = False
        self.club.save()
        self.assertEqual(self.c.get("/roster/").status_code, 403)

    def test_resume_and_step_up(self):
        import time
        from unittest.mock import patch

        self.club.set_password(self.account["password"])
        self.club.save()
        c = client(self.club)
        token = c.session["rights"]
        old = c.session.session_key
        with patch("registry.sessions.now", return_value=c.session["started"] + 1801):
            self.assertEqual(
                c.post("/session/extend/", dict(binding=token)).status_code, 401
            )
        self.assertEqual(
            c.post(
                "/session/resume/",
                dict(username=self.club.username, password="wrong", binding=token),
            ).status_code,
            403,
        )
        self.assertEqual(
            c.post(
                "/session/resume/",
                dict(
                    username=self.club.username,
                    password=self.account["password"],
                    binding=token,
                ),
            ).status_code,
            200,
        )
        self.assertNotEqual(old, c.session.session_key)
        self.assertEqual(c.get("/roster/").status_code, 200)
        self.assertEqual(c.get("/session/extend/").status_code, 405)
        self.assertEqual(
            c.post("/session/extend/", dict(binding="other")).status_code, 403
        )
        s = self.staff.session
        s["mfa"] = int(time.time()) - 301
        s.save()
        self.assertEqual(
            self.staff.post("/session/extend/", dict(binding=s["rights"])).status_code,
            200,
        )
        self.assertEqual(self.staff.session["mfa"], s["mfa"])
        call(self.staff, "review", self.wait.item_set.get(), 400, checked=True)

    def test_review_values_and_audit(self):
        i = self.wait.item_set.get()
        url = f"/review/{i.pk}/"
        page = self.staff.get(url)
        self.assertNotContains(page, "عرض الرقم لمطابقة الهوية")
        self.assertContains(page, "30001010000634", count=1)
        self.assertEqual(self.xc.get(url).status_code, 403)
        self.assertEqual(self.fin.get(url).status_code, 200)
        self.assertNotContains(page, "/identity/")
        p = Payment.objects.create(
            batch=i.batch,
            method="Transfer",
            bank=self.bank,
            reference="CHECK",
            date=today,
            amount=i.fee,
            proof=store(pdf()),
        )
        self.assertContains(self.fin.get(url), "المبلغ مطابق — بانتظار التحقق المالي")
        self.approve_items(i.batch)
        call(self.staff, "finalize", i, 400, checked=True)
        from .operations import payments

        p.amount = Decimal("28.50")
        p.save()
        self.assertEqual(payments(i.batch).difference, i.fee - p.amount)
        self.assertContains(
            self.fin.get(url), "المبلغ المقدم غير مطابق للرسوم المطلوبة"
        )
        call(self.fin, "verify", p, 400, checked=True, received=i.fee)
        p.amount = i.fee
        p.save()
        call(self.fin, "verify", p, checked=True, received=i.fee)
        self.assertContains(self.fin.get(url), "تم اعتماد السداد بالكامل")
        call(
            self.staff,
            "correct",
            i,
            name="لاعب تجريبي مصري محلي",
            phone="000",
            governorate="القاهرة",
            coach="changed",
            stage="خريج",
            reason="check",
        )
        event = Event.objects.get(action="correct", target=str(i.pk))
        self.assertTrue(event.changes)
        self.assertNotIn("changed", event.detail)
        page = self.staff.get(url)
        self.assertContains(page, "existing")
        self.assertContains(page, "changed")
        self.assertNotContains(page, "تم اعتماد السداد بالكامل")
        self.assertContains(self.fin.get(url), "تم اعتماد السداد بالكامل")

    def test_organization_timeline(self):
        uri = f"/organizations/{self.org.pk}/?tab=history"
        i = self.already.item_set.get()
        page = self.super.get(uri)
        self.assertContains(page, "عرض التفاصيل")
        self.assertContains(page, f"/review/{i.pk}/")
        self.assertContains(page, "كل المواسم")
        self.assertNotContains(page, "Runner 03")
        self.assertEqual(self.staff.get(uri).status_code, 403)
        self.assertEqual(self.xc.get(uri).status_code, 403)
        self.assertEqual(self.super.get(f"/review/{i.pk}/").status_code, 200)
        self.assertEqual(
            len(self.super.get(uri + "&season=all").context["pages"]),
            len(page.context["pages"]),
        )

    def test_session_csrf_and_privileged_reauthentication(self):
        import time

        protected = Client(enforce_csrf_checks=True, HTTP_HOST="127.0.0.1:8001")
        protected.cookies = self.super.cookies.copy()
        s = protected.session
        self.assertEqual(
            protected.post("/session/extend/", dict(binding=s["rights"])).status_code,
            403,
        )
        self.assertEqual(protected.post("/session/resume/", {}).status_code, 403)
        self.assertContains(self.super.get("/control/"), "session-clock")
        s = self.super.session
        s["mfa"] = int(time.time()) - 301
        s.save()
        self.assertContains(
            self.super.get("/control/"), "data-step-up", status_code=403
        )
        self.assertTrue(self.super.get("/").wsgi_request.user.is_authenticated)
        self.assertEqual(
            self.super.post(
                "/session/resume/",
                dict(
                    binding=s["rights"], username=self.admin.username, password="wrong"
                ),
            ).status_code,
            403,
        )

    def test_split_and_recombine_eligible_payments(self):
        b = Batch.objects.get(pk=call(self.c, "multi", athletes=[self.a.pk, self.b.pk]))
        first, second = list(b.item_set.order_by("pk"))
        for doc in Document.objects.filter(item__batch=b):
            call(self.c, "upload", doc, file=pdf())
        call(self.c, "submit", b, total=b.total)
        for doc in first.document_set.all():
            call(self.staff, "document", doc, status="accepted")
        url = "/review/bulk/"
        data = dict(items=[first.pk, second.pk], checked=True)
        self.assertEqual(self.c.post(url, data).status_code, 403)
        self.staff.post(url, data)
        self.assertFalse(b.item_set.filter(status="reviewed").exists())
        call(self.staff, "review", first, checked=True)
        self.assertContains(self.c.get("/?view=payments"), "استكمال السداد")
        self.assertEqual(self.c.get(f"/do/payment/{b.pk}/").status_code, 200)
        path = "/payments/select/"
        self.assertEqual(self.xc.post(path, data).status_code, 403)
        res = self.c.post(path, data)
        self.assertEqual(res.status_code, 302)
        result = self.c.post(path, dict(items=[first.pk]))
        first.refresh_from_db()
        self.assertEqual(result.url, f"/do/payment/{first.batch_id}/")
        self.assertEqual(first.batch.total, first.fee)
        self.assertEqual(self.c.get(result.url).status_code, 200)
        self.assertEqual(b.item_set.count(), 1)
        self.assertEqual(second.athlete.org, self.org)
        for doc in second.document_set.all():
            call(self.fin, "document", doc, status="accepted")
        self.fin.post(url, dict(items=[second.pk], checked=True))
        res = self.c.post(path, data)
        self.assertEqual(res.status_code, 302)
        self.assertEqual(self.c.get(result.url).status_code, 403)
        first.refresh_from_db()
        self.assertEqual(first.batch.item_set.count(), 2)
        self.assertEqual(first.batch.total, Decimal("146.50"))
        params = dict(
            reference="00001",
            amount="146.50",
            method="Transfer",
            date=today,
            bank=self.bank.pk,
        )
        call(self.c, "payment", first.batch, 400, file=photo(), **params)
        p = Payment.objects.get(
            pk=call(
                self.c,
                "payment",
                first.batch,
                confirm=True,
                confirmed_items=data["items"],
                file=photo(),
                **params,
            )
        )
        call(self.fin, "verify", p, checked=True, received=p.amount)
        self.assertEqual(self.c.post(path, data).status_code, 403)
        call(self.fin, "verify", p, 400, checked=True, received=p.amount)
        self.assertTrue(Payment.objects.get().verified_at)
        from .seasonal import forecast

        self.assertEqual(forecast(self.s, self.org)["charged"], Decimal("293.00"))

    def test_evidence_gate_and_office_boundary(self):
        i = self.wait.item_set.get()
        b = i.batch
        url = f"/do/payment/{b.pk}/"
        self.assertEqual(self.c.get(url).status_code, 200)
        self.approve_items(b, self.fin)
        self.assertContains(self.c.get(url), "الرقم المرجعي للمعاملة")
        fields = dict(amount=b.total, bank=self.bank.pk, method="Transfer", date=today)
        call(self.c, "payment", b, 400, file=photo(), **fields)
        call(self.c, "payment", b, 400, reference="0008", **fields)
        from django.core.files.uploadedfile import SimpleUploadedFile

        call(
            self.c,
            "payment",
            b,
            400,
            reference="0008",
            file=SimpleUploadedFile("x.pdf", b"not a valid pdf"),
            **fields,
        )
        i.refresh_from_db()
        before = i.coach
        i.coach = "Edited"
        i.save()
        self.assertEqual(self.c.get(url).status_code, 200)
        i.coach = before
        i.save()
        p = Payment.objects.get(
            pk=call(self.c, "payment", b, reference=" 0008 ", file=photo(), **fields)
        )
        self.assertEqual(p.reference, " 0008 ")
        self.assertEqual(p.reference_key, "0008")
        Payment.objects.filter(pk=p.pk).update(reference_key=None)
        from .clearance import reference_conflict

        self.assertTrue(reference_conflict("0008"))
        self.assertFalse(reference_conflict("0008", p.pk))
        call(self.staff, "verify", p, 403, checked=True, received=b.total)
        call(self.fin, "verify", p, checked=True, received=b.total)
        call(self.fin, "receipt", p, file=pdf())
        p.refresh_from_db()
        for path in [
            f"/file/{p.proof_id}/",
            f"/file/{p.receipt_id}/",
            f"/finance/{b.ref}/",
            "/?view=payments",
            "/?view=transactions",
            "/?view=receipts",
            "/?view=audit",
            "/reports/?section=finance",
            "/reports/?reference=0008",
            "/reports/?xlsx=1",
            "/roster/?payment=paid",
        ]:
            self.assertEqual(self.staff.get(path).status_code, 403, path)
        for path in [
            "/",
            "/?view=all",
            "/reports/",
            "/reports/?section=history",
            "/reports/?section=staff",
            "/roster/",
            f"/athletes/{i.athlete_id}/",
            f"/review/{i.pk}/",
            f"/organizations/{self.org.pk}/",
        ]:
            res = self.staff.get(path)
            for token in [
                "ج.م",
                "0008",
                "تم اعتماد السداد",
                "مسدد الرسوم",
                "حالة السداد",
                "الرسوم المحصلة",
            ]:
                self.assertNotContains(res, token)
        self.assertIsNotNone(p.verified_at)
        self.assertEqual(p.reference_key, "0008")
        self.assertEqual(self.fin.get("/control/registry/bank/").status_code, 302)
        self.assertEqual(self.super.get("/control/registry/bank/").status_code, 200)
        call(self.staff, "ask", i, reason="Recheck")
        call(self.staff, "finalize", i, 400, checked=True)
        self.assertEqual(self.c.get(url).status_code, 403)
        self.assertEqual(Payment.objects.get().status, "verified")
