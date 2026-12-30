import datetime as dt
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from marley import errors
from marley.apps.files import race, shell
from marley.core import Marley
from marley.journal import Broken, Journal
from marley.world import PERMANENT, Refused, Rehearsal, merge

ISSUE = "github:issue/northpole/workshop/"


@pytest.fixture
def m(tmp_path):
    return Marley(tmp_path / "s", practice=True, connected={})


def do(m, *changes, goal="test"):
    w = Rehearsal(m.apps)
    [w.change(*c)["ref"] for c in changes]
    m.journal.set(
        "proposal/p",
        {
            "id": "p",
            "goal": goal,
            "at": 0,
            "status": "waiting",
            "past": {},
            "results": [],
            "seal": "",
            "changes": [{**c, "flags": []} for c in w.changes],
        },
    )
    p = m.commit("p")
    return p["results"]


def test_rehearsal_touches_nothing(m):
    before = m.practice.data
    p = m.propose(recipe="handoff")
    assert len(p["changes"]) == 8 and m.practice.data == before and not m.journal.links()


def test_rehearsal_sees_its_own_changes(m):
    w = Rehearsal(m.apps)
    w.change("update", ISSUE + "41", {"title": "New"})
    new = w.change("create", "desk:task", {"title": "T"})["ref"]
    assert (
        w.read(ISSUE + "41")["title"] == "New"
        and m.apps["github"].read(ISSUE + "41")["title"] != "New"
    )
    assert any(r["ref"] == new for r in w.list("desk", "task"))
    assert w.change("update", ISSUE + "41", {"title": "New"}).get("unchanged")


@pytest.mark.parametrize(
    "bad",
    [
        ("remove", ISSUE + "41", {}),
        ("create", "nope:x", {}),
        ("update", ISSUE + "999", {"title": "x"}),
        ("create", "desk:cow", {}),
    ],
)
def test_impossible_changes_are_refused(m, bad):
    with pytest.raises(Refused):
        Rehearsal(m.apps).change(*bad)


def test_placeholders_become_real(m):
    p = m.commit(m.propose(recipe="handoff")["id"])
    assert p["status"] == "done", p["results"]
    comments = [c["body"] for c in m.practice.data["comments"].values()]
    assert len(comments) == 2 and all("Linear: ELF-" in c and "~" not in c for c in comments)


def test_change_made_by_someone_else_after_rehearsal_is_not_overwritten(m):
    p = m.propose(recipe="tidy")
    i = m.practice.data
    i["issues"]["43"]["labels"].append({"name": "hot"})
    m.practice.save(i)
    done = m.commit(p["id"])
    assert done["status"] == "partly"
    assert {r["status"] for r in done["results"]} == {"done", "conflict", "skipped"}
    assert m.apps["github"].read(ISSUE + "43")["labels"] == ["hot", "ops"]


def test_choosing_one_brings_what_it_needs_and_no_more(m):
    p = m.propose(recipe="handoff")
    comment = next(c for c in p["changes"] if c["kind"] == "comment")
    got = m.commit(p["id"], [comment["n"]])["results"]
    assert [r["n"] for r in got] == [0, 1]


def test_a_proposal_commits_once(m):
    p = m.propose(recipe="tidy")
    m.commit(p["id"])
    with pytest.raises(Refused):
        m.commit(p["id"])


def test_undo_everything_restores_the_world(m):
    before = {i["ref"]: i for i in m.apps["github"].list("issue")}
    p = m.commit(m.propose(recipe="tidy")["id"])
    m.undo([r["link"] for r in p["results"]])
    after = {i["ref"]: i for i in m.apps["github"].list("issue")}
    assert {k: v["labels"] for k, v in before.items()} == {k: v["labels"] for k, v in after.items()}
    assert not m.apps["desk"].list("task")


def test_undoing_one_takes_its_dependents_and_leaves_the_rest(m):
    p = m.commit(m.propose(recipe="handoff")["id"])
    first = p["results"][0]["link"]
    plan = m.live.undo_plan([first])
    assert [x["asked"] for x in plan["links"]].count(True) == 1
    m.undo([first])
    s = [link["status"] for link in m.journal.links().values()]
    assert s[:6] == ["undone"] * 3 + ["done"] * 3
    assert len(m.apps["linear"].list("issue")) == 1


