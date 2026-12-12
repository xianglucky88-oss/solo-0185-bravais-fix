"""Allow ``python3 -m bravaisfix.handoff`` to run the demonstration CLI."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
