#!/usr/bin/env python3
"""Set everything up inside the project folder, then run a tool (the TUI by default).

python3 start.py
python3 start.py collector.py "flood" --from 2026-12-01
python3 start.py --install   # only install and download
"""

import hashlib
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
PYTHON = VENV / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def install():
    requirements = ROOT / "requirements.txt"
    marker = VENV / "installed"
    wanted = hashlib.sha256(requirements.read_bytes()).hexdigest()
    if marker.exists() and marker.read_text() == wanted:
        return
    print("First run: installing libraries and downloading models (several GB, this takes a while).")
    if not PYTHON.exists():
        venv.create(VENV, with_pip=True)
    subprocess.run([PYTHON, "-m", "pip", "install", "-q", "-r", requirements], check=True)
    subprocess.run([PYTHON, "-c", "import models; models.download_all()"], cwd=ROOT, check=True)
    marker.write_text(wanted)


def main():
    if sys.version_info < (3, 9):  # noqa: UP036 - a clear message on old Python
        sys.exit("Python 3.9 or newer is required.")
    args = sys.argv[1:]
    try:
        install()
        if args[:1] == ["--install"]:
            return
        if not args or not args[0].endswith(".py"):
            args = [str(ROOT / "tui.py"), *args]
        elif not Path(args[0]).exists():
            args[0] = str(ROOT / args[0])
        sys.exit(subprocess.call([PYTHON, *args]))
    except subprocess.CalledProcessError:
        sys.exit("Installation failed, see above. Run again to finish.")
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