def test_undo_keeps_other_peoples_edits(m):
    p = m.commit(m.propose(recipe="tidy", params={"days": 130})["id"])
    m.practice.meddle()
    now = m.apps["github"].read(ISSUE + "43")
    assert "seen" in now["labels"] and "Holly" in now["title"]
    m.undo([p["results"][0]["link"]])
    now = m.apps["github"].read(ISSUE + "43")
    assert now["labels"] == ["ops", "seen"] and "Holly" in now["title"]


def test_undo_stops_at_a_real_conflict_unless_forced(m):
    r = do(m, ("update", ISSUE + "41", {"title": "Mine"}))[0]
    m.practice.github("PATCH", "/repos/northpole/workshop/issues/41", {"title": "Theirs"})
    assert m.undo([r["link"]])[0]["status"] == "conflict"
    assert m.apps["github"].read(ISSUE + "41")["title"] == "Theirs"
    assert m.undo([r["link"]], force=True)[0]["status"] == "undone"
    assert m.apps["github"].read(ISSUE + "41")["title"].startswith("Sleigh")


def test_removed_things_come_back_and_can_be_undone_twice(m):
    a = do(m, ("create", "desk:note", {"title": "N", "text": "one"}))[0]
    b = do(m, ("update", a["ref"], {"text": "two"}))[0]
    c = do(m, ("remove", a["ref"], {}))[0]
    m.undo([c["link"]])
    assert [n["text"] for n in m.apps["desk"].list("note")] == ["two"]
    assert m.undo([b["link"]])[0]["status"] == "undone"
    assert [n["text"] for n in m.apps["desk"].list("note")] == ["one"]


def test_undoing_a_create_takes_later_runs_on_it_too(m):
    a = do(m, ("create", "desk:note", {"title": "N"}))[0]
    do(m, ("update", a["ref"], {"text": "later"}))
    out = m.undo([a["link"]])
    assert [o["status"] for o in out] == ["undone", "undone"] and not m.apps["desk"].list("note")


def test_permanent_is_said_out_loud(m):
    r = do(m, ("create", "discord:message", {"channel": "team", "text": "hi"}))[0]
    assert m.undo([r["link"]])[0]["status"] == "permanent"
    assert m.journal.links()[r["link"]]["status"] == "done"


@pytest.mark.parametrize(
    "was,made,now,want",
    [
        (["a"], ["a", "b"], ["a", "b", "c"], (["a", "c"], None)),
        (["a", "b"], ["a"], ["a", "c"], (["a", "c", "b"], None)),
        ("x", "y", "y", ("x", None)),
        ("x", "y", "x", ("x", None)),
        ("x", "y", "z", ("z", "z")),
        (None, "y", "y", (None, None)),
    ],
)
def test_merge(was, made, now, want):
    assert merge(was, made, now) == want


def test_an_undo_is_remembered_next_time(m):
    p = m.commit(m.propose(recipe="tidy")["id"])
    bad = next(r for r in p["results"] if "wrapping" in m.journal.links()[r["link"]]["text"])
    m.undo([bad["link"]], reason="I like that one")
    again = m.propose(recipe="tidy", params={"days": -1})["changes"]
    flagged = [c for c in again if any(f["kind"] == "regret" for f in c["flags"])]
    assert any(
        "wrapping" in c["text"] and "I like that one" in c["flags"][0]["text"] for c in flagged
    )


def test_rules_can_forbid(m):
    m.add_rule("conveyor", "leave the belt alone", stop=True)
    p = m.propose(recipe="tidy")
    n = next(c["n"] for c in p["changes"] if "conveyor" in c["text"])
    with pytest.raises(Refused, match="rules"):
        m.commit(p["id"], [n])


class Dead(BaseException):
    pass


