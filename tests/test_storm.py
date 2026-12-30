import json
import random

import pytest

from marley.core import Marley
from marley.world import Refused, Rehearsal


class Dead(BaseException):
    pass


def look(m):
    gh = {
        i["number"]: (i["title"], i["body"], sorted(line["name"] for line in i["labels"]))
        for i in m.practice.data["issues"].values()
        if i["state"] == "open"
    }
    files = {f["path"]: (f["content"], f["mode"]) for f in m.apps["files"].list("file")}
    rows = sorted(
        json.dumps({k: v for k, v in r.items() if k != "ref"}, sort_keys=True)
        for k in ("task", "note", "event")
        for r in m.apps["desk"].list(k)
    )
    return (
        gh,
        files,
        rows,
        sorted(i["title"] for i in m.apps["linear"].list("issue")),
        len(m.practice.data["comments"]),
    )


def random_run(m, rnd):
    w = Rehearsal(m.apps, "storm")
    made = []
    for _ in range(rnd.randint(1, 6)):
        kind = rnd.choice(
            ["issue", "label", "task", "note", "linear", "comment", "file", "edit", "drop"]
        )
        word = f"w{rnd.randint(0, 999)}"
        try:
            issues, tasks, files = (
                w.list("github", "issue"),
                w.list("desk", "task") + w.list("desk", "note"),
                w.list("files", "file"),
            )
            real = [i["ref"] for i in issues]
            if kind == "issue":
                made.append(w.change("create", "github:issue", {"title": word})["ref"])
            elif kind == "label":
                w.change(
                    "update",
                    rnd.choice(real),
                    {"labels": rnd.sample(["a", "b", "c", "d"], 2), "title": word},
                )
            elif kind in ("task", "note"):
                made.append(
                    w.change("create", f"desk:{kind}", {"title": word + " " + " ".join(made[-1:])})[
                        "ref"
                    ]
                )
            elif kind == "linear":
                made.append(w.change("create", "linear:issue", {"title": word})["ref"])
            elif kind == "comment":
                w.change(
                    "create",
                    "github:comment",
                    {"issue": rnd.choice(real), "body": word + " ".join(made[-1:])},
                )
            elif kind == "file":
                w.change(
                    "create",
                    "files:file",
                    {"path": f"d{rnd.randint(0, 3)}/{word}", "content": word},
                )
            elif kind == "edit":
                w.change(
                    "update",
                    rnd.choice(files + tasks)["ref"],
                    {"title": word} if rnd.random() < 0.5 else {"content": word},
                )
            else:
                w.change("remove", rnd.choice(files + tasks)["ref"])
        except (Refused, IndexError):
            pass
    p = f"p{rnd.random()}"
    m.journal.set(
        "proposal/" + p,
        {
            "id": p,
            "goal": "storm",
            "at": 0,
            "status": "waiting",
            "past": {},
            "results": [],
            "seal": "",
            "changes": [{**c, "flags": []} for c in w.changes],
        },
    )
    m.commit(p)


@pytest.mark.parametrize("seed", range(int(__import__("os").environ.get("STORMS", 40))))
def test_storm(tmp_path, seed):
    rnd = random.Random(seed)
    m = Marley(tmp_path / "s", practice=True, connected={})
    (m.root / "workspace/keep.txt").write_text("original")
    start = look(m)
    for _ in range(12):
        real = m.journal._insert
        if rnd.random() < 0.5:
            left = [rnd.randint(1, 8)]
            before = rnd.random() < 0.5

            def bomb(e, real=real):
                left[0] -= 1
                if left[0] == 0:
                    if not before:
                        real(e)
                    raise Dead
                real(e)

            m.journal._insert = bomb
        try:
            if rnd.random() < 0.65:
                random_run(m, rnd)
            else:
                done = [
                    link["id"] for link in m.journal.links().values() if link["status"] == "done"
                ]
                if done:
                    m.undo(rnd.sample(done, min(len(done), rnd.randint(1, 3))))
        except Dead:
            m = Marley(tmp_path / "s", practice=True, connected={})
            m.live.recover()
        else:
            m.journal._insert = real
    for _ in range(3):
        todo = [link["id"] for link in m.journal.links().values() if link["status"] == "done"]
        rnd.shuffle(todo)
        m.undo(todo)
    left = [
        (link["status"], link["text"], link.get("error"), link.get("kept"))
        for link in m.journal.links().values()
        if link["status"] not in ("undone", "failed")
    ]
    assert not left, left
    assert look(m) == start
    m.journal.verify()
