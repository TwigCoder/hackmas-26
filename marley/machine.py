"""The thing that can go back in time."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path


class RewindFailed(RuntimeError):
    pass


class Sprite:
    """A real Fly.io Sprite. Restoring rolls back the disk and restarts everything,
    this process included."""
    name = "sprite"

    def __init__(self):
        self.exe = "/.sprite/bin/sprite-env"

    def _run(self, *args: str, timeout: int = 120) -> str:
        run = subprocess.run([self.exe, "checkpoints", *args], capture_output=True, text=True, timeout=timeout)
        if run.returncode:
            raise RewindFailed(f"sprite-env checkpoints {args[0]} failed: {(run.stderr or run.stdout).strip()[:300]}")
        return run.stdout

    def checkpoint(self, comment: str) -> None:
        self._run("create", "--comment", comment)

    def find(self, comment: str) -> str:
        """The id is looked up by comment because the checkpoint cannot contain its own id."""
        text = self._run("list")
        return find_checkpoint(text, comment)

    def rewind(self, comment: str) -> None:
        version = self.find(comment)
        self._run("restore", version)
        time.sleep(180)  # the restore kills us long before this
        raise RewindFailed(f"Restore of {version} was accepted, but this Sprite never restarted")


def find_checkpoint(text: str, comment: str) -> str:
    """Accepts a JSON list, NDJSON or a table, since the CLI's output differs by version."""
    def walk(node):
        if isinstance(node, list):
            for n in node:
                yield from walk(n)
        elif isinstance(node, dict):
            yield node
            for n in node.values():
                yield from walk(n)
    blobs = []
    try:
        blobs = [json.loads(text)]
    except ValueError:
        for line in text.splitlines():
            try:
                blobs.append(json.loads(line))
            except ValueError:
                pass
    for node in walk(blobs):
        if node.get("comment") == comment:
            version = node.get("id") or node.get("version") or node.get("name")
            if version:
                return str(version)
    for line in text.splitlines():
        if comment in line:
            m = re.search(r"\bv\d+\b", line.replace(comment, ""))
            if m:
                return m.group(0)
    raise RewindFailed(f"No checkpoint has the comment {comment!r}")


class Laptop:
    """Development stand-in: copies the state folder, puts it back, then kills the
    process, so the amnesia is as real as it is on a Sprite."""
    name = "laptop"

    def __init__(self, root: Path):
        self.root, self.shelf = root, root.parent / (root.name + "-checkpoints")

    def checkpoint(self, comment: str) -> None:
        dest = self.shelf / comment.replace(" ", "_")
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(self.root, dest, symlinks=True)

    def find(self, comment: str) -> str:
        return comment.replace(" ", "_")

    def rewind(self, comment: str) -> None:
        source = self.shelf / self.find(comment)
        if not source.is_dir():
            raise RewindFailed(f"No checkpoint has the comment {comment!r}")
        for child in self.root.iterdir():
            shutil.rmtree(child) if child.is_dir() and not child.is_symlink() else child.unlink()
        shutil.copytree(source, self.root, symlinks=True, dirs_exist_ok=True)
        sys.stdout.flush()
        os._exit(75)


def here(root: Path):
    if os.environ.get("MARLEY_MACHINE") == "laptop":
        return Laptop(root)
    return Sprite() if os.path.exists("/.sprite/bin/sprite-env") else Laptop(root)
