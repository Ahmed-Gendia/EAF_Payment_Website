from pathlib import Path
import secrets, os
from cryptography.fernet import Fernet

home = Path(os.environ["EAF_HOME"])
home.mkdir(mode=0o700, parents=True, exist_ok=True)
for name, data in [
    ("secret", secrets.token_urlsafe(60).encode()),
    ("key", Fernet.generate_key()),
]:
    with (home / name).open("xb") as f:
        f.write(data)
