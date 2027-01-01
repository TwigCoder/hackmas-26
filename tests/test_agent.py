import contextlib
import datetime as dt

import pytest

from marley import alert, know, meals, meet, money, outside, receipts, say, solve
from marley.core import Marley
from marley.world import Refused

NOW = dt.datetime(2026, 12, 27, 12, 0)


class Brain:
    name = "Test"

    def __init__(self, **k):
        self.k, self.seen = k, []

    def ask(self, system, text, schema):
        p = set(schema["properties"])
        self.seen.append((p, text))
        key = (
            "questions"
            if "questions" in p
            else "meals"
            if "meals" in p
            else "invite"
            if "invite" in p
            else "scheme"
            if "events" in p
            else "adjust"
            if p == {"reply", "facts", "steps"}
            else "request"
            if "intent" in p
            else "receipt"
            if "shop" in p
            else "subject"
            if "general" in p
            else "outside"
            if "page" in p
            else "needs"
            if "needs" in p
            else "letter"
            if "entries" in p
            else "answer"
        )
        return self.k.get(key) or {
            "meals": [],
            "invite": False,
            "who": [],
            "what": "",
            "events": [],
            "intent": "chat",
            "reply": "",
            "question": "",
            "steps": [],
            "general": False,
            "needs": [],
            "entries": [],
            "known": False,
            "about": "",
            "gist": "",
            "warning": "",
            "answer": "",
            "lines": [],
        }


@pytest.fixture
def m(tmp_path, monkeypatch):
    import time

    real, off = time.time, NOW.replace(tzinfo=dt.timezone.utc).timestamp() + 5 * 3600 - time.time()
    monkeypatch.setattr(time, "time", lambda: real() + off)
    m = Marley(tmp_path / "s", connected={})
    m.clock = lambda *a: NOW
    m.journal.set("lang", "en-US")
    m.journal.set("name", "Pat")
    m.journal.set("zone", "America/New_York")
    return m


def on(m, **k):
    m.journal.set("ai", True)
    m.brain.engine = Brain(**k)
    return m.brain.engine


def facts(m):
    return [(f["who"], f["said"]) for f in know.state(m)]


MEALS = {
    "cost": 38,
    "meals": [
        {
            "date": f"2026-12-{28 + n}" if n < 4 else "2027-01-01",
            "dish": d,
            "minutes": 20,
            "steps": ["Cook it."],
            "buy": [{"name": "Rice", "amount": "1 cup"}, {"name": i, "amount": "1 lb"}],
        }
        for n, (d, i) in enumerate(
            [
                ("Tomato and egg rice", "Eggs"),
                ("Kung pao chicken with peanuts", "Chicken"),
                ("Mapo tofu", "Tofu"),
                ("Beef noodles", "Beef"),
                ("Fried rice", "Peas"),
            ]
        )
    ],
}


@pytest.mark.parametrize(
    "said,got",
    [
        (
            "Priya is vegetarian and loves ramen",
            [("Priya", "Vegetarian"), ("Priya", "Loves ramen")],
        ),
        ("my roommate alex hates mushrooms", [("Alex", "Hates mushrooms")]),
        ("I don't eat pork", [("You", "Doesn’t eat pork")]),
        ("mom can't eat gluten", [("Mom", "Can't eat gluten")]),
    ],
)
def test_what_you_say_about_people_is_kept(m, said, got):
    p = m.propose(said)
    assert (
        facts(m) == got
        and p["said"].startswith("I’ll remember")
        and len(p["learned"]) == len(got)
        and not m.propose(said)["learned"]
    )


@pytest.mark.parametrize(
    "said",
    [
        "I'd like to cancel my gym",
        "do i like tofu?",
        "I like the dentist on tuesday",
        "buy milk",
        "call Sam at 5",
    ],
)
def test_other_things_are_not_facts(said):
    assert know.catch(said) == []


def test_noticed_on_the_way(m):
    m.propose("remind me to call mom tomorrow. i hate mushrooms")
    assert facts(m) == [("You", "Hates mushrooms")] and m.proposals()[0]["learned"]


def test_forgetting(m):
    f = m.propose("Sam likes hiking")["learned"][0]
    m.mind.forget("fact", f["id"])
    assert not know.state(m)


def test_lunch_asks_first_then_does_it(m):
    on(m, meals=MEALS)
    p = m.propose("Plan this week's lunch. I prefer Chinese cuisine.")
    v = {f["id"]: f["value"] for f in p["form"]["fields"]}
    assert (
        p["status"] == "form"
        and p["form"]["meal"] == "lunch"
        and v["like"] == "Chinese"
        and p["learned"]
        and not m.apps["desk"].list("event")
    )
    p = meals.answered(m, p["goal"], {**v, "avoid": "peanuts", "meal": "lunch"}, True)
    ev = m.apps["desk"].list("event")
    assert (
        p["status"] == "done"
        and p["plan"]
        and p["said"] == "Four Chinese lunches, for 1."
        and sorted(e["title"] for e in ev)[0] == "Lunch: Beef noodles"
    )
    assert (
        not any("peanut" in e["title"].lower() for e in ev)
        and "peanut" in " ".join(m.plan_state()["unsure"])
        and sorted(i["title"] for i in m.apps["desk"].list("item"))[-1] == "Tofu, 1 lb"
        and "Rice, 4 cups" in [i["title"] for i in m.apps["desk"].list("item")]
    )
    m.start_over()
    assert (
        not m.apps["desk"].list("event")
        and not m.apps["desk"].list("item")
        and not m.mind.all("regret")
    )
    p = m.propose("plan lunches for the week")
    assert (
        p["status"] == "done"
        and p["assumed"].startswith("Same as last time")
        and "no peanuts" in p["assumed"]
    )


