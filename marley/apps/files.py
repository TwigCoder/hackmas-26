"""One folder. Shell commands run on a copy of it, and what they changed becomes
ordinary file changes you can review: the command itself never touches the original."""
from __future__ import annotations

import base64
import concurrent.futures as cf
import hashlib
import os
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path

from .. import errors
from ..world import CLEAN, App, Refused, Rehearsal

ALL = {"create": CLEAN, "update": CLEAN, "remove": CLEAN}
LIMIT = 8 << 20
SKIP = {"__pycache__", ".pytest_cache"}
KEEP_ENV = ("PATH", "HOME", "LANG", "LC_ALL", "TERM", "TMPDIR", "SHELL", "USER")


def load(path: Path) -> dict:
    if path.is_symlink():
        return {"content": os.readlink(path), "mode": "link"}
    data = path.read_bytes()
    if len(data) > LIMIT:
        raise Refused(f"{path.name} is over {LIMIT >> 20} MB, too large to undo safely")
    mode = "run" if os.access(path, os.X_OK) else "plain"
    try:
        return {"content": data.decode(), "mode": mode}
    except UnicodeDecodeError:
        return {"content": "base64:" + base64.b64encode(data).decode(), "mode": mode}


def store(path: Path, fields: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    content, mode = fields.get("content", ""), fields.get("mode", "plain")
    if mode == "link":
        path.unlink(missing_ok=True)
        path.symlink_to(content)
        return
    data = base64.b64decode(content[7:]) if content.startswith("base64:") else content.encode()
    tmp = path.with_name(f".{path.name}.marley")
    tmp.write_bytes(data)
    tmp.chmod(0o755 if mode == "run" else 0o644)
    tmp.replace(path)


def tree(root: Path) -> dict[str, tuple]:
    out = {}
    for base, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP]
        for n in names:
            p = Path(base) / n
            s = p.lstat()
            out[str(p.relative_to(root))] = (s.st_mtime_ns, s.st_size, s.st_mode, s.st_ino)
    return out


class Files(App):
    name, title = "files", "Files"
    kinds = {"file": ALL}
    local = True

    def __init__(self, root: Path, blobs: Path):
        self.root, self.blobs = Path(root).resolve(), Path(blobs)
        self.root.mkdir(parents=True, exist_ok=True)
        self.blobs.mkdir(parents=True, exist_ok=True)

    def pack(self, fields):
        """The journal is copied off this machine; file contents are not."""
        if not fields or not isinstance(fields.get("content"), str):
            return fields
        data = fields["content"].encode()
        name = hashlib.sha256(data).hexdigest()
        if not (self.blobs / name).exists():
            tmp = self.blobs / (name + ".tmp")
            tmp.write_bytes(data)
            tmp.replace(self.blobs / name)
        return {**fields, "content": {"blob": name, "size": len(data)}}

    def unpack(self, fields):
        if not fields or not isinstance(fields.get("content"), dict):
            return fields
        return {**fields, "content": (self.blobs / fields["content"]["blob"]).read_bytes().decode()}

    def path(self, ref: str) -> Path:
        rel = ref.split(":", 1)[1].split("/", 1)[1]
        parts = Path(rel).parts
        if not rel or rel.startswith("/") or ".." in parts:
            raise Refused("Paths stay inside the workspace")
        p = self.root / rel
        if self.root not in (p.parent.resolve(), *p.parent.resolve().parents):
            raise Refused("Paths stay inside the workspace")
        return p

    def list(self, kind, under: str = "", **query):
        out = []
        for rel in sorted(tree(self.root)):
            if rel.startswith(under) and ".git/" not in rel and len(out) < 500:
                out.append({"ref": self.ref("file", rel), "path": rel})
        return [{**r, **(self.read(r["ref"]) or {})} for r in out]

    def read(self, ref):
        p = self.path(ref)
        return {"path": str(p.relative_to(self.root)), **load(p)} if p.is_file() or p.is_symlink() else None

    def create(self, kind, fields, key):
        rel = fields.get("path") or (kind.split("/", 1)[1] if "/" in kind else "")
        if not rel:
            raise Refused("A file needs a path")
        ref = self.ref("file", rel)
        if self.path(ref).exists():
            raise Refused(f"{rel} already exists")
        store(self.path(ref), fields)
        return ref

    def find(self, kind, fields, key):
        ref = self.ref("file", fields["path"])
        now = self.read(ref)
        return ref if now and now["content"] == fields.get("content", "") else None

    def update(self, ref, fields):
        if "path" in fields:
            raise Refused("To rename a file, create the new one and remove the old one")
        store(self.path(ref), {**self.read(ref), **fields})

    def remove(self, ref):
        self.path(ref).unlink()


