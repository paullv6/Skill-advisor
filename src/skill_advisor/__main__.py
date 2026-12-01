"""Module entry point for `python3 -m skill_advisor`."""

from __future__ import annotations

import sys

from skill_advisor.cli import main

if __name__ == "__main__":
    sys.exit(main())