def test_changing_it_in_words(m):
    b = on(m, meals=MEALS)
    m.propose("just plan it: lunches for the week")

    def names():
        return {e["title"] for e in m.apps["desk"].list("event")}

    assert "Lunch: Mapo tofu" in names()
    n = len(names())

    def ask(system, text, schema):
        i = next(
            link.split(" ")[0]
            for link in text.splitlines()
            if "Mapo tofu" in link and link.startswith("e")
        )
        t = next(
            link.split(" ")[0]
            for link in text.splitlines()
            if link.startswith("i") and "Tofu" in link
        )
        return {
            "reply": "Swapped it.",
            "facts": [{"who": "You", "fact": "Hates tofu"}],
            "steps": [
                {
                    "step": "change",
                    "id": i,
                    "kind": "event",
                    "title": "Lunch: Egg drop soup",
                    "notes": "15 minutes\n1. Whisk.",
                },
                {"step": "remove", "id": t, "kind": "item", "title": ""},
                {"step": "add", "kind": "item", "title": "Rice"},
                {
                    "step": "add",
                    "kind": "item",
                    "title": "Corn starch, 1 box",
                    "for": "Egg drop soup",
                },
            ],
        }

    b.ask = ask
    r = m.revise("swap the tofu one, i hate tofu")
    items = [i["title"] for i in m.apps["desk"].list("item")]
    assert (
        "Lunch: Egg drop soup" in names()
        and len(names()) == n
        and "Corn starch, 1 box" in items
        and "Rice" not in items
        and not any("Tofu" in i for i in items)
        and ("You", "Hates tofu") in facts(m)
        and r["links"]
    )
    m.undo(r["links"])
    assert "Lunch: Mapo tofu" in names()
    b.ask = lambda *a, **k: {"reply": "I removed the balloons.", "steps": []}
    assert m.revise("no balloons")["said"] == "The plan is already like that, so nothing changed."
    m.journal.drop("plan")
    with pytest.raises(Refused):
        m.revise("x")


def test_a_plan_with_the_thinking_done(m):
    m.do(
        "create",
        "desk:event",
        {"title": "Class", "start": "2027-01-04 17:00", "end": "2027-01-04 19:00"},
    )
    on(
        m,
        scheme={
            "reply": "Four sessions.",
            "events": [
                {
                    "title": "Study: supply and demand",
                    "date": "2027-01-04",
                    "time": "",
                    "minutes": 90,
                    "notes": "Curves.",
                }
            ],
            "tasks": [
                {"title": "Make a study schedule", "date": "2027-01-02", "notes": ""},
                {"title": "Print the past paper", "date": "2027-01-03", "notes": ""},
            ],
            "items": [],
            "unsure": ["I took it as evenings."],
            "form": [
                {"label": "How many sessions?", "options": ["2", "4"]},
                {"label": "x", "options": []},
            ],
            "facts": [],
        },
    )
    p = m.propose("help me get ready for my econ final on jan 14")
    e = next(e for e in m.apps["desk"].list("event") if "Study" in e["title"])
    assert (
        p["status"] == "done"
        and p["said"] == "Four sessions."
        and e["start"] == "2027-01-04 19:00"
        and [t["title"] for t in m.apps["desk"].list("task")] == ["Print the past paper"]
    )
    s = m.plan_state()
    assert s["unsure"] == ["I took it as evenings."] and [
        f["label"] for f in s["form"]["fields"]
    ] == ["How many sessions?"]


ASKS = {
    "questions": [
        {"ask": "How long each day?", "options": ["1 hour", "2 hours"], "best": "2 hours"},
        {"ask": "x", "options": ["one"], "best": ""},
    ]
}
PARTY = {
    "reply": "Done.",
    "events": [
        {
            "title": "Priya’s party",
            "date": "2027-01-23",
            "time": "18:00",
            "minutes": 180,
            "notes": "",
        }
    ],
    "tasks": [],
    "items": [],
    "unsure": [],
    "form": [],
    "facts": [],
}


def test_every_plan_asks_first(m):
    from marley import server

    b = on(m, questions=ASKS, scheme=PARTY)
    p = m.propose("plan a birthday party for Priya on jan 23")
    assert (
        p["status"] == "form"
        and p["form"]["what"] == "scheme"
        and [(f["label"], f["value"]) for f in p["form"]["fields"]]
        == [("How long each day?", "2 hours")]
        and not m.apps["desk"].list("event")
    )
    code, r = server.answer(
        m,
        None,
        "POST",
        "/api/plan",
        {
            "what": "scheme",
            "goal": p["goal"],
            "answers": {"How long each day?": "1 hour"},
            "remember": True,
        },
    )
    assert (
        code == 200
        and r["status"] == "done"
        and m.apps["desk"].list("event")
        and "1 hour" in b.seen[-1][1]
        and m.journal.get("prefs/plans") == {"How long each day?": "1 hour"}
    )
    m.start_over()
    m.propose("plan a birthday party for Sam on jan 30")
    assert "How long each day? 1 hour" in b.seen[-1][1]