@pytest.mark.parametrize(
    "target,fields",
    [
        ("desk:task", {"title": "T"}),
        ("github:issue", {"title": "T"}),
        ("linear:issue", {"title": "T"}),
    ],
)
@pytest.mark.parametrize("after", [False, True])
def test_crash_around_a_create_makes_exactly_one(m, tmp_path, target, fields, after):
    app = m.apps[target.split(":")[0]]
    real = app.create

    def die(*a):
        if after:
            real(*a)
        raise Dead

    app.create = die
    with pytest.raises(Dead):
        do(m, ("create", target, fields))
    again = Marley(tmp_path / "s", practice=True, connected={})
    again.start()
    rows = [r for r in again.apps[app.name].list(target.split(":")[1]) if r["title"] == "T"]
    assert len(rows) == 1 and [link["status"] for link in again.journal.links().values()] == [
        "done"
    ]
    again.undo(list(again.journal.links()))
    assert not [r for r in again.apps[app.name].list(target.split(":")[1]) if r["title"] == "T"]


def test_crash_around_a_message_never_sends_twice(m, tmp_path):
    app = m.apps["discord"]
    real = app.create

    def die(*a):
        real(*a)
        raise Dead

    app.create = die
    with pytest.raises(Dead):
        do(m, ("create", "discord:message", {"channel": "team", "text": "once"}))
    again = Marley(tmp_path / "s", practice=True, connected={})
    again.start()
    assert len(again.practice.data["messages"]) == 1
    assert [link["status"] for link in again.journal.links().values()] == ["unsure"]


def test_the_chain_shows_tampering(m):
    do(m, ("create", "desk:note", {"title": "N"}))
    assert m.journal.verify() == 2
    m.journal.db.execute("UPDATE events SET body = replace(body, '\"N\"', '\"M\"') WHERE seq = 1")
    with pytest.raises(Broken):
        m.journal.verify()


def test_shell_changes_nothing_until_committed(m):
    ws = m.root / "workspace"
    (ws / "a.txt").write_text("a\n")
    (ws / "bin.dat").write_bytes(b"\xff\x00")
    (ws / "gone").write_text("x")
    p = m.propose(
        commands=[
            "echo b >> a.txt; rm gone; printf 'z' > sub.txt; mkdir d; echo '#!/bin/sh' > d/run; chmod +x d/run"
        ]
    )
    assert (
        (ws / "a.txt").read_text() == "a\n" and (ws / "gone").exists() and not (ws / "d").exists()
    )
    done = m.commit(p["id"])
    assert done["status"] == "done", done["results"]
    assert (
        (ws / "a.txt").read_text() == "a\nb\n"
        and not (ws / "gone").exists()
        and os.access(ws / "d/run", os.X_OK)
    )
    m.undo([r["link"] for r in done["results"]])
    assert (
        (ws / "a.txt").read_text() == "a\n"
        and (ws / "gone").read_text() == "x"
        and not (ws / "sub.txt").exists()
    )


def test_file_contents_never_enter_the_journal(m):
    (m.root / "workspace/secret.env").write_text("K=topsecretvalue")
    p = m.propose(commands=["sed -i s/K/J/ secret.env"])
    m.commit(p["id"])
    assert "topsecretvalue" not in json.dumps(m.journal.events())
    m.undo(list(m.journal.links()))
    assert (m.root / "workspace/secret.env").read_text() == "K=topsecretvalue"


@pytest.mark.parametrize("ref", ["files:file/../x", "files:file//etc/passwd", "files:file/link/x"])
def test_paths_stay_inside(m, tmp_path, ref):
    (m.root / "workspace/link").symlink_to(tmp_path)
    with pytest.raises(Refused):
        m.apps["files"].read(ref)


def test_commands_do_not_see_the_environment(m, monkeypatch):
    monkeypatch.setenv("SOME_TOKEN", "hunter2")
    assert "hunter2" not in shell(Rehearsal(m.apps), "env")["output"]


def test_race_picks_the_fix_that_changes_least(m):
    ws = m.root / "workspace"
    (ws / "ok").write_text("no")
    (ws / "list").write_text("precious")
    p = m.propose(
        check="grep -q yes ok && test -s list",
        commands=[
            "rm list ok; echo yes > ok; echo x > list",
            "echo yes > ok",
            "false",
            "git push",
            "rm list; echo yes > ok",
        ],
    )
    t = p["race"]["timelines"]
    assert [x["status"] for x in t] == ["worked", "worked", "failed", "refused", "failed"] and p[
        "race"
    ]["winner"] == 1
    assert (ws / "ok").read_text() == "no" and [c["text"] for c in p["changes"]] == [
        "Edit the file ok"
    ]


