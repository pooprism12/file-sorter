"""Starts version of mew that fits this computer"""

import subprocess
import sys
from pathlib import Path

from check_system import get_system

MAC_APP = Path("/Applications/mew.app")


def main():
    system = get_system()

    if system == "macOS":
        if not MAC_APP.exists():
            sys.exit("mew isn't installed yet. Run ./build.sh --install first.")
        return subprocess.call(["open", str(MAC_APP)])

    if system == "Unknown":
        sys.exit("mew only runs on macOS, Windows and Linux.")

    try:
        from desktop.app import run
    except ImportError as error:
        sys.exit(f"mew couldn't load PySide6 ({error}).\nThe setup steps are in README.md.")
    return run()


if __name__ == "__main__":
    sys.exit(main())