def test_amounts_add_up():
    assert (
        meals.added(["1 lb", "1 lb"]) == ["2 lb"]
        and meals.added(["1 pack", "1 pack", "1/2 cup"]) == ["2 packs", "0.5 cup"]
        and meals.added(["a pinch", "a pinch"]) == ["a pinch"]
    )


def test_cleaning_up_the_list(m):
    assert m.propose("clean up my to do list")["said"] == "Nothing to clean up. 0 to-dos left."
    for t, d in (
        ("Call the bank", "2026-12-20"),
        ("Buy a card", ""),
        ("Buy a card", ""),
        ("Book a haircut", "2026-12-30"),
    ):
        m.do("create", "desk:task", {"title": t, "due": d})
    p = m.propose("clean up my to do list")
    assert (
        p["status"] == "done"
        and p["said"]
        == "I took off 1 that was there twice and moved Call the bank to today. 3 to-dos left."
        and {t["due"] for t in m.apps["desk"].list("task")} == {"2026-12-27", "", "2026-12-30"}
    )


def test_a_week_covers_the_to_dos(m):
    m.do("create", "desk:task", {"title": "Finish CS lab", "due": "2026-12-30"})
    on(m, scheme={**PARTY, "events": []})
    m.propose("just plan my week")
    e = m.apps["desk"].list("event")
    assert [x["title"] for x in e] == ["Finish CS lab"] and e[0]["start"][:10] <= "2026-12-30"


@pytest.mark.parametrize(
    "said,day",
    [
        ("a 5k by march", "2027-03-01"),
        ("ece midterm jan 20 and cs final jan 22", "2027-01-22"),
        ("train for 6 weeks", "2027-02-07"),
        ("a party", None),
    ],
)
def test_the_last_day_named(said, day):
    from marley import ai

    assert ai.until(said, NOW.date()) == (dt.date.fromisoformat(day) if day else None)


@pytest.mark.parametrize(
    "said,got",
    [
        ("plan dinner with priya this week", "plan dinner with Priya this week"),
        ("plan dinner with chicken this week", "plan dinner with chicken this week"),
        ("plan lunch with priya and sam friday", "plan lunch with Priya and Sam friday"),
        ("find a time for coffee with my mom", "find a time for coffee with my mom"),
    ],
)
def test_names_without_capitals(m, said, got):
    assert meet.named(m, said) == got


def test_answers_dont_turn_it_into_dinner(m):
    on(m, scheme=PARTY, meals=MEALS)
    assert (
        m.propose(
            "plan a trip to chicago this weekend\n\nDetails:\n- Plan dinners for the week?: Yes",
            straight=True,
        )["said"]
        == "Done."
    )


def test_long_plans_reach_the_end(m):
    b = on(m)

    def day(n):
        return str(dt.date(2026, 12, 28) + dt.timedelta(days=n))

    n = [0]

    def ask(system, text, schema):
        n[0] += 1
        a = 14 * (n[0] - 1)
        return {
            **PARTY,
            "until": "2027-02-07",
            "events": [
                {
                    "title": "Run",
                    "date": day(a + k),
                    "time": "08:00",
                    "minutes": 30,
                    "notes": f"Run {a + k}",
                }
                for k in (1, 3, 6, 9, 13)
            ],
        }

    b.ask = ask
    m.propose("just plan my training for a 5k")
    ev = m.apps["desk"].list("event")
    assert (
        n[0] == 3
        and len(ev) == 15
        and max(e["start"] for e in ev) >= "2027-02-01"
        or print(sorted(e["start"] for e in ev))
    )


def test_shopping_isnt_also_a_to_do(m):
    on(
        m,
        scheme={
            **PARTY,
            "tasks": [{"title": "Buy groceries", "date": "2027-01-22", "notes": ""}],
            "items": [{"title": "Rice, 1 bag", "for": ""}],
        },
    )
    m.propose("just plan the party")
    assert not m.apps["desk"].list("task") and m.apps["desk"].list("item")


def test_no_questions_when_told(m):
    on(m, questions=ASKS, scheme=PARTY)
    assert m.propose("just plan a birthday party for Priya on jan 23")["status"] == "done"


def test_two_spends_in_one_go(m):
    m.propose("i spent 30 on gas and 12 on lunch")
    p = m.proposals()[0]
    assert [(c["fields"]["title"], c["fields"]["amount"]) for c in p["changes"]] == [
        ("Gas", 30.0),
        ("Lunch", 12.0),
    ]


def test_texting_someone_is_a_to_do(m):
    on(
        m,
        request={
            "intent": "do",
            "reply": "",
            "question": "",
            "steps": [
                {
                    "step": "add",
                    "kind": "person",
                    "title": "Priya",
                    "name": "Priya",
                    "birthday": "12-28",
                    "date": "2026-12-28",
                }
            ],
        },
    )
    m.propose("text priya happy birthday tomorrow")
    c = m.proposals()[0]["changes"][0]
    assert (
        c["kind"] == "task"
        and c["fields"]["title"] == "Text priya happy birthday"
        and c["fields"]["due"] == "2026-12-28"
    )