def test_a_remedy_found_once_is_remembered(m):
    ws = m.root / "workspace"
    check = "test -x go.sh || { echo 'bash: ./go.sh: Permission denied'; exit 1; }"
    (ws / "go.sh").write_text("#!/bin/sh")
    assert "don't know" in m.propose(check=check)["said"]
    p = m.propose(check=check, commands=["true", "chmod +x go.sh"])
    assert p["race"]["winner"] == 1
    p = m.propose(check=check)
    assert [t["command"] for t in p["race"]["timelines"]] == ["chmod +x go.sh"] and p["race"][
        "winner"
    ] == 0


def test_routine_catches_up_after_sleep_and_does_only_what_is_trusted(m):
    m.apps["desk"].create("task", {"title": "Post cards", "due": "2020-01-01"}, "k")
    m.trust.set("desk/event/create", "do")
    m.add_routine("Morning", {"at": "08:00"}, recipe="day")
    m.add_routine("Handoff", {"minutes": 5}, recipe="handoff")
    assert m.tick(dt.datetime.now()) == []
    out = m.tick(dt.datetime.now() + dt.timedelta(days=1, minutes=1))
    assert [(p["origin"], p["status"]) for p in out] == [
        ("Morning", "done"),
        ("Handoff", "waiting"),
    ]
    assert m.tick(dt.datetime.now() + dt.timedelta(days=1, minutes=2)) == []


@pytest.mark.parametrize("zone", ["Pacific/Kiritimati", "Pacific/Honolulu", "Europe/London"])
def test_times_are_where_you_are(m, zone):
    from zoneinfo import ZoneInfo

    m.set_zone(zone)
    m.set_zone("Not/AZone")
    m.set_zone("../../etc/passwd")
    there = dt.datetime.now(ZoneInfo(zone)).replace(tzinfo=None)
    assert (
        m.propose(goal="remind me to stretch today")["changes"][0]["fields"]["due"]
        == there.date().isoformat()
    )
    at = there - dt.timedelta(minutes=5)
    m.add_routine("R", {"at": f"{at:%H:%M}"}, recipe="day")
    assert m.tick() == []
    assert (
        len(m.tick(there + dt.timedelta(days=1))) == 1
        and m.tick(there + dt.timedelta(days=1, minutes=1)) == []
    )


def test_routine_on_something_new(m):
    m.add_routine("New", {"new": {"app": "github", "kind": "issue"}}, recipe="tidy")
    assert m.tick() == []
    m.practice.github("POST", "/repos/northpole/workshop/issues", {"title": "Fresh"})
    assert len(m.tick()) == 1 and m.tick() == []


def test_recipes_as_data(m):
    r = m.add_recipe(
        {
            "name": "Tag ops",
            "steps": [
                {
                    "for": "x",
                    "in": {"app": "github", "kind": "issue"},
                    "where": {"labels": {"has": "ops"}, "title": {"contains": "rota"}},
                    "do": [
                        {
                            "op": "update",
                            "target": "{x.ref}",
                            "fields": {"assignees": ["dasher"]},
                            "why": "{x.title}",
                        }
                    ],
                }
            ],
        }
    )
    assert [c["fields"] for c in m.propose(recipe=r["id"])["changes"]] == [
        {"assignees": ["dasher"]}
    ]
    with pytest.raises(Refused):
        m.add_recipe({"name": "x", "steps": [{"do": []}]})


def test_trust_is_offered_earned_and_lost(m):
    k = "desk/note/create"

    def offers():
        return [t["key"] for t in m.state()["trust"] if t["offer"]]

    for n in range(5):
        assert not offers()
        m.commit(m.propose(goal=f"note: asked for {n}")["id"])
    assert not offers()
    for n in range(5):
        assert not offers()
        p = m.propose(goal=f"note: number {n}; note: also {n}")
        m.journal.set(f"proposal/{p['id']}", {**p, "sure": False})
        m.commit(p["id"])
    assert offers() == [k]
    m.trust.set(k, "do")
    p = m.propose(goal="note: on his own")
    assert p["status"] == "done" and p["results"][0]["by"] == "marley"
    out = m.undo([p["results"][0]["link"]])
    assert out[0]["slipped"] == [k] and m.trust.modes()[k] == "ask"
    assert m.propose(goal="note: asks again")["status"] == "waiting" and not offers()


