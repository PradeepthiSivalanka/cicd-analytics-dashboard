"""Entry point script to start the CI/CD Pipeline Analytics Dashboard."""

from pathlib import Path
import subprocess
import sys


def main() -> int:
    """Launch the Streamlit dashboard application."""
    project_root = Path(__file__).resolve().parent
    app_file = project_root / "app" / "main.py"

    command = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(app_file),
    ]
    return subprocess.call(command, cwd=str(project_root))


if __name__ == "__main__":
    raise SystemExit(main())
