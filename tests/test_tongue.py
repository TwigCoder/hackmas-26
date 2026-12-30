import datetime as dt

import pytest

from marley import ai, papers, solve, tongue
from marley.core import Marley

ES = "Colegio San Martín\n\nEstimadas familias,\n\nLa excursión al zoológico es el jueves 14 de enero de 2027 a las 9:00.\nPor favor paguen 18,00 $ antes del 8 de enero."
EN = "San Martín School\n\nDear families,\n\nThe trip to the zoo is on Thursday, January 14, 2027 at 9:00.\nPlease pay $18.00 by January 8."


class Engine(ai.Gemini):
    def __init__(self, english=EN, words="", entries=()):
        self.english, self.words, self.entries, self.seen = english, words, entries, []

    def ask(self, system, text, schema, sound="", kind="audio/wav"):
        self.seen.append((text, sound, kind))
        p = schema["properties"]
        if "english" in p:
            return {"english": self.english}
        if "words" in p:
            return {"words": self.words}
        if "entries" in p:
            return {
                "about": "Zoo trip",
                "gist": "A zoo trip.",
                "warning": "",
                "entries": list(self.entries),
            }
        return {"intent": "do", "steps": []}


@pytest.fixture
def m(tmp_path):
    m = Marley(tmp_path / "s", connected={})
    m.clock = lambda: dt.datetime(2026, 12, 28, 9)
    m.journal.set("lang", "en-US")
    return m


def on(m, **k):
    m.journal.set("ai", True)
    m.brain.engine = Engine(**k)
    return m.brain.engine


TRIP = {
    "kind": "event",
    "title": "Zoo trip",
    "date": "2027-01-14",
    "time": "9:00",
    "quote": "The trip to the zoo is on Thursday, January 14, 2027 at 9:00.",
}


@pytest.mark.parametrize(
    "text, want",
    [
        (ES, "Spanish"),
        ("Recuérdame comprar leche mañana", "Spanish"),
        ("Rappelle à ma mère que nous sommes chez le dentiste demain", "French"),
        ("Bitte kaufen Sie die Milch bis morgen", "German"),
        ("明日の午後三時に歯医者", "Japanese"),
        ("내일 오후 세시에 치과", "Korean"),
        ("明天下午三点看牙医", "Chinese"),
        ("تذكير بموعد الطبيب غدا", "Arabic"),
        ("Записаться к врачу завтра", "Russian"),
        (EN, ""),
        ("vets tuesday at 3 and we're out of milk", ""),
        ("dinner at La Bamba with Una", ""),
        ("buy pan dulce and tortillas for Dia de los Muertos", ""),
        ("milk", ""),
        ("", ""),
        ("$42.10", ""),
        ("Lunes Martes band practice friday", ""),
        ("Die Hard movie night with Dan on Friday", ""),
        ("call El Sol about the van", ""),
    ],
)
def test_which_language(text, want):
    assert tongue.which(text) == want


def test_figures_have_to_match():
    assert not tongue.added(
        "El total es 1.450,00 € el 5/01/2027 a las 15:30",
        "The total is €1,450.00 on January 5, 2027 at 3:30 PM",
    )
    assert tongue.added("Pague 18 antes del 8", "Pay $81 by the 8th") == ["81"]


def test_a_letter_in_spanish(m):
    on(m, entries=[TRIP])
    p = m.give("Pasted", ES)
    (e,) = m.apps["desk"].list("event")
    assert (
        p["status"] == "done"
        and e["title"] == "Zoo trip"
        and e["start"] == "2027-01-14 09:00"
        and p["language"] == "Spanish"
        and "Translated from Spanish." in p["letter"]["gist"]
    )
    assert "18.00" in papers.ask(m, "when do I pay the school $18?")["answers"][0]["said"]


def test_a_wrong_translation_waits_for_you(m):
    on(
        m,
        english=EN.replace("January 14", "January 24"),
        entries=[{**TRIP, "date": "2027-01-24", "quote": TRIP["quote"].replace("14", "24")}],
    )
    p = m.give("Pasted", ES)
    assert (
        p["status"] == "waiting"
        and "24" in p["changes"][0]["unsure"]
        and not m.apps["desk"].list("event")
    )


def test_without_the_ai_it_says_why(m):
    p = m.give("Pasted", ES)
    assert (
        "This is in Spanish, and I need the AI" in p["letter"]["gist"]
        and not m.apps["desk"].list("event")
        and all(c["unsure"] for c in p["changes"])
    )


def test_a_request_in_another_language(m):
    e = on(m, english="remind me to buy milk tomorrow")
    m.propose("Recuérdame comprar leche mañana")
    assert e.seen[0][0].find("Recuérdame") > 0 and "remind me to buy milk tomorrow" in e.seen[1][0]
    e = on(m, english="Remind me at 9")
    m.propose("Recuérdame comprar leche mañana a las 7")
    assert "a las 7" in e.seen[1][0]


def test_a_question_in_another_language(m):
    m.journal.set("ai", False)
    m.give("Letter", EN)
    on(m, english="How much is the zoo trip?")
    m.brain.answer = lambda *a, **k: (_ for _ in ()).throw(ai.Away("no"))
    got = solve.answer(m, "¿Cuánto es la excursión del colegio para que la paguen los padres?", [])
    assert got["question"].startswith("¿Cuánto") and any("zoo" in a["said"] for a in got["answers"])


def test_handwriting(m):
    e = on(m, words="Dentist\nTues 5 Jan 3pm\u202e [?]")
    assert m.brain.look("aGk=", "image/jpeg") == "Dentist\nTues 5 Jan 3pm [?]" and e.seen[0][
        1:
    ] == ("aGk=", "image/jpeg")
    m.journal.set("ai", False)
    with pytest.raises(ai.Away):
        m.brain.look("aGk=", "image/jpeg")