def test_permanent_actions_can_never_be_trusted(m):
    for k in ("discord/message/create", "github/issue/create"):
        with pytest.raises(ValueError):
            m.trust.set(k, "do")


def test_marley_does_his_share_and_the_rest_waits(m):
    m.trust.set("linear/issue/create", "do")
    p = m.propose(recipe="handoff")
    assert p["status"] == "partly" and [r["n"] for r in p["results"]] == [0, 3]
    p = m.commit(p["id"], seal=p["seal"])
    assert (
        p["status"] == "done"
        and len(p["results"]) == 8
        and all(r["status"] == "done" for r in p["results"])
    )
    assert all("Linear: ELF-" in c["body"] for c in m.practice.data["comments"].values())
    first = list(m.journal.links().values())
    assert first[2]["needs"] == [first[0]["id"]]


def test_trusted_work_never_rests_on_something_unseen(m):
    m.trust.set("github/comment/create", "do")
    assert m.propose(recipe="handoff")["status"] == "waiting"


def test_flagged_work_waits_even_when_trusted(m):
    m.trust.set("desk/note/create", "do")
    m.add_rule("cookie", "not cookies")
    assert m.propose(goal="note: cookie dough")["status"] == "waiting"


def test_stop_lands_between_actions_and_lasts(m, tmp_path):
    p = m.propose(recipe="handoff")
    app = m.apps["github"]
    real = app.create

    def create(*a):
        m.stop()
        return real(*a)

    app.create = create
    got = m.commit(p["id"])
    assert [r["status"] for r in got["results"]] == ["done", "done"] + ["stopped"] * 6 and got[
        "status"
    ] == "partly"
    with pytest.raises(Refused, match="paused"):
        m.commit(p["id"])
    again = Marley(tmp_path / "s", practice=True, connected={})
    assert again.stopped and again.tick(dt.datetime.now() + dt.timedelta(days=9)) == []
    again.go()
    assert again.commit(p["id"])["status"] == "done" and len(again.practice.data["comments"]) == 2


def test_approval_is_for_what_was_shown(m):
    p = m.propose(goal="note: hello")
    old = p["seal"]
    q = m.edit(p["id"], 0, {"text": "goodbye"})
    with pytest.raises(Refused, match="changed after"):
        m.commit(p["id"], seal=old)
    m.commit(p["id"], seal=q["seal"])
    assert m.apps["desk"].list("note")[0]["text"] == "goodbye"


@pytest.mark.parametrize("fields", [{"title": ""}, {"labels": ["x"]}, {"nope": "x"}, {"title": 5}])
def test_bad_edits(m, fields):
    p = m.propose(goal="note: hello")
    with pytest.raises(Refused):
        m.edit(p["id"], 0, fields)


def test_an_edit_cannot_slip_past_a_rule(m):
    m.add_rule("secret plan", "no", stop=True)
    p = m.propose(goal="note: hello")
    m.edit(p["id"], 0, {"title": "the secret plan"})
    with pytest.raises(Refused, match="rules"):
        m.commit(p["id"])


NOW = dt.datetime(2026, 12, 26, 14, 0)


@pytest.mark.parametrize(
    "goal,kind,want",
    [
        (
            "remind me to call Mum tomorrow at 6pm",
            "task",
            {"title": "Call Mum", "due": "2026-12-27", "time": "18:00"},
        ),
        (
            "Remind me to post the parcel on Monday.",
            "task",
            {"title": "Post the parcel", "due": "2026-12-28"},
        ),
        ("todo: water plants in 2 weeks", "task", {"title": "Water plants", "due": "2027-01-09"}),
        (
            "lunch with Priya on Saturday at noon",
            "event",
            {"title": "Lunch with Priya", "start": "2027-01-02 12:00", "end": "2027-01-02 13:00"},
        ),
        ("meet Sam at 3", "event", {"title": "Meet Sam", "start": "2026-12-26 15:00"}),
        ("schedule dentist 9:30", "event", {"title": "Dentist", "start": "2026-12-27 09:30"}),
        ("note: the blue one is broken", "note", {"title": "The blue one is broken"}),
    ],
)
def test_plain_words(m, goal, kind, want):
    from marley.plain import understand

    w = Rehearsal(m.apps)
    assert understand(goal, w, NOW) and w.changes[0]["kind"] == kind
    assert {k: w.changes[0]["fields"].get(k) for k in want} == want


