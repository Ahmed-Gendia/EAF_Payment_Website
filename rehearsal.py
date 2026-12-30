"""Isolated synthetic database, concurrent issuance, encrypted snapshot and restore."""

import tempfile, os, time, sqlite3, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from cryptography.fernet import Fernet

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(
            EAF_HOME=tmp, DJANGO_SETTINGS_MODULE="settings", EAF_STAGE="0"
        )
        for args in [["init.py"], ["manage.py", "migrate", "--verbosity", "0"]]:
            subprocess.run([sys.executable, *args], check=True)
        import django

        django.setup()
        from registry.services import (
            Athlete,
            cipher,
            allocate,
            digest,
            transaction,
            timezone,
        )
        from django.db import connections

        encrypted = cipher().encrypt(b"1234")
        start = time.perf_counter()
        for j in range(45):
            Athlete.objects.bulk_create(
                [
                    Athlete(
                        name="Synthetic",
                        identity=encrypted,
                        digest=digest(str(j * 1000 + i)),
                        birth=timezone.localdate(),
                        gender="M",
                    )
                    for i in range(1000)
                ]
            )
        print("45000 inserts", time.perf_counter() - start, flush=True)

        def worker(i):
            try:
                with transaction.atomic():
                    a = Athlete.objects.select_for_update().get(digest=digest(str(i)))
                    return allocate(a)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(6) as pool:
            results = list(pool.map(worker, range(18)))
        assert len(set(results)) == 18
        print("18 concurrent allocations unique", flush=True)
        start = time.perf_counter()
        for i in range(5000):
            Athlete.objects.get(digest=digest(str(i)))
        print("5000 indexed reads", time.perf_counter() - start, flush=True)
        connections.close_all()
        db = Path(tmp) / "registry.sqlite3"
        key = Fernet(Fernet.generate_key())
        snapshot = key.encrypt(db.read_bytes())
        restored = Path(tmp) / "restored.db"
        restored.write_bytes(key.decrypt(snapshot))
        c = sqlite3.connect(restored)
        assert c.execute("pragma integrity_check").fetchone() == ("ok",)
        assert c.execute("select count(*) from registry_athlete").fetchone() == (45000,)
        assert {
            v[0] for v in c.execute("select value from registry_identifier")
        } == set(results)
        c.close()
        print("Restore verified")
