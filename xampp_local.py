import os, sys, subprocess, time, webbrowser, getpass, datetime
from pathlib import Path
from urllib.request import urlopen
from urllib.error import URLError

root = Path(__file__).resolve().parent
os.chdir(root)
home = Path(os.environ["EAF_HOME"]).resolve()
os.environ["EAF_HOME"] = home.as_posix()
os.environ["DJANGO_SETTINGS_MODULE"] = "settings"
if os.getenv("EAF_STAGE") == "1" or not (home / "registry.sqlite3").exists():
    sys.exit("Use the local development database only. See README.md.")
apache = ["C:/xampp/apache/bin/httpd.exe", "-f", str(root / "xampp.conf")]
subprocess.run(apache + ["-t"], check=True)
urls = ["http://localhost:8000/", "http://127.0.0.1:8001/"]


def setup():
    import django, pyotp

    django.setup()
    from registry.models import User, Season, Bank, cipher, timezone
    from django.contrib.auth.models import Group
    from django.contrib.auth.password_validation import validate_password
    from django.core.exceptions import ValidationError

    for name, role in [("testadmin", None), ("testfinance", "Finance")]:
        if User.objects.filter(username=name).exists():
            continue
        print("Create local synthetic staff account:", name)
        while True:
            password = getpass.getpass("Choose a unique password (12+ characters): ")
            try:
                validate_password(password)
            except ValidationError:
                print("Use a stronger password.")
                continue
            if len(password) >= 12 and password == getpass.getpass("Repeat password: "):
                break
        seed = pyotp.random_base32()
        print(
            "Add",
            name,
            "to your authenticator as a time-based key (6 digits, 30 seconds):",
            seed,
        )
        while not pyotp.TOTP(seed).verify(
            input("Enter the current 6-digit code to confirm: ").strip()
        ):
            print("Check the time and key.")
        u = User.objects.create_user(
            name,
            password=password,
            is_staff=True,
            is_superuser=not role,
            otp=cipher().encrypt(seed.encode()),
            last_step=int(time.time()) // 30,
        )
        if role:
            u.groups.add(Group.objects.get(name=role))
        print("Enrollment saved. Keep your authenticator key private.")
    if (
        not Season.objects.exists()
        and input(
            "Add synthetic season and dummy payment destination for testing? [y/N] "
        ).lower()
        == "y"
    ):
        today = timezone.localdate()
        Season.objects.create(
            name="TEST ONLY",
            active=True,
            start=today,
            end=today + datetime.timedelta(days=90),
            new=True,
            renew=True,
            transfer=True,
            guardian_under=18,
            free_new=90,
            free_renew=60,
            club_new=120,
            club_renew=80,
        )
        Bank.objects.get_or_create(
            account="TEST-ONLY-NO-PAYMENTS", defaults={"name": "Synthetic only"}
        )


def main():
    subprocess.run([sys.executable, "manage.py", "check"], check=True)
    if "--check" not in sys.argv:
        setup()
    children = []
    try:
        for command in [
            [
                sys.executable,
                "manage.py",
                "runserver",
                "127.0.0.1:18000",
                "--noreload",
                "--nostatic",
            ],
            apache + ["-X"],
        ]:
            children.append(subprocess.Popen(command))
        for n in range(30):
            time.sleep(0.4)
            if children[0].poll() is not None:
                raise RuntimeError("Django stopped. Check the Python error above.")
            if children[1].poll() is not None:
                raise RuntimeError(
                    "Apache stopped. Check ports 8000 and 8001 and apache-error.log."
                )
            try:
                for url in urls:
                    with urlopen(url, timeout=4) as response:
                        html = response.read()
                        assert b"csrfmiddlewaretoken" in html and (
                            b'name="otp"' in html
                        ) == ("8001" in url)
                        print(
                            response.status,
                            response.headers.get("Server"),
                            url,
                            flush=True,
                        )
                break
            except URLError as e:
                print(e, flush=True)
                if n > 20:
                    raise
                continue
        else:
            raise RuntimeError("Portal startup timed out")
        if "--check" in sys.argv:
            return
        for url in urls:
            webbrowser.open_new_tab(url)
        print("Synthetic data only. Keep this window open. Press Ctrl+C to stop.")
        while all(p.poll() is None for p in children):
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        for p in reversed(children):
            if p.poll() is None:
                p.terminate()
            p.wait()


if __name__ == "__main__":
    main()