def test_somewhere_to_eat_near_me(town):
    f = solve.answer(town, "find a cheap place to eat near me", [])
    assert f["nearby"] and f["how"] == "outside" and f["town"] == "Champaign"


def test_show_me_first_still_waits(m):
    m.journal.set("first", False)
    on(m, meals=MEALS)
    assert m.propose("just plan it: lunches for the week")["status"] == "waiting" and not m.apps[
        "desk"
    ].list("event")


TOWN = {"name": "Champaign", "area": "Illinois", "lat": 40.11, "lon": -88.24}


def P(name, cuisine, miles, **k):
    return {
        "name": name,
        "cuisine": cuisine,
        "vegetarian": "",
        "vegan": "",
        "halal": "",
        "kosher": "",
        "gluten": "",
        "hours": "Mo-Su 11:00-22:00",
        "phone": "",
        "site": "",
        "street": "",
        "chain": False,
        "miles": miles,
        **k,
    }


SPOTS = [
    P("Steak Barn", "steak house", 0.2),
    P("Ramen Place", "japanese ramen", 1.0, vegetarian="yes"),
    P("Closed Noodles", "japanese ramen", 0.1, vegetarian="yes", hours="Mo-Fr 09:00-14:00"),
    P("Curry House", "indian", 1.5),
]
INVITE = {
    "invite": True,
    "who": ["Priya"],
    "what": "eat out",
    "date": "",
    "time": "",
    "until": "",
    "place": "",
    "facts": [],
}


@pytest.fixture
def town(m, monkeypatch):
    m.journal.set("town", TOWN)
    monkeypatch.setattr(outside, "places", lambda t, k: SPOTS)
    return m


def test_a_friend_wants_to_eat_out(town):
    m = town
    m.propose("Priya is vegetarian and loves ramen")
    m.do(
        "create",
        "desk:event",
        {"title": "Class", "start": "2026-12-28 18:00", "end": "2026-12-28 20:00"},
    )
    on(m, invite=INVITE)
    p = m.give("Pasted", "Priya: hey lets eat out this week!")
    x = meet.state(m)[0]
    e = next(e for e in m.apps["desk"].list("event") if "Priya" in e["title"])
    assert (
        p["meet"] == x["id"]
        and x["start"] == "2026-12-29 18:30"
        and x["place"] == "Ramen Place"
        and "Closed Noodles" not in [s["name"] for s in x["places"]]
        and e["notes"] == "Not agreed yet."
        and x["reply"]
        == "Hey Priya! I'd love to. How about Tuesday at 6:30pm at Ramen Place? It has vegetarian food. Wednesday works for me too."
    )
    assert (
        x["looked"]
        and any("Priya: " in w for w in x["why"])
        and any("not Priya" in u for u in x["unsure"])
    )
    y = meet.change(m, x["id"], start=x["times"][1]["start"], place="Curry House")
    e = m.apps["desk"].read(x["ref"])
    assert (
        e["start"] == "2026-12-30 18:30"
        and e["place"] == "Curry House"
        and "Wednesday" in y["reply"]
        and len([e for e in m.apps["desk"].list("event") if "Priya" in e["title"]]) == 1
    )
    meet.change(m, x["id"], do="agreed")
    assert m.apps["desk"].read(x["ref"])["notes"] == "" and not meet.state(m)


def test_what_is_not_known_is_said(m):
    on(m, invite=INVITE)
    m.give("Pasted", "Sam: wanna grab dinner?")
    x = meet.state(m)[0]
    assert (
        not x["places"]
        and any("town" in u for u in x["unsure"])
        and any("I don’t know what Priya likes" in u for u in x["unsure"])
    )


def test_asking_for_it_yourself(town):
    p = town.propose("plan dinner with Priya next week")
    assert p["status"] == "form" and p["form"]["what"] == "meet" and not meet.state(town)
    assert "when" not in [f["id"] for f in p["form"]["fields"]]
    p = meet.answered(town, p["goal"], {"What kind of food?": "Anything"})
    x = meet.state(town)[0]
    assert p["status"] == "meet" and x["who"] == ["Priya"] and x["start"][:10] == "2026-12-28"


def test_an_official_event_is_not_an_invitation(m):
    on(m, invite={"invite": False, "who": [], "what": ""})
    m.give("Pasted", "Join us for the career fair on January 20!")
    assert not meet.state(m)


def test_dropping_it(town):
    town.propose("find a time for coffee with Sam this week")
    x = meet.state(town)[0]
    meet.change(town, x["id"], do="drop")
    assert not town.apps["desk"].list("event")


R = "TARGET\n1200 N Neil St\n12/24/2026\n\nWhole milk 1 gal   3.49\n2 x Eggs large   7.98\nPaper towels   12.50\nSUBTOTAL  23.97\nTAX 1.20\nTOTAL $25.17\nVISA ****1234  25.17\nThank you for shopping"
CSV = "Date,Description,Amount\n12/24/2026,TARGET 00012 CHAMPAIGN IL,-25.17\n12/25/2026,NETFLIX.COM,-15.49\n12/20/2026,OPEN 1,-1.00\n12/26/2026,CLOSE 1,-1.00"


def total(m):
    return money.summary(m)["months"]["2026-12"]["total"]


