"""Run with Playwright for Node and Chrome. Uses an isolated SQLite database."""

import tempfile, os, sys, subprocess, threading, secrets
from wsgiref.simple_server import make_server


def run():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(
            EAF_HOME=tmp, EAF_STAGE="0", DJANGO_SETTINGS_MODULE="settings"
        )
        subprocess.run([sys.executable, "init.py"], check=True)
        from wsgi import application
        from django.core.management import call_command
        from django.conf import settings

        call_command("migrate", verbosity=0)
        call_command("collectstatic", verbosity=0, interactive=False)
        from registry.test_portals import PortalTests
        from registry.models import User, Approval, Organization, cipher
        from registry.tests import pdf
        from registry.storage import store
        import pyotp

        PortalTests.setUpTestData()
        from registry.models import Region

        PortalTests.s.delegation_open = True
        PortalTests.s.save()
        fake_region = Region.objects.create(name="منطقة اختبار")
        Organization.objects.create(
            name="Synthetic Directory",
            region=fake_region.name,
            sporting_region=fake_region,
            code="EAF-0997",
            active=False,
        )
        from registry.workflow import sync_documents

        item = PortalTests.wait.item_set.get()
        sync_documents(item, True)
        for doc in item.document_set.all():
            doc.file = store(pdf())
            doc.status = "accepted"
            doc.save()
        bank = PortalTests.bank
        bank.name = "بنك الاختبار"
        bank.account = "TEST-0000"
        bank.beneficiary = "جهة تجريبية فقط"
        bank.save()
        pw = secrets.token_urlsafe()
        seed = pyotp.random_base32()
        pending = User.objects.create_user(
            "pendingclub",
            password=pw,
            first_name="Application",
            is_active=False,
            org=Organization.objects.create(name="Approval test"),
            authority=store(pdf()),
        )
        Approval.objects.create(applicant=pending, organization=pending.org)
        for u in [PortalTests.club, PortalTests.admin]:
            u.set_password(pw)
            if u.is_staff:
                u.otp = cipher().encrypt(seed.encode())
            u.save()
        with make_server("127.0.0.1", 0, application) as server:
            port = server.server_port
            settings.LOCAL_PORTALS = (f"localhost:{port}", f"127.0.0.1:{port}")
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                import time

                remaining = 30 - time.time() % 30
                if remaining < 12:
                    time.sleep(remaining + 0.2)
                subprocess.run(
                    ["node", "browser_test.cjs"],
                    env=dict(
                        os.environ,
                        SYNTHETIC=pw,
                        TEST_PORT=str(port),
                        TEST_CODE=pyotp.TOTP(seed).now(),
                    ),
                    check=True,
                    timeout=80,
                )
            finally:
                server.shutdown()
                from django.db import connections

                connections.close_all()


if __name__ == "__main__":
    run()
