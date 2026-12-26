"""Three small, real failures. They are the only things the web page can start."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

SOURCE = Path(__file__).resolve().parent.parent / "demos"
CHECK = "python3 manage.py report"
STORIES = {
    "thumbnails": {"title": "A photo cache with a damaged history", "command": CHECK},
    "gifts": {"title": "Santa's gift list, which exists nowhere else", "command": CHECK},
    "letters": {"title": "A repository locked by a crashed git", "command": "git commit -qm 'Add letters' && echo Committed."},
}


def prepare(name: str, workshop: Path) -> tuple[str, str]:
    """Break a fresh copy of the project. Returns the command that now fails, and where."""
    if name not in STORIES:
        raise KeyError(name)
    path = workshop / name
    if path.exists():
        shutil.rmtree(path)
    if name == "letters":
        path.mkdir(parents=True)
        env = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null"}
        def git(*a): subprocess.run(["git", *a], cwd=path, check=True, capture_output=True, env=env)
        git("init", "-q")
        git("config", "user.name", "Marley")
        git("config", "user.email", "marley@localhost")
        (path / "letters.txt").write_text("Dear Santa, please bring a telescope.\n")
        git("add", ".")
        (path / ".git" / "index.lock").touch()
    else:
        shutil.copytree(SOURCE / name, path)
        subprocess.run(["python3", "manage.py", "break"], cwd=path, check=True)
    return STORIES[name]["command"], str(path)