def test_a_receipt_then_the_statement(m):
    p = m.give("photo.txt", R)
    assert (
        "3 things, $25.17" in p["said"]
        and total(m) == 25.17
        and [i["name"] for i in money.payments(m)[0]["items"]]
        == ["Whole milk 1 gal", "Eggs large", "Paper towels"]
    )
    assert m.give("photo.txt", R)["said"].startswith("I already have")
    m.give("bank.csv", CSV)
    assert (
        total(m) == 42.66
        and receipts.state(m)[0]["bank"].startswith("Target")
        and len([r for r in money.payments(m) if r.get("items")]) == 1
    )


def test_the_statement_then_a_receipt(m):
    m.give("bank.csv", CSV)
    t = total(m)
    p = m.give("photo.txt", R)
    assert total(m) == t and "counted once" in p["said"] and not m.apps["desk"].list("spend")


def test_something_you_had_already_said(m):
    m.do(
        "create",
        "desk:spend",
        {
            "title": "Target run",
            "amount": 25.17,
            "currency": "$",
            "date": "2026-12-24",
            "group": "Shopping",
        },
    )
    assert "already told me" in m.give("photo.txt", R)["said"] and total(m) == 25.17


def test_cash_still_counts(m):
    m.give("bank.csv", CSV)
    t = total(m)
    m.give(
        "x.txt",
        R.replace("VISA ****1234  25.17", "CASH 30.00\nCHANGE 4.83").replace(
            "TARGET", "CORNER SHOP"
        ),
    )
    assert round(total(m) - t, 2) == 25.17


def test_two_the_same_are_two(m):
    m.give("bank.csv", CSV + "\n12/25/2026,TARGET 00012 CHAMPAIGN IL,-25.17")
    m.give("a.txt", R)
    m.give(
        "b.txt",
        R.replace("Whole milk 1 gal", "Oat milk")
        .replace("12/24", "12/25")
        .replace("Paper towels", "Napkins"),
    )
    assert len({r["receipt"] for r in money.payments(m) if r.get("receipt")}) == 2


@pytest.mark.parametrize(
    "q,a",
    [
        ("what did I buy at target", "Eggs large $7.98"),
        ("how much was the milk", "Whole milk 1 gal: $3.49 at Target"),
        ("when did i last buy eggs", "Eggs large"),
    ],
)
def test_asking_about_them(m, q, a):
    m.give("photo.txt", R)
    assert a in solve.answer(m, q, [])["answers"][0]["said"]


@pytest.mark.parametrize(
    "t",
    [
        "Your statement is ready.\nTotal due: $318.22\nPayment due date: January 22, 2027",
        "Dear families,\n\nThe trip costs $12.00. Total $12.00.",
        "Rent is $900.00 due January 3.",
    ],
)
def test_a_bill_is_not_a_receipt(t):
    assert not receipts.looks(t)


def test_made_up_prices_are_ignored(m):
    on(
        m,
        receipt={
            "shop": "Target",
            "date": "2026-12-24",
            "total": 99.0,
            "items": [
                {"name": "Whole milk", "price": 3.49, "n": 1},
                {"name": "Television", "price": 400.0, "n": 1},
            ],
        },
    )
    m.give("p.txt", R)
    r = receipts.all_(m)[0]
    assert r["total"] == 25.17 and [i["name"] for i in r["items"]] == ["Whole milk"]


def test_an_alert_on_one_thing(m):
    m.mail = lambda *a, **k: {}
    m.journal.set("post", {"inbox": "a@x", "to": "p@x"})
    m.do(
        "create",
        "desk:bill",
        {"title": "Rent", "amount": 850, "currency": "$", "due": "2027-01-01", "every": "month"},
    )
    m.do(
        "create",
        "desk:event",
        {"title": "Dentist", "start": "2027-01-05 09:00", "end": "2027-01-05 10:00"},
    )
    m.do("create", "desk:task", {"title": "Return library books", "due": "2027-01-04"})
    assert (
        m.propose("email me 2 days before rent is due")["said"]
        == "I’ll email you 2 days before Rent."
        and m.propose("remind me the day before the dentist")["said"].endswith(
            "1 day before Dentist."
        )
        and "3 hours" in m.propose("alert me 3 hours before my dentist appointment")["said"]
    )
    up = {x[2]: x for x in alert.upcoming(m)}
    assert (
        up["Rent"][0] == dt.datetime(2026, 12, 30, 9)
        and "$850.00, is due on" in up["Rent"][3]
        and up["9am: Dentist"][0] == dt.datetime(2027, 1, 5, 6)
        and "Return library books" not in up
    )
    r = next(e for e in m.apps["desk"].list("event"))
    m.do("update", r["ref"], {"alert": "none"})
    assert not any("Dentist" in x[2] for x in alert.upcoming(m)) and alert.get(m)["lead"] == 60


def test_everything_is_still_everything(m):
    m.propose("message me 30 minutes before everything on my calendar")
    assert alert.get(m)["lead"] == 30