@pytest.mark.parametrize(
    "goal",
    [
        "what is the meaning of life",
        "meet the deadline",
        "schedule everything",
        "remind me to",
        "mark my words",
        "label 41",
        "book a flight to Rome",
    ],
)
def test_plain_words_does_not_guess(m, goal):
    from marley.plain import understand

    w = Rehearsal(m.apps)
    assert understand(goal, w, NOW) is None and not w.changes


def test_plain_words_on_issues(m):
    p = m.propose(goal="label 44 fragile and paper")
    assert p["changes"][0]["fields"] == {"labels": ["fragile", "paper"]}
    assert m.propose(goal="close #44")["changes"][0]["fields"] == {"state": "closed"}
    with pytest.raises(Refused, match="no GitHub"):
        m.propose(goal="close 999")


def test_your_own_desk_changes_are_links_too(m):
    ref = m.apps["desk"].create("task", {"title": "T"}, "k")
    r = m.do("update", ref, {"done": True})
    m.undo([r["link"]])
    assert not m.apps["desk"].read(ref)["done"]
    with pytest.raises(Refused):
        m.do("update", ISSUE + "41", {"title": "x"})


def test_model_can_only_propose(m, tmp_path):
    turns = [
        {"tool": "list", "input": {"app": "github", "kind": "issue"}},
        {
            "tool": "change",
            "input": {
                "op": "update",
                "target": ISSUE + "41",
                "fields": {"state": "closed"},
                "why": "asked",
            },
        },
        {"tool": "change", "input": {"op": "remove", "target": ISSUE + "41"}},
        {"tool": "shell", "input": {"command": "echo hi > f"}},
        {"tool": "finish", "input": {"summary": "Closed one."}},
    ]
    (tmp_path / "t").write_text("\n".join(map(json.dumps, turns)))
    from marley.planner import Helper

    m.model = Helper(f"cat >/dev/null; head -1 {tmp_path}/t; sed -i 1d {tmp_path}/t")
    before = m.practice.data
    p = m.propose(goal="close the sleigh one")
    assert p["said"] == "Closed one." and len(p["changes"]) == 2 and m.practice.data == before
    assert [s["ok"] for s in p["steps"]] == [True, True, False, True, True]


def test_claude_loop(m):
    from marley.planner import Claude

    script = [
        [
            {
                "type": "tool_use",
                "id": "a",
                "name": "change",
                "input": {
                    "op": "create",
                    "target": "desk:task",
                    "fields": {"title": "Ring"},
                    "why": "w",
                },
            }
        ],
        [{"type": "tool_use", "id": "b", "name": "finish", "input": {"summary": "Added it."}}],
    ]
    sent = []

    def http(method, path, body, headers):
        sent.append(json.loads(json.dumps(body)))
        return {"content": script[len(sent) - 1]}

    m.model = Claude(http)
    p = m.propose(goal="sort out the ringing")
    assert p["said"] == "Added it." and p["changes"][0]["after"]["title"] == "Ring"
    assert sent[1]["messages"][2]["content"][0]["tool_use_id"] == "a"


def test_a_question_gets_answered(m, tmp_path):
    from marley.planner import Helper

    (tmp_path / "t").write_text(
        json.dumps({"tool": "question", "input": {"text": "Which one?", "options": ["A", "B"]}})
        + "\n"
        + json.dumps({"tool": "finish", "input": {"summary": "Right."}})
        + "\n"
    )
    m.model = Helper(f"cat > {tmp_path}/in; head -1 {tmp_path}/t; sed -i 1d {tmp_path}/t")
    p = m.propose(goal="sort it out")
    assert p["status"] == "question" and p["question"]["options"] == ["A", "B"]
    assert (
        m.answer(p["id"], "B")["said"] == "Right."
        and "My answer: B" in (tmp_path / "in").read_text()
    )
    with pytest.raises(Refused):
        m.answer(p["id"], "A")


