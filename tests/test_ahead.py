import datetime as dt

import pytest

from marley import ahead, mailbox, papers, remind
from marley.core import Marley
from marley.world import Refused

NOW = dt.datetime(2026, 12, 28, 9, 0)


def sky(wet=(), **over):
    t = [dt.datetime(2026, 12, 28) + dt.timedelta(hours=n) for n in range(192)]
    w = [(x.day, x.hour) in wet for x in t]
    d = {
        "time": [f"{x:%Y-%m-%dT%H:%M}" for x in t],
        "temperature_2m": [10] * 192,
        "apparent_temperature": [9] * 192,
        "precipitation_probability": [80 if x else 5 for x in w],
        "precipitation": [1.5 if x else 0 for x in w],
        "weather_code": [63 if x else 0 for x in w],
        "wind_gusts_10m": [20] * 192,
    }
    return {
        **d,
        **{k: [v if x else o for x, o in zip(w, d[k], strict=False)] for k, v in over.items()},
    }


TOWNS = [
    {
        "name": "Springfield",
        "admin1": "Missouri",
        "country": "United States",
        "country_code": "US",
        "latitude": 37.2,
        "longitude": -93.3,
        "population": 166810,
    },
    {
        "name": "Springfield",
        "admin1": "Illinois",
        "country": "United States",
        "country_code": "US",
        "latitude": 39.8,
        "longitude": -89.6,
        "population": 114230,
    },
]


@pytest.fixture
def m(tmp_path, monkeypatch):
    m = Marley(tmp_path / "s", connected={})
    m.clock = lambda: NOW
    m.journal.set("lang", "en-US")
    m.sky = sky()
    m.asked = []
    ahead._kept.clear()

    def get(url, **q):
        m.asked.append(q)
        return (
            {"results": TOWNS if q["name"] == "Springfield" else []}
            if url == ahead.PLACES
            else {"hourly": m.sky}
        )

    monkeypatch.setattr(ahead, "_get", get)
    m.journal.set("town", {"name": "Austin", "area": "Texas", "lat": 30.27, "lon": -97.74})
    return m


def ev(m, title, start, end, **k):
    return m.do("create", "desk:event", {"title": title, "start": start, "end": end, **k})


def kinds(m):
    return [a["kind"] for a in ahead.notes(m)]


def test_rain_on_a_match(m):
    m.sky = sky({(29, 16)})
    ev(m, "Soccer practice", "2026-12-29 16:00", "2026-12-29 17:00")
    ev(m, "Dentist", "2026-12-29 16:00", "2026-12-29 16:30", place="High Street")
    ahead.look(m)
    a = next(a for a in ahead.notes(m) if a["kind"] == "weather")
    assert (
        a["text"] == "Soccer practice tomorrow at 4pm: rain likely (80% chance)."
        and "umbrella" in a["note"]
        and kinds(m).count("weather") == 1
    )
    assert a["do"][0]["fields"] == {
        "title": "Pack an umbrella and a rain jacket for Soccer practice",
        "due": "2026-12-29",
        "time": "15:00",
    } and not any("write" in d for d in a["do"])
    ahead.seen(m, a["key"])
    assert "weather" not in kinds(m)


def test_dry_weather_and_things_far_off_say_nothing(m):
    m.sky = sky({(30, 9), (2, 16)})
    ev(m, "Soccer practice", "2026-12-29 16:00", "2026-12-29 17:00")
    ev(m, "Soccer game", "2027-01-02 16:00", "2027-01-02 17:00")
    ahead.look(m)
    assert kinds(m) == []


def test_a_storm_is_worth_checking(m):
    m.sky = sky({(29, 16)}, weather_code=95)
    ev(m, "Picnic", "2026-12-29 15:00", "2026-12-29 18:00")
    ev(m, "Dentist", "2026-12-29 16:00", "2026-12-29 17:00")
    ahead.look(m)
    p, d = sorted(
        (a for a in ahead.notes(m) if a["kind"] == "weather"), key=lambda a: a["text"], reverse=True
    )
    assert (
        "thunderstorms" in p["text"]
        and "still on" in p["note"]
        and [x["label"] for x in p["do"]][1:]
        == ["Ask if it’s still on", "Move it to Wednesday, it looks dry"]
    )
    assert d["note"] == "Allow extra time to get there."