def test_outside_is_always_labelled(m, monkeypatch):
    monkeypatch.setattr(
        outside,
        "wiki",
        lambda s: [
            {
                "title": "Paris",
                "url": "https://en.wikipedia.org/wiki/Paris",
                "text": "Paris is the capital of France.",
            }
        ],
    )
    on(
        m,
        subject={"general": True, "subject": "capital of France"},
        outside={"known": True, "answer": "Paris.", "page": 1},
    )
    r = solve.answer(m, "whats the capital of france", [])
    assert (
        r["outside"]["said"] == "Paris."
        and r["outside"]["from"] == "Wikipedia"
        and r["how"] == "outside"
    )
    on(m, subject={"general": False, "subject": "my rent"})
    assert "outside" not in solve.answer(m, "how much is my rent", [])


@pytest.mark.parametrize(
    "h,t,a",
    [
        ("Mo-Fr 11:00-15:00, 17:00-22:00; Sa 11:00-22:00", "2026-12-28 18:30", True),
        ("Mo-Fr 11:00-15:00, 17:00-22:00", "2026-12-28 16:00", False),
        ("Mo off; Tu-Su 11:00-21:00", "2026-12-28 12:00", False),
        ("Fr-Mo 17:00-02:00", "2026-12-27 23:00", True),
        ("sunrise-sunset", "2026-12-27 12:00", None),
        ("", "2026-12-27 12:00", None),
        ("Mo-Su 11:00-22:00", "2026-12-27 21:45", False),
    ],
)
def test_opening_hours(h, t, a):
    assert outside.open_at(h, dt.datetime.fromisoformat(t)) is a


def test_an_invitation_with_a_time_and_place_is_already_settled(m):
    on(
        m,
        invite={**INVITE, "who": ["mom"], "date": "2027-01-03", "time": "18:00"},
        letter={
            "about": "Dinner",
            "gist": "",
            "warning": "",
            "entries": [
                {
                    "kind": "event",
                    "title": "Dinner at mom's",
                    "date": "2027-01-03",
                    "time": "18:00",
                    "quote": "come over for dinner sunday at 6",
                }
            ],
        },
    )
    m.give("Pasted", "mom: can you come over for dinner sunday at 6?")
    assert not meet.state(m) and [e["title"] for e in m.apps["desk"].list("event")] == [
        "Dinner at mom's"
    ]


def test_one_evening_not_two(town):
    on(
        town,
        invite={**INVITE, "who": ["marcus"], "what": "bowling", "date": "2027-01-02"},
        letter={
            "about": "Bowling",
            "gist": "",
            "warning": "",
            "entries": [
                {
                    "kind": "event",
                    "title": "Go bowling",
                    "date": "2027-01-02",
                    "time": "",
                    "quote": "wanna go bowling saturday",
                }
            ],
        },
    )
    town.give("Pasted", "yo wanna go bowling saturday?")
    assert [e["title"] for e in town.apps["desk"].list("event")] == [
        "Bowling with Marcus"
    ] and meet.state(town)[0]["start"] == "2027-01-02 18:30"


def test_a_friend_who_needs_cheap(town):
    town.propose("Priya can't afford fancy places")
    on(town, invite=INVITE)
    town.give("Pasted", "Priya: lets eat out")
    assert "cheap" in meet.state(town)[0]["unsure"][0]


def test_an_invitation_by_email(m, town):
    from marley import mailbox
    from tests.test_mailbox import Post

    m.mail = Post()
    mailbox.open_box(m)
    mailbox.put(m, to="pat@home.example")
    on(m, invite=INVITE)
    m.mail.get("Priya <priya@x.example>", "food?", "hey lets eat out this week!")
    mailbox.check(m, 0)
    x = meet.state(m)[0]
    s = m.mail.sent[-1]
    assert (
        "Priya wants to meet up" in s["subject"]
        and x["reply"] in s["text"]
        and "OpenStreetMap" in s["text"]
        and s["to"] == ["pat@home.example"]
    )
    assert x["wait"] and not m.apps["desk"].list("event") and "new to me" in s["text"]
    meet.change(m, x["id"], start=x["times"][0]["start"])
    assert len(m.apps["desk"].list("event")) == 1


def test_one_big_request_doesnt_change_the_others():
    from marley import ai

    seen = []

    def http(method, path, body, timeout=0):
        seen.append("responseJsonSchema" in body["generationConfig"])
        if len(seen) < 3:
            raise ai.Unreachable(
                "answered 400: The specified schema produces a constraint that has too many states",
                400,
            )
        return {"candidates": [{"content": {"parts": [{"text": "{}"}]}}]}

    g = ai.Gemini(http)
    g.ask("s", "t", ai.obj({"a": ai.txt()}))
    g.ask("s", "t", ai.obj({"a": ai.txt()}))
    assert seen == [True, True, False, True] and g.form == 0


def test_a_plan_never_says_its_booked(m):
    on(
        m,
        scheme={
            **PARTY,
            "reply": "I have picked a lovely restaurant and reserved it.",
            "events": [
                {
                    **PARTY["events"][0],
                    "notes": "A table for 10 has been requested. Bring the cake.",
                }
            ],
            "unsure": ["I chose an Italian place.", "I took it as 10 guests."],
        },
    )
    p = m.propose("just plan mom's birthday")
    assert (
        p["said"] == "Here’s the plan."
        and m.apps["desk"].list("event")[0]["notes"] == "Bring the cake."
        and m.plan_state()["unsure"] == ["I took it as 10 guests."]
    )


