"""Settings can live in $MARLEY_ROOT/settings.env, so a service needs no long command line."""
import os
from pathlib import Path

_file = Path(os.environ.get("MARLEY_ROOT", Path.home() / "marley-state")) / "settings.env"
if _file.is_file():
    for _line in _file.read_text().splitlines():
        if "=" in _line and not _line.startswith("#"):
            os.environ.setdefault(*_line.split("=", 1))

from .cli import main  # noqa: E402  (after the settings are in place)

raise SystemExit(main())
