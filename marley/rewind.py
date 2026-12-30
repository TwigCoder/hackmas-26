from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import time
import uuid
from pathlib import Path

from . import errors
from .memory import Memory

MAX_TRIALS = 5


def run(command: str, cwd: str, timeout: int = 300) -> tuple[int, str]:
    proc = subprocess.Popen(
        ["bash", "-c", command],
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        start_new_session=True,
        stdin=subprocess.DEVNULL,
        env={**os.environ, "CI": "1", "NO_COLOR": "1"},
    )
    try:
        out, _ = proc.communicate(timeout=timeout)
        return proc.returncode, out[-20000:]
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        out, _ = proc.communicate()
        return 124, (out or "")[-20000:] + f"\nerror: timed out after {timeout}s"


class Agent:
    def __init__(self, home: Path, memory: Memory, machine):
        self.home, self.memory, self.machine = home, memory, machine
        home.mkdir(parents=True, exist_ok=True)
        self.case_file, self.dirty_file = home / "case.json", home / "dirty.json"
        self.journal_file, self.last_file = home / "journal.jsonl", home / "last.json"

    def note(self, text: str, **more) -> None:
        with self.journal_file.open("a") as f:
            f.write(json.dumps({"at": time.time(), "text": text, **more}) + "\n")

    def journal(self) -> list[dict]:
        if not self.journal_file.exists():
            return []
        return [
            json.loads(line) for line in self.journal_file.read_text().splitlines() if line.strip()
        ]

    def _save(self, path: Path, value: dict) -> None:
        tmp = path.with_suffix(".tmp")
        with tmp.open("w") as f:
            json.dump(value, f)
            f.flush()
            os.fsync(f.fileno())
        tmp.replace(path)

    def case(self) -> dict | None:
        return json.loads(self.case_file.read_text()) if self.case_file.exists() else None

    def open(self, command: str, cwd: str, project: str | None = None) -> dict:
        if self.case():
            raise RuntimeError("Marley is already working on something")
        project = project or Path(cwd).name
        self.journal_file.unlink(missing_ok=True)
        self.note(f"Ran {command}", command=command)
        code, out = run(command, cwd)
        if code == 0:
            self.note("It works. Nothing to fix.")
            return self._finish({"command": command, "project": project}, "healthy", None, [])
        error = errors.excerpt(out)
        self.note(f"It failed with exit code {code}.", error=error)
        plan = self.plan(error, project)
        case = {
            "id": uuid.uuid4().hex[:10],
            "command": command,
            "cwd": cwd,
            "project": project,
            "error": error,
            "plan": plan,
            "opened": time.time(),
        }
        if not plan:
            self.note(
                "There is nothing in my memory I can safely try. Fix it yourself, then teach me with marley fix."
            )
            return self._finish(case, "stumped", None, [])
        self.note(
            f"Recalled {len(plan)} possible {'remedy' if len(plan) == 1 else 'remedies'} from Pinecone."
        )
        self._save(self.case_file, case)
        self.memory.put(
            {
                "_id": f"case-{case['id']}",
                "kind": "case",
                "status": "open",
                "error": error,
                "signature": errors.signature(error),
                "project": project,
                "command": errors.redact(command),
                "opened": int(case["opened"]),
            }
        )
        self.note("Took a checkpoint of this machine.")
        self.machine.checkpoint(self.mark(case))
        return self.advance()

    def plan(self, error: str, project: str) -> list[dict]:
        plan = []
        for r in self.memory.recall(error, project):
            why = errors.irreversible(r["command"])
            if why:
                self.note(f"Will not try {r['command']}: it {why}, and a rewind cannot undo that.")
            else:
                plan.append(r)
        if not plan and os.environ.get("MARLEY_HELPER"):
            plan = self.ask_helper(error)
        return plan[:MAX_TRIALS]

    def ask_helper(self, error: str) -> list[dict]:
        prompt = (
            "Reply with one bash command, on one line, that most likely fixes this error. "
            "No explanation.\n\n" + error
        )
        try:
            out = subprocess.run(
                ["bash", "-c", os.environ["MARLEY_HELPER"]],
                input=prompt,
                text=True,
                capture_output=True,
                timeout=180,
            ).stdout
        except subprocess.TimeoutExpired:
            return []
        lines = [line.strip().strip("`") for line in out.splitlines()]
        lines = [line for line in lines if line and not re.fullmatch(r"bash|sh", line)]
        if not lines or errors.irreversible(lines[0]):
            return []
        self.note(f"No memory of this, so I asked the helper. It suggested {lines[0]}")
        return [
            {
                "command": lines[0],
                "template": lines[0],
                "relevance": 0,
                "trust": 0.5,
                "score": 0,
                "wins": 0,
                "losses": 0,
                "here_wins": 0,
                "here_losses": 0,
                "from": [],
                "how": "helper",
            }
        ]

    @staticmethod
    def mark(case: dict) -> str:
        return f"marley-{case['id']}"

    @staticmethod
    def trial_id(case: dict, n: int) -> str:
        return f"trial-{case['id']}-{n}"

    def trials(self, case: dict) -> list[dict]:
        ids = [self.trial_id(case, n) for n in range(len(case["plan"]))]
        found = self.memory.fetch(ids)
        return [found[i] for i in ids if i in found]

    def resume(self) -> dict | None:
        case = self.case()
        if not case:
            return None
        if self.dirty_file.exists():
            n = json.loads(self.dirty_file.read_text())["n"]
            self.note("Stopped partway through a remedy, so this disk can't be trusted. Rewinding.")
            self._fail(case, n, "The machine stopped before the remedy finished.")
        self.note("Woke up with an open case. This disk has no record of any attempt.", woke=True)
        return self.advance()

    def advance(self) -> dict:
        case = self.case()
        known = {t["n"]: t for t in self.trials(case)}
        failed = [n for n, t in known.items() if t["status"] == "failed"]
        if failed:
            self.note(
                f"Pinecone remembers {len(failed)} failed {'attempt' if len(failed) == 1 else 'attempts'}. "
                "Skipping what I already tried.",
                recalled=len(failed),
            )
        for n, remedy in enumerate(case["plan"]):
            if n in known and known[n]["status"] == "failed":
                self._learn(case, n, False)
                continue
            if n in known and known[n]["status"] == "worked":
                return self._won(case, n)
            return self._try(case, n, remedy)
        self.note("Every remedy failed. The machine is back where it started.")
        return self._finish(case, "beaten", None, self.trials(case))

    def _trial(self, case: dict, n: int, status: str, evidence: str = "") -> dict:
        return {
            "_id": self.trial_id(case, n),
            "kind": "trial",
            "case": case["id"],
            "n": n,
            "status": status,
            "remedy": errors.redact(case["plan"][n]["command"]),
            "error": evidence or case["error"],
            "signature": errors.signature(evidence or case["error"]),
            "project": case["project"],
            "at": int(time.time()),
        }

    def _try(self, case: dict, n: int, remedy: dict) -> dict:
        self.note("Telling Pinecone what I'm about to try.")
        self.memory.put_durably(self._trial(case, n, "trying"), "status")
        self._save(self.dirty_file, {"n": n})
        self.note(f"Trying {remedy['command']}", command=remedy["command"])
        code, out = run(remedy["command"], case["cwd"])
        if code == 0:
            self.note(f"Checking with {case['command']}")
            code, out = run(case["command"], case["cwd"])
        if code == 0:
            said = errors.redact(out.strip().splitlines()[-1])[:200] if out.strip() else ""
            self.note(f"It works now. It said: {said}" if said else "It works now.")
            self.memory.put_durably(self._trial(case, n, "worked"), "status")
            return self._won(case, n)
        self._fail(case, n, errors.excerpt(out))
        return None

    def _fail(self, case: dict, n: int, evidence: str) -> None:
        self.note("That didn't fix it.", error=evidence)
        waited = self.memory.put_durably(self._trial(case, n, "failed", evidence), "status")
        self._learn(case, n, False)
        self.note(f"Pinecone has it (read back after {waited:.1f}s). Rewinding this machine.")
        self.machine.rewind(self.mark(case))
        raise AssertionError("unreachable: a rewind ends this process")

    def _learn(self, case: dict, n: int, worked: bool) -> None:
        self.memory.learn(
            error=case["error"],
            remedy=case["plan"][n]["command"],
            project=case["project"],
            command=case["command"],
            trial=self.trial_id(case, n),
            worked=worked,
        )

    def _won(self, case: dict, n: int) -> dict:
        self._learn(case, n, True)
        self.note(f"Fixed by {case['plan'][n]['command']}. I'll remember that.", fixed=True)
        return self._finish(case, "fixed", n, self.trials(case))

    def _finish(self, case: dict, outcome: str, winner: int | None, trials: list[dict]) -> dict:
        result = {
            **case,
            "outcome": outcome,
            "winner": winner,
            "trials": trials,
            "closed": time.time(),
        }
        if case.get("id") and case.get("plan"):
            self.memory.put(
                {
                    "_id": f"case-{case['id']}",
                    "kind": "case",
                    "status": outcome,
                    "error": case["error"],
                    "signature": errors.signature(case["error"]),
                    "project": case["project"],
                    "command": errors.redact(case["command"]),
                    "rewinds": sum(t["status"] == "failed" for t in trials),
                    "opened": int(case["opened"]),
                    "closed": int(result["closed"]),
                }
            )
        self._save(self.last_file, result)
        self.dirty_file.unlink(missing_ok=True)
        self.case_file.unlink(missing_ok=True)
        return result

    def teach(self, command: str, remedy: str, cwd: str, project: str | None = None) -> dict:
        project = project or Path(cwd).name
        code, out = run(command, cwd)
        if code == 0:
            return {"outcome": "healthy"}
        error = errors.excerpt(out)
        code, out = run(remedy, cwd)
        if code == 0:
            code, out = run(command, cwd)
        doc = self.memory.learn(
            error=error,
            remedy=remedy,
            project=project,
            command=command,
            trial="taught-" + uuid.uuid4().hex[:10],
            worked=code == 0,
            origin="taught",
        )
        return {
            "outcome": "learned" if code == 0 else "failed",
            "error": error,
            "after": errors.excerpt(out),
            "memory": doc,
        }

    def warn(self, command: str, project: str) -> list[dict]:
        where = {
            "$and": [{"command": {"$eq": errors.redact(command)}}, {"project": {"$eq": project}}]
        }
        return self.memory.search(command, top_k=5, extra=where)
