"""Windows shortcut entry point for this local synthetic installation."""
import os
import sys
import traceback
from pathlib import Path

project = Path(__file__).resolve().parent
home = project.parent.parent / "work"
os.environ.update(EAF_HOME=str(home), EAF_STAGE="0", PYTHONPATH=str(home / "lib"),
                  PYTHONDONTWRITEBYTECODE="1")
sys.dont_write_bytecode = True
sys.path.insert(0, str(home / "lib"))
try:
    import xampp_local
    if "--validate" in sys.argv:
        import django
        django.setup()
        from django.core.management import call_command
        call_command("check")
    else:
        xampp_local.main()
except (Exception, SystemExit):
    traceback.print_exc()
    if len(sys.argv) == 1:
        input("Startup failed. Press Enter to close.")
    raise