def test_moving_it_takes_the_warning_away(m):
    m.sky = sky({(29, 16)})
    ev(m, "Soccer", "2026-12-29 16:00", "2026-12-29 17:00")
    ahead.look(m)
    assert "weather" in kinds(m)
    m.do(
        "update",
        m.apps["desk"].list("event")[0]["ref"],
        {"start": "2026-12-30 16:00", "end": "2026-12-30 17:00"},
    )
    assert "weather" not in kinds(m)
    n = len(m.asked)
    ahead.look(m)
    assert "weather" not in kinds(m) and len(m.asked) == n
    m.do(
        "update",
        m.apps["desk"].list("event")[0]["ref"],
        {"allday": True, "start": "2026-12-29 00:00", "end": "2026-12-29 23:59"},
    )
    ahead.look(m)
    a = ahead.notes(m)[0]
    assert a["text"].startswith("Soccer tomorrow: rain") and a["do"][0]["fields"]["time"] == ""


def test_the_ai_judges_but_never_supplies_figures(m):
    class E:
        name = "Test"

        def ask(self, system, text, schema):
            self.text = text
            return {
                "plans": [
                    {
                        "plan": 1,
                        "out": True,
                        "bring": ["Spare socks", "Rain hat", "99 towels"],
                        "rethink": False,
                    }
                ]
            }

    e = E()
    m.brain.engine = e
    m.sky = sky({(29, 16)})
    ev(m, "Leo with the Otters", "2026-12-29 16:00", "2026-12-29 17:00")
    ahead.look(m)
    a = ahead.notes(m)[0]
    assert a["note"] == "Bring spare socks and rain hat." and "80%" in a["text"]
    used = m.brain.left()
    ahead.look(m, True)
    assert m.brain.left() == used


def test_no_signal_is_not_an_error(m, monkeypatch):
    def gone(*a, **k):
        raise OSError("no")

    monkeypatch.setattr(ahead, "_get", gone)
    ahead.tick(m)
    assert (
        ahead.state(m)["sky"] == []
        and "couldn’t get" in papers.ask(m, "will it rain tomorrow?")["answers"][0]["said"]
    )


def test_which_town(m):
    assert [p["area"] for p in ahead.set_town(m, "Springfield")["choose"]] == [
        "Missouri",
        "Illinois",
    ]
    assert (
        ahead.set_town(m, "Springfield", 1)["town"]["area"] == "Illinois"
        and ahead.set_town(m, "Springfield, MO")["town"]["area"] == "Missouri"
    )
    with pytest.raises(Refused):
        ahead.set_town(m, "Nowhereville")
    ahead.set_town(m, "")
    assert ahead.state(m)["town"] is None
    ev(m, "Soccer", "2026-12-29 16:00", "2026-12-29 17:00")
    assert kinds(m) == ["town"]


def test_weather_questions(m):
    m.sky = sky({(29, 16)})
    ev(m, "Swimming club", "2026-12-29 16:00", "2026-12-29 17:00")

    def say(q):
        return papers.ask(m, q)["answers"][0]["said"]

    assert (
        say("Will it rain tomorrow?")
        == "Tomorrow in Austin: 50°F to 50°F, rain from 4pm (80% chance)."
    )
    assert say(
        "do I need an umbrella for swimming?"
    ) == "Swimming club is tomorrow at 4pm. Rain likely (80% chance)." and say(
        "what's the weather this week"
    ).startswith("Mon: ")
    assert "Saturday" in say("what's the weather like this weekend?") and "too far" in say(
        "weather on 2027-03-01?"
    )
    assert say("is it cold today").startswith("Today in Austin")


