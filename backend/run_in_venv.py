import os
import subprocess
import sys
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parent
REPOSITORY_ROOT = BACKEND_DIR.parent
VENV_PYTHON = (
    BACKEND_DIR / ".venv" / "Scripts" / "python.exe"
    if os.name == "nt"
    else BACKEND_DIR / ".venv" / "bin" / "python"
)


def main() -> None:
    if not VENV_PYTHON.is_file():
        raise SystemExit(
            f"Backend virtual environment not found: {VENV_PYTHON}\n"
            "Create backend/.venv and install backend/requirements.txt before running this command."
        )
    if not sys.argv[1:]:
        raise SystemExit("Pass a Python command to run inside backend/.venv.")

    result = subprocess.run(
        [str(VENV_PYTHON), *sys.argv[1:]],
        cwd=REPOSITORY_ROOT,
        check=False,
    )
    raise SystemExit(result.returncode)


if __name__ == "__main__":
    main()
