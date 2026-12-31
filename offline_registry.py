"""Windows offline official migration. No HTTP server or demo connection."""

import ctypes as c, sys, os, secrets, json, hashlib
from pathlib import Path
from cryptography.fernet import Fernet


class Data(c.Structure):
    _fields_ = [("size", c.c_uint32), ("data", c.c_void_p)]


def protect(data, undo=False):
    raw = c.create_string_buffer(data)
    src = Data(len(data), c.addressof(raw))
    dest = Data()
    lib = c.windll.crypt32
    fn = lib.CryptUnprotectData if undo else lib.CryptProtectData
    if not fn(c.byref(src), None, None, None, None, 1, c.byref(dest)):
        raise c.WinError()
    try:
        return c.string_at(dest.data, dest.size)
    finally:
        c.windll.kernel32.LocalFree(c.c_void_p(dest.data))


def main():
    if os.environ.get("EAF_STAGE") == "1" or os.environ.get("EAF_MODE"):
        raise SystemExit("Offline only")
    path = Path(sys.argv[1])
    folder = Path(os.environ["EAF_HOME"]) / "official-vault"
    folder.mkdir(exist_ok=True)
    key = folder / "user.dpapi"
    if not key.exists():
        with key.open("xb") as f:
            f.write(protect(Fernet.generate_key()))
    vault = Fernet(protect(key.read_bytes(), True))
    if "--report-password" in sys.argv:
        if not sys.stdout.isatty():
            raise SystemExit("Local interactive console required")
        print(protect((folder / "report.dpapi").read_bytes(), True).decode())
        input("Press Enter to clear")
        os.system("cls")
        return
    if "--review" in sys.argv:
        print(vault.decrypt((folder / "exceptions.enc").read_bytes()).decode())
        return
    from django.conf import settings

    os.environ["DJANGO_SETTINGS_MODULE"] = "settings"
    settings.DATABASES = {
        "default": dict(ENGINE="django.db.backends.sqlite3", NAME=":memory:")
    }
    settings.KEY = (
        vault.decrypt((folder / "keys.enc").read_bytes())
        if (folder / "keys.enc").exists()
        else Fernet.generate_key()
    )
    settings.SECRET_KEY = hashlib.sha256(settings.KEY).hexdigest()
    if not (folder / "keys.enc").exists():
        (folder / "keys.enc").write_bytes(vault.encrypt(settings.KEY))
    import django, sqlite3

    django.setup()
    from django.core.management import call_command
    from django.db import connection
    from registry.official import ingest
    from registry.models import (
        Athlete,
        User,
        Payment,
        Organization,
        HistoricalRegistration,
    )

    connection.ensure_connection()
    db = connection.connection
    current = folder / "official.enc"
    if current.exists():
        db.deserialize(vault.decrypt(current.read_bytes()))
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA temp_store=MEMORY")
    if current.exists() and (User.objects.exists() or Payment.objects.exists()):
        raise RuntimeError("Unclean target")
    if not current.exists():
        call_command("migrate", interactive=False, verbosity=0)

    def snapshot(label):
        payload = vault.encrypt(db.serialize())
        test = sqlite3.connect(":memory:")
        test.deserialize(vault.decrypt(payload))
        assert test.execute("pragma integrity_check").fetchone() == ("ok",)
        assert not test.execute("pragma foreign_key_check").fetchall()
        assert (
            test.execute("select count(*) from registry_athlete").fetchone()[0]
            == Athlete.objects.count()
        )
        test.close()
        dest = folder / label
        tmp = dest.with_suffix(".part")
        tmp.write_bytes(payload)
        tmp.replace(dest)

    snapshot("backup-" + secrets.token_hex(5) + ".enc")
    call_command("migrate", interactive=False, verbosity=0)
    before = Athlete.objects.count()
    dry, issues = ingest(path)
    assert Athlete.objects.count() == before
    print("DRY", dry, flush=True)
    (folder / "exceptions.enc").write_bytes(vault.encrypt(json.dumps(issues).encode()))
    if "--apply" in sys.argv:
        results = ingest(path, True)
        if results != (dry, issues):
            raise RuntimeError("Workbook changed")
        repeated, _ = ingest(path, True)
        if repeated["created"] or repeated["reused"] != dry["created"] + dry["reused"]:
            raise RuntimeError("Repeat failed")
        for org in Organization.objects.filter(sporting_region__isnull=False):
            org.official_count = HistoricalRegistration.objects.filter(
                organization=org, season=2026
            ).count()
            org.save(update_fields=["official_count"])
        snapshot("official.enc")
        print("COMMIT + repeat + restore", repeated)


if __name__ == "__main__":
    main()