def test_two_things_at_once(m):
    ev(m, "Dentist", "2026-12-29 15:00", "2026-12-29 16:00")
    ev(m, "Piano lesson", "2026-12-29 15:30", "2026-12-29 16:30")
    ev(m, "Dinner", "2026-12-29 16:30", "2026-12-29 18:00")
    (a,) = ahead.notes(m)
    assert a["text"] == "Dentist and Piano lesson overlap tomorrow." and len(a["do"]) == 2


def test_is_everything_packed(m):
    m.give(
        "Pasted",
        "Zoo trip\nThe class trip to the zoo is on Tuesday, December 29 from 9am to 2pm.\nPlease bring a packed lunch and a water bottle.",
    )
    a = next(a for a in ahead.notes(m) if a["kind"] == "ready")
    assert "acked lunch" in a["note"] and len(a["do"][0]["got"]) == 2
    for r in a["do"][0]["got"]:
        m.do("update", r, {"got": True})
    assert "ready" not in kinds(m)


def test_a_present_in_time(m):
    m.do("create", "desk:person", {"name": "Grandma", "birthday": "01-04", "notes": "likes tea"})
    (a,) = ahead.notes(m)
    assert a["text"] == "Grandma’s birthday is in seven days." and "tea" in a["note"]
    d = a["do"][0]
    m.do("create", "desk:item", d["fields"])
    assert not ahead.notes(m)


def test_money_worth_a_look(m):
    m.do(
        "create",
        "desk:bill",
        {
            "title": "Filmbox",
            "amount": 15.49,
            "currency": "$",
            "due": "2027-01-05",
            "every": "month",
        },
    )
    m.give(
        "s.csv",
        "Date,Description,Amount\n2026-12-20,FILMBOX,-$17.99\n2026-12-18,PIZZA PLACE,-$34.50\n2026-12-18,PIZZA PLACE,-$34.50\n2026-12-12,GROCER,-$60.00\n",
    )
    n = {a["kind"]: a for a in ahead.notes(m)}
    assert (
        n["price"]["text"] == "Filmbox went up from $15.49 to $17.99."
        and "Pizza Place charged $34.50 twice on" in n["twice"]["text"]
    )
    m.do("update", n["price"]["do"][0]["set"], n["price"]["do"][0]["fields"])
    assert "price" not in kinds(m)


def test_in_the_morning_email(m):
    m.sky = sky({(29, 16)})
    ev(m, "Soccer", "2026-12-29 16:00", "2026-12-29 17:00")
    ahead.look(m)
    t = mailbox.write(m, dt.date(2026, 12, 29))[1]
    assert (
        "Weather in Austin: 50°F to 50°F, rain from 4pm (80% chance)." in t
        and "Bring an umbrella" in t
    )


def test_one_line_about_an_event_not_two(m):
    m.sky = sky({(29, 16)})
    ev(m, "Soccer", "2026-12-29 16:00", "2026-12-29 17:00")
    ahead.look(m)
    m.clock = lambda: NOW.replace(day=28, hour=20)
    s = m.state()
    assert (
        not [r for r in s["reminders"] if r["kind"] == "event"]
        and s["ahead"][0]["kind"] == "weather"
    )


def test_twice_even_with_something_else_between(m):
    m.give(
        "s.csv",
        "Date,Description,Amount\n2026-12-18,PIZZA PLACE,-$34.50\n2026-12-18,PIZZA PLACE,-$12.00\n2026-12-18,PIZZA PLACE,-$34.50\n",
    )
    assert "twice" in kinds(m)


def test_a_trip_too_far_off_is_left_to_the_letter(m):
    m.give(
        "Pasted",
        "Zoo trip\n\nThe zoo trip is on Thursday, January 28 at 9am.\n\nEveryone will need a raincoat for the zoo trip.",
    )
    assert (
        "raincoat for the zoo"
        in papers.ask(m, "do we need a raincoat for the zoo trip?")["answers"][0]["said"]
    )


def test_a_birthday_is_said_once(m):
    m.do("create", "desk:person", {"name": "Grandma", "birthday": "01-04"})
    m.clock = lambda: NOW + dt.timedelta(days=1)
    s = m.state()
    assert [a["kind"] for a in s["ahead"]] == ["gift"] and not s["reminders"]