class Timeline:
    """A private copy of the workspace as this rehearsal sees it."""

    def __init__(self, world: Rehearsal):
        self.files: Files = world.apps["files"]
        self.dir = Path(tempfile.mkdtemp(prefix="marley-"))
        self.root = self.dir / "workspace"
        subprocess.run(["cp", "-a", "--reflink=auto", str(self.files.root), str(self.root)], check=True)
        for ref, fields in world.overlay.items():
            if not ref.startswith("files:"):
                continue
            row = fields or world.seen.get(ref) or {}
            path = self.root / row.get("path", "missing")
            path.unlink(missing_ok=True) if fields is None else store(path, fields)
        self.before = tree(self.root)

    def run(self, command: str, cwd: str = "", timeout: int = 120) -> tuple[int, str]:
        where = (self.root / cwd).resolve()
        if where != self.root and self.root not in where.parents:
            raise Refused("Commands run inside the workspace")
        env = {k: os.environ[k] for k in KEEP_ENV if k in os.environ}
        env.update(CI="1", NO_COLOR="1", PYTHONDONTWRITEBYTECODE="1", GIT_TERMINAL_PROMPT="0")
        p = subprocess.Popen(["bash", "-c", command], cwd=where, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, text=True, errors="replace", start_new_session=True, env=env)
        try:
            out, _ = p.communicate(timeout=timeout)
            code = p.returncode
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            out, code = (p.communicate()[0] or "") + f"\nerror: stopped after {timeout}s", 124
        return code, out.replace(str(self.root), str(self.files.root))[-20000:]

    def diff(self) -> list[tuple[str, str, dict | None]]:
        after = tree(self.root)
        out = []
        for rel in sorted(set(self.before) | set(after)):
            if self.before.get(rel) == after.get(rel):
                continue
            if rel not in after:
                out.append(("remove", rel, None))
            else:
                out.append(("create" if rel not in self.before else "update", rel, load(self.root / rel)))
        return out

    def adopt(self, world: Rehearsal, why: str) -> list[str]:
        """Copy this timeline's changes into the rehearsal as reviewable changes."""
        done = []
        for op, rel, fields in self.diff():
            ref = f"files:file/{rel}"
            made = next((r for r, f in world.overlay.items() if f and f.get("path") == rel and r.startswith("files:")), None)
            if op == "create":
                world.change("create", "files:file", {"path": rel, **fields}, why)
            elif op == "update":
                if not world.change("update", made or ref, fields, why).get("unchanged"):
                    done.append(rel)
                continue
            else:
                world.change("remove", made or ref, None, why)
            done.append(rel)
        return done

    def close(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def __enter__(self): return self
    def __exit__(self, *a): self.close()


def shell(world: Rehearsal, command: str, cwd: str = "", why: str = "") -> dict:
    """Run a command in a copy; keep its file changes for review."""
    blocked = errors.irreversible(command)
    if blocked:
        raise Refused(f"Not running that: it {blocked}, and undo can't reach there")
    with world.lock, Timeline(world) as t:
        code, out = t.run(command, cwd)
        changed = t.adopt(world, why or f"Ran {command}") if code == 0 else []
    return {"exit": code, "output": errors.redact(out[-4000:]), "changed": changed}


def race(world: Rehearsal, check: str, remedies: list[dict], cwd: str = "") -> dict:
    """Try every remedy at once, each in its own copy of the workspace. The winner is
    the one that passes the check while changing the fewest existing files."""
    def attempt(n_remedy):
        n, r = n_remedy
        why = errors.irreversible(r["command"])
        if why:
            return {"n": n, "command": r["command"], "status": "refused", "note": f"It {why}"}, None
        start, t = time.time(), Timeline(world)
        code, out = t.run(r["command"], cwd)
        if code == 0:
            code, out = t.run(check, cwd)
        row = {"n": n, "command": r["command"], "status": "worked" if code == 0 else "failed",
               "seconds": round(time.time() - start, 2),
               "note": errors.redact(out.strip().splitlines()[-1][:200]) if out.strip() else ""}
        if code == 0:
            d = t.diff()
            row["changed"], row["lost"] = len(d), sum(op == "remove" for op, *_ in d)
        else:
            row["error"] = errors.excerpt(out)
        return row, t
    with cf.ThreadPoolExecutor(max_workers=min(4, max(1, len(remedies)))) as pool:
        got = list(pool.map(attempt, enumerate(remedies)))
    try:
        good = [(r["lost"], r["changed"], r["n"], t) for r, t in got if r["status"] == "worked"]
        winner = min(good, key=lambda g: g[:3]) if good else None
        if winner:
            with world.lock:
                winner[3].adopt(world, f"Fixes {check}: {remedies[winner[2]]['command']}")
        return {"check": check, "timelines": [r for r, _ in got], "winner": winner[2] if winner else None}
    finally:
        for _, t in got:
            if t:
                t.close()
