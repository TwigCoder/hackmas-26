from __future__ import annotations

import datetime as dt
import json
import os
import secrets
import subprocess
import threading
import time
from pathlib import Path

from . import alert, outbox

TOOL = os.environ.get("MARLEY_SPRITE_ENV", "/.sprite/bin/sprite-env")
EVERY = 15
NEXT, MAIL = "marley-next", "marley-mail"


def hours(zones: list[dt.tzinfo], now: dt.datetime) -> str:
    a, b = int(alert.DAY[:2]), int(alert.NIGHT[:2])
    on = {
        (dt.datetime.combine(now.date(), dt.time(h), z).astimezone(dt.timezone.utc)).hour
        for z in zones
        for h in range(a, b)
    }
    return ",".join(map(str, sorted(on))) if len(on) < 24 else "*"


class Wake:
    def __init__(self, root: Path, port: int):
        self.file, self.port, self.had, self.lock, self.trouble = (
            root / "rounds.key",
            port,
            None,
            threading.Lock(),
            "",
        )
        self.can = Path(TOOL).exists()
        if self.can and not self.file.exists():
            self.file.touch(mode=0o600)
            self.file.write_text(secrets.token_hex(24))

    def key(self) -> str:
        try:
            return self.file.read_text().strip()
        except OSError:
            return ""

    def _run(self, *args: str) -> dict:
        got = subprocess.run(
            [TOOL, "automation", *args], capture_output=True, text=True, timeout=15
        )
        if got.returncode:
            raise OSError((got.stderr or got.stdout).strip()[:200] or "no answer")
        try:
            return json.loads(got.stdout or "{}")
        except ValueError:
            return {}

    def set(self, homes: list, also: tuple = ()) -> None:
        if not self.can:
            return
        with self.lock:
            on = [m for m in homes if alert.ready(m)]
            want = {}
            times = [
                t.replace(tzinfo=m.zone()).astimezone(dt.timezone.utc)
                if t.tzinfo is None
                else t.astimezone(dt.timezone.utc)
                for m in on
                if (t := alert.soonest(m))
            ]
            soon = time.time() + 5
            times += [
                dt.datetime.fromtimestamp(-(-max(t, soon) // 60) * 60, dt.timezone.utc)
                for t in [*also, *(r["at"] for m in homes for r in outbox.waiting(m))]
            ]
            if times:
                t = min(times)
                want[NEXT] = f"{t.minute} {t.hour} {t.day} {t.month} *"
            if on:
                want[MAIL] = (
                    f"*/{EVERY} {hours([m.zone() or dt.timezone.utc for m in on], dt.datetime.now(dt.timezone.utc))} * * *"
                )
            if want == self.had:
                return
            try:
                there = {
                    a["name"]: (a.get("when") or {}).get("expression")
                    for a in self._run("list").get("data") or []
                }
                do = [
                    "/bin/sh",
                    "-c",
                    f"curl -fsS -m 110 -X POST -H \"X-Marley-Rounds: $(cat '{self.file}')\" http://localhost:{self.port}/api/rounds",
                ]
                for name, cron in want.items():
                    if there.get(name) == cron:
                        continue
                    if name in there:
                        self._run("update", name, "--cron", cron)
                    else:
                        self._run(
                            "create",
                            name,
                            "--cron",
                            cron,
                            "--exec",
                            "--timeout",
                            "120",
                            "--after",
                            "sleep_if_woken",
                            "--",
                            *do,
                        )
                for name in (NEXT, MAIL):
                    if name in there and name not in want:
                        self._run("delete", name)
                self.had, self.trouble = want, ""
            except (OSError, subprocess.SubprocessError) as e:
                self.trouble = str(e)[:200]
                print(f"The alarm couldn't be set: {self.trouble}", flush=True)