@pytest.mark.parametrize(
    "said,a,b",
    [
        ("a picnic next week after tuesday", "2026-12-30", "2027-01-03"),
        ("this weekend", "2027-01-02", "2027-01-03"),
        ("before friday", "2026-12-27", "2026-12-31"),
        ("on thursday if it's dry", "2026-12-31", "2026-12-31"),
        ("a dry day", "2026-12-27", "2027-01-05"),
        ("next week from wednesday", "2026-12-30", "2027-01-03"),
    ],
)
def test_which_days_they_mean(said, a, b):
    from marley import fit

    assert [str(d) for d in fit.span(said, NOW.date())] == [a, b]


def _sky(monkeypatch, odds):
    from marley import ahead

    rows = [
        {
            "day": str(NOW.date() + dt.timedelta(days=n)),
            "kind": "rain" if o >= 40 else "clear",
            "hi": "50°F",
            "lo": "40°F",
            "odds": o,
            "wet": "",
        }
        for n, o in enumerate(odds)
    ]
    t = [f"{r['day']}T{h:02d}:00" for r in rows for h in range(24)]
    monkeypatch.setattr(
        ahead,
        "hours",
        lambda m: {
            "time": t,
            "temperature_2m": [10] * len(t),
            "apparent_temperature": [9] * len(t),
            "precipitation_probability": [r["odds"] for r in rows for _ in range(24)],
            "precipitation": [0] * len(t),
            "weather_code": [0] * len(t),
            "wind_gusts_10m": [5] * len(t),
        },
    )
    monkeypatch.setattr(ahead, "days", lambda m, h, n=8: rows)


PICNIC = {
    **PARTY,
    "reply": "I have put together a sunny picnic.",
    "events": [
        {
            "title": "Family picnic",
            "date": "2026-12-28",
            "time": "18:00",
            "minutes": 120,
            "notes": "Menu: egg sandwiches. It will be sunny.",
        }
    ],
    "tasks": [{"title": "Pack the basket", "date": "2027-01-03", "notes": ""}],
    "items": [{"title": f"Thing {n}", "for": ""} for n in range(6)],
    "unsure": ["I assumed Wednesday will be the first dry day.", "I took it as 4 people."],
}
ASK_PICNIC = "Create a plan for a picnic next week after Tuesday the first day it won't rain."


def test_a_picnic_on_the_first_dry_free_day(m, monkeypatch):
    m.journal.set("town", TOWN)
    _sky(monkeypatch, [0, 0, 0, 80, 10, 5, 0, 0, 0, 0])
    m.do(
        "create",
        "desk:event",
        {"title": "Work", "start": "2026-12-31 08:00", "end": "2026-12-31 18:00"},
    )
    m.do(
        "create",
        "desk:event",
        {"title": "Lunch with Sam", "start": "2027-01-01 12:00", "end": "2027-01-01 13:00"},
    )
    on(m, scheme=PICNIC)
    p = m.propose(ASK_PICNIC, straight=True)
    e = next(e for e in m.apps["desk"].list("event") if "picnic" in e["title"])
    s = " ".join(m.plan_state()["checked"])
    assert (
        e["start"] == "2027-01-01 13:00"
        and p["said"] == "Family picnic: Friday, January 1 at 1pm."
        and "80% chance of rain" in s
        and "no room" in s
        and "first dry day you’re free" in s
        and "sunny" not in e["notes"]
    )
    assert (
        m.plan_state()["unsure"] == ["I took it as 4 people."]
        and m.apps["desk"].list("task")[0]["due"] <= "2027-01-01"
    )


def test_no_dry_day_says_so(m, monkeypatch):
    m.journal.set("town", TOWN)
    _sky(monkeypatch, [90, 90, 90, 90, 70, 60, 80, 90])
    on(m, scheme=PICNIC)
    m.propose(ASK_PICNIC, straight=True)
    s = " ".join(m.plan_state()["checked"])
    assert (
        "No day is likely to stay dry" in s
        and "Friday" in s
        and m.apps["desk"].list("event")[0]["start"][:10] == "2027-01-01"
    )


def test_no_town_asks_for_it(m):
    on(m, questions=ASKS, scheme=PICNIC)
    p = m.propose(ASK_PICNIC)
    assert p["form"]["fields"][0]["id"] == "town"
    m.propose(ASK_PICNIC, straight=True)
    assert "I don’t know your town" in m.plan_state()["checked"][0]


def test_a_plan_keeps_clear_of_what_is_on(m):
    m.do(
        "create",
        "desk:event",
        {"title": "Soccer", "start": "2027-01-23 17:00", "end": "2027-01-23 19:00"},
    )
    on(m, scheme=PARTY)
    m.propose("just plan the party")
    e = next(e for e in m.apps["desk"].list("event") if "party" in e["title"])
    assert (
        not (e["start"] < "2027-01-23 19:00" and e["end"] > "2027-01-23 17:00")
        and "because you have Soccer" in m.plan_state()["checked"][0]
    )


def test_a_time_they_gave_stays(m):
    m.do(
        "create",
        "desk:event",
        {"title": "Soccer", "start": "2027-01-23 17:00", "end": "2027-01-23 19:00"},
    )
    on(m, scheme=PARTY)
    m.propose("just plan the party at 6pm")
    assert (
        any(e["start"] == "2027-01-23 18:00" for e in m.apps["desk"].list("event"))
        and "overlaps Soccer" in m.plan_state()["checked"][0]
    )


