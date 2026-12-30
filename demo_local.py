"""Start an isolated local EAF demo, display local credentials or rotate test data."""

import os, sys, subprocess, secrets, json, time, webbrowser, sqlite3
from pathlib import Path
from contextlib import closing

root = Path(__file__).resolve().parent
base = root.parent.parent / "work"
sandbox = base / "eaf-sandbox"
pointer = sandbox / "current"
py = sys.executable


def prepare():
    if (
        os.environ.get("EAF_STAGE", "0") != "0"
        or os.getenv("DJANGO_SETTINGS_MODULE", "demo_settings") != "demo_settings"
    ):
        raise RuntimeError("Demo disabled outside the local training environment.")
    os.chdir(root)
    sandbox.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.environ.update(
        EAF_MODE="isolated-demo",
        DJANGO_SETTINGS_MODULE="demo_settings",
        EAF_STAGE="0",
        PYTHONDONTWRITEBYTECODE="1",
    )
    sys.path.insert(0, str(base / "lib"))
    if (base / "lib").is_dir():
        os.environ["PYTHONPATH"] = str(base / "lib")
    current = pointer.read_text().strip() if pointer.exists() else None
    if current and (not current.isalnum() or len(current) != 16):
        raise RuntimeError("Invalid sandbox marker")
    if "--reset" in sys.argv:
        if (
            input(
                "Stop the demo first. Type RESET-DEMO to start a fresh training database: "
            )
            != "RESET-DEMO"
        ):
            print("Reset cancelled.")
            return None
        current = None
    create = current is None
    home = sandbox / (current or secrets.token_hex(8))
    os.environ["EAF_HOME"] = str(home)
    if create:
        subprocess.run([py, "init.py"], check=True)
        (home / "demo-only").write_text("EAF isolated synthetic training data")
        original = base / "registry.sqlite3"
        if original.is_file():
            with closing(
                sqlite3.connect(original.as_uri() + "?mode=ro", uri=True)
            ) as db:
                values = db.execute(
                    "SELECT free_new,free_renew,club_new,club_renew,guardian_under FROM registry_season WHERE active=1"
                ).fetchone()
                if values:
                    (home / "prices.json").write_text(json.dumps(values))
    if not (home / "demo-only").exists():
        raise RuntimeError("Unknown demo directory")
    if "--access" in sys.argv and not create:
        return home

    def manage(*args):
        subprocess.run([py, "manage.py", *args], check=True)

    manage("migrate", "--noinput", "--verbosity", "0")
    manage("seed_demo_data")
    manage("collectstatic", "--noinput", "--verbosity", "0")
    if create:
        tmp = home / "pointer"
        tmp.write_text(home.name)
        tmp.replace(pointer)
    return home


def main():
    home = prepare()
    if not home or "--prepare" in sys.argv:
        return
    if "--reset" in sys.argv:
        print("New demo ready. Reopen Demo Access to enroll the new credentials.")
        return
    if "--access" in sys.argv:
        from cryptography.fernet import Fernet

        creds = json.loads(
            Fernet((home / "key").read_bytes()).decrypt(
                (home / "access.enc").read_bytes()
            )
        )
        print(
            "LOCAL TEST ONLY. Keep these details private. Add staff keys to your authenticator (TOTP 6 digits, 30s)."
        )
        for name, data in creds.items():
            print("\n", name, "  password:", data["password"])
            if data.get("key"):
                print("  Authenticator setup key:", data["key"])
        input("\nPress Enter to close.")
        return
    children = []
    try:
        from http.client import HTTPConnection

        urls = ["http://localhost:8100/", "http://127.0.0.1:8101/"]
        for port in ("8100", "8101"):
            children.append(
                subprocess.Popen(
                    [
                        py,
                        "manage.py",
                        "runserver",
                        "127.0.0.1:" + port,
                        "--nostatic",
                        "--noreload",
                    ]
                )
            )
        for _ in range(60):
            time.sleep(0.4)
            if any(p.poll() is not None for p in children):
                raise RuntimeError("Check demo ports 8100 and 8101")
            try:
                for port, host in [(8100, "localhost"), (8101, "127.0.0.1")]:
                    with closing(HTTPConnection("127.0.0.1", port, timeout=4)) as conn:
                        conn.request(
                            "GET", "/", headers={"Host": host + ":" + str(port)}
                        )
                        response = conn.getresponse()
                        if b"EAF DEMO" not in response.read():
                            raise RuntimeError(
                                f"Unexpected response on {port}: {response.status}"
                            )
                break
            except PermissionError:
                raise
            except OSError:
                continue
        else:
            raise RuntimeError("Demo failed to start")
        print("Training portals ready", *urls, flush=True)
        if "--check" in sys.argv:
            return
        for url in urls:
            webbrowser.open_new_tab(url)
        print("Ctrl+C to stop.")
        while all(p.poll() is None for p in children):
            time.sleep(1)
    finally:
        for p in children:
            if p.poll() is None:
                p.terminate()
            p.wait()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception:
        import traceback

        traceback.print_exc()
        if len(sys.argv) == 1 and sys.stdin.isatty():
            input("Press Enter to close.")
        sys.exit(1)