def test_without_a_model_it_says_what_it_can_do(m):
    assert m.propose(goal="compose a symphony")["status"] == "unsure"
    assert m.propose(goal="tidy up my stale github issues")["recipe"] == "tidy"


def test_mcp_tools_are_permanent_unless_read_only(m):
    from marley.apps.mcp import Mcp

    calls = []

    def http(method, path, body, headers=None, raw=False):
        r = {
            "initialize": {},
            "tools/list": {
                "tools": [{"name": "find", "annotations": {"readOnlyHint": True}}, {"name": "send"}]
            },
            "tools/call": {"content": [{"type": "text", "text": "ok"}]},
        }.get(body["method"], {})
        if body["method"] == "tools/call":
            calls.append(body["params"]["name"])
        return "event: message\ndata: " + json.dumps(
            {"jsonrpc": "2.0", "id": body.get("id"), "result": r}
        ), {"mcp-session-id": "s"}

    m.apps["mail"] = Mcp("mail", "Mail", http)
    w = Rehearsal(m.apps)
    assert w.list("mail", "call", tool="find", q="x")[0]["text"] == "ok"
    with pytest.raises(Refused):
        w.list("mail", "call", tool="send")
    w.change("create", "mail:call", {"tool": "send", "arguments": {}})
    assert w.changes[0]["undo"] == PERMANENT and calls == ["find"]


@pytest.fixture(scope="module")
def cloud():
    p = subprocess.Popen(
        [sys.executable, str(Path(__file__).parent.parent / "scripts/fake_pinecone.py"), "5098"],
        stdout=subprocess.PIPE,
        env={**os.environ, "LAG": "0.2"},
    )
    p.stdout.readline()
    yield "http://127.0.0.1:5098"
    p.kill()


def test_a_rewound_machine_gets_its_memory_back(tmp_path, cloud):
    import shutil

    from marley.memory import Memory

    ns = "n" + str(time.time_ns())
    root = tmp_path / "s"
    a = Marley(root, practice=True, connected={}, cloud=Memory(cloud, ns))
    a.mind.connect()
    do(a, ("create", "desk:note", {"title": "Before"}))
    a.journal.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    shutil.copytree(root, tmp_path / "checkpoint")
    do(
        a,
        ("create", "desk:note", {"title": "Local, after " + "x" * 70000}),
        ("update", ISSUE + "41", {"title": "Outside, after"}),
    )
    a.seal()
    outside = a.practice.data
    head = a.journal.head()
    a.journal.db.close()
    shutil.rmtree(root)
    shutil.copytree(tmp_path / "checkpoint", root)
    b = Marley(root, practice=True, connected={}, cloud=Memory(cloud, ns))
    b.practice.save(outside)
    assert len(b.journal.links()) == 1
    b.after_rewind(b.mind.connect())
    assert b.journal.events()[head[0] - 1]["hash"] == head[1] and b.journal.verify()
    s = [link["status"] for link in b.journal.links().values()]
    assert s == ["done", "rewound", "done"]
    b.undo([list(b.journal.links())[2]])
    assert b.apps["github"].read(ISSUE + "41")["title"].startswith("Sleigh")


def test_no_rewind_when_it_would_forget_other_apps(m):
    from marley.memory import MemoryError_

    do(m, ("update", ISSUE + "41", {"title": "x"}))
    with pytest.raises(MemoryError_):
        m.seal()


def test_learning_works_through_pinecone(tmp_path, cloud):
    from marley.memory import Memory

    m = Marley(
        tmp_path / "s", practice=True, connected={}, cloud=Memory(cloud, "q" + str(time.time_ns()))
    )
    m.mind.connect()
    m.mind.remember("regret", "Close github issue about cookies", reason="no")
    m.mind.push()
    time.sleep(0.4)
    assert m.mind.recall("regret", "Close github issue about cookies")[0]["reason"] == "no"
    assert not m.journal.names("sync/")