def test_what_a_new_time_overlaps(m):
    from marley import fit

    m.do(
        "create",
        "desk:event",
        {
            "title": "Soccer",
            "start": "2026-12-28 15:00",
            "end": "2026-12-28 16:00",
            "every": "week",
        },
    )
    m.do(
        "create",
        "desk:event",
        {"title": "Dentist", "start": "2026-12-28 15:30", "end": "2026-12-28 16:30"},
    )
    ref = next(e["ref"] for e in m.apps["desk"].list("event") if e["title"] == "Dentist")
    x = fit.clash(m, "2027-01-04 15:15", "2027-01-04 16:00", ref)
    assert (
        [w["title"] for w in x["with"]] == ["Soccer"]
        and x["free"] == "16:00"
        and not fit.clash(m, "2026-12-28 16:00", "2026-12-28 17:00", ref)["with"]
    )


def test_places_nobody_mentioned_are_left_out(m):
    on(
        m,
        scheme={
            **PARTY,
            "events": [
                {
                    "title": "Half day hike at Eagle Peak Loop",
                    "date": "2027-01-02",
                    "time": "09:00",
                    "minutes": 240,
                    "place": "Eagle Peak",
                    "notes": "",
                },
                {
                    "title": "Picnic at Hessel Park",
                    "date": "2027-01-03",
                    "time": "13:00",
                    "minutes": 60,
                    "place": "Hessel Park",
                    "notes": "",
                },
            ],
        },
    )
    m.propose("just plan a hike this weekend and a picnic at hessel park")
    assert {(e["title"], e["place"]) for e in m.apps["desk"].list("event")} == {
        ("Half day hike", ""),
        ("Picnic at Hessel Park", "Hessel Park"),
    }


def test_a_cold_picnic_says_when_its_warmer(m, monkeypatch):
    from marley import ahead, fit

    m.journal.set("town", TOWN)
    _sky(monkeypatch, [0] * 9)
    h = ahead.hours(m)
    h["temperature_2m"] = [16 if t.startswith("2027-01-01") else 5 for t in h["time"]]
    monkeypatch.setattr(ahead, "hours", lambda m: h)
    s = " ".join(fit.pick(m, ASK_PICNIC, [])["said"])
    assert "dress warmly" in s and "Friday, January 1 is dry too" in s and "move it to Friday" in s


def test_a_reply_of_the_wrong_shape_does_no_harm(m):
    from marley.ai import arr, obj, shaped, txt

    want = obj(
        {
            "n": {"type": "integer"},
            "yes": {"type": "boolean"},
            "kind": txt(enum=["a", "b"]),
            "rows": arr(obj({"t": txt()})),
        }
    )
    assert shaped(
        {
            "n": "12",
            "yes": "true",
            "kind": " A",
            "rows": [{"t": 5}, "x", None, {"t": "\u202ehi\x00"}],
            "extra": 1,
        },
        want,
    ) == {"n": 12, "yes": True, "kind": "a", "rows": [{"t": "5"}, {"t": "hi"}]}
    assert (
        shaped({"n": float("nan"), "yes": "maybe", "kind": "z", "rows": 7}, want) == {}
        and shaped([], want) is None
    )
    for reply in (
        {"intent": "do", "steps": 7, "facts": 1.5, "form": True},
        {"intent": ["do"], "steps": [None, 3]},
        ["x"],
        "hello",
        {
            "intent": "do",
            "steps": [{"step": "add", "kind": "person", "title": "Jo", "date": "2027-02-30"}],
        },
    ):
        on(m, request=reply, steps=reply)
        m.brain.engine.ask = lambda *a, r=reply: r
        with contextlib.suppress(Refused):
            assert not (
                m.propose("vets tuesday, and it's jo's birthday, sort it out").get("results") or []
            )


def test_the_same_thing_twice_in_one_plan(m):
    from marley.ai import _onlist
    from marley.world import Rehearsal

    w = Rehearsal(m.apps)
    w.change("create", "desk:item", {"title": "Eggs, 6"})
    assert _onlist(w, "eggs")


def test_running_out_of_ai_says_so(m):
    from marley import ai

    on(m)
    m.journal.set("ai_used", {str(m.clock().date()): ai.A_DAY})
    p = m.propose("sort out the thing with the bins, you know")
    assert (
        p["status"] == "unsure"
        and p["busy"]
        and "used all of today’s AI" in p["said"]
        and "free Gemini key" in p["said"]
    )
    assert "used all of today" in solve.answer(m, "what did the neighbor want again?", [])["told"]
    m.journal.set("ai_used", {})
    for why, said in (
        ("The day's allowance is used up", "has run out for today"),
        ("Quota exceeded: requests per day", "has run out for today"),
        ("and this minute's share is used up", "A lot of people"),
        ("Everything was busy a moment ago", "Try again in a minute"),
    ):

        def ask(*a, w=why):
            raise ai.Away(w)

        m.brain.engine.ask = ask
        p = m.propose("sort out the thing with the bins, you know")
        assert p["busy"] and said in p["said"], p
    assert m.propose("buy milk")["status"] == "waiting"
