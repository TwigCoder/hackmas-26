import contextlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

here = Path(__file__).resolve().parent.parent
os.chdir(here)
tmp = Path(
    tempfile.gettempdir() if "--touch" in sys.argv else tempfile.mkdtemp(prefix="marley-e2e-")
)
state = tmp / "state"
env = {
    **os.environ,
    "PORT": "8111",
    "MARLEY_HOST": "127.0.0.1",
    "MARLEY_ROOT": str(state),
    "MARLEY_MACHINE": "laptop",
    "LAG": "0.8",
    "MARLEY_CONNECTORS": json.dumps(
        {"pinecone": "http://127.0.0.1:5111", "github": "http://127.0.0.1:5112"}
    ),
}
marley = [sys.executable, "-m", "marley"]


def call(path, body=None):
    r = urllib.request.Request(
        "http://127.0.0.1:8111/api/" + path,
        data=body and json.dumps(body).encode(),
        headers={"X-Marley-Key": (state / "key").read_text()},
    )
    return json.load(urllib.request.urlopen(r, timeout=20))


def until(what, fn, s=90):
    end = time.time() + s
    while time.time() < end:
        try:
            got = fn()
            if got:
                return got
        except Exception:
            pass
        time.sleep(0.3)
    raise SystemExit(f"FAILED waiting for {what}")


if "--touch" in sys.argv:
    root = Path(os.environ["MARLEY_ROOT"])
    r = urllib.request.Request(
        "http://127.0.0.1:8111/api/commit",
        data=json.dumps({"id": json.loads((root / "spec.json").read_text())}).encode(),
        headers={"X-Marley-Key": (root / "key").read_text()},
    )
    print(json.load(urllib.request.urlopen(r, timeout=20))["status"])
    raise SystemExit
started = [
    subprocess.Popen([sys.executable, "scripts/fake_pinecone.py", "5111"], env=env),
    subprocess.Popen([sys.executable, "scripts/fake_github.py", "5112"], env=env),
]
try:
    time.sleep(1.5)
    subprocess.run([*marley, "seed"], env=env, check=True)
    started.append(subprocess.Popen([*marley, "serve"], env=env, start_new_session=True))
    until("the service", lambda: call("state")["pinecone"]["online"])
    job = state / "job"
    shutil.copytree(here / "demos/gifts", job)
    subprocess.run([sys.executable, "manage.py", "break"], cwd=job, check=True)
    p = call("propose", {"recipe": "tidy"})
    (state / "spec.json").write_text(json.dumps(p["id"]))
    remedy = f"cd {here} && {sys.executable} scripts/e2e.py --touch && false"
    sys.path.insert(0, str(here))
    os.environ.update(env)
    from marley.memory import Memory

    mem = Memory("http://127.0.0.1:5111")
    err = "sqlite3.OperationalError: no such column: price"
    for n in range(3):
        mem.learn(error=err, remedy=remedy, project="job", command="x", trial=f"t{n}", worked=True)
        time.sleep(1)
    (state / "inbox" / "1.json").write_text(
        json.dumps({"command": "python3 manage.py report", "cwd": str(job), "project": "job"})
    )
    last = until("the repair", lambda: json.loads((state / "home/last.json").read_text()))
    s = until("recovery", lambda: call("state"))
    print(
        "Repair:",
        last["outcome"],
        "after",
        sum(t["status"] == "failed" for t in last["trials"]),
        "whole-machine rewinds",
    )
    outside = [link for link in s["links"] if link["app"] == "github" and link["status"] == "done"]
    inside = [link for link in s["links"] if link["app"] == "desk" and link["status"] == "rewound"]
    assert last["outcome"] == "fixed" and outside and inside, (
        last["outcome"],
        [(link["app"], link["status"]) for link in s["links"]],
    )
    print(
        f"Remembered {len(outside)} GitHub changes the disk had forgotten; {len(inside)} desk changes went back with it"
    )
    print("Chain intact:", call("verify", {})["events"], "events")
    done = call("undo", {"ids": [link["id"] for link in outside]})["results"]
    assert all(r["status"] == "undone" for r in done), done
    print("Undid all of them on GitHub. PASS")
finally:
    for p in started:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(p.pid, signal.SIGKILL) if p.pid != os.getpgid(0) and os.getpgid(
                p.pid
            ) == p.pid else p.kill()
    shutil.rmtree(tmp, ignore_errors=True)
