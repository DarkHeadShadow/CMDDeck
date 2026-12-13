"""PyInstaller belépési pont: a csomagolt program ugyanazt a CLI-t futtatja,
mint a fejlesztői `python -m cmddeck` (run, backup, restore, version …)."""

import sys

from cmddeck.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
