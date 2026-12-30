"""Letters and requests in other languages.

Everything here reads English, so anything else is put into English first by the AI. A translation can go wrong
quietly, so every figure in it has to be in the original too. If one isn't, you're asked to check before it's added.
"""
from __future__ import annotations

import re

SCRIPTS = (("Japanese", r"[\u3040-\u30ff]"), ("Korean", r"[\uac00-\ud7af]"), ("Chinese", r"[\u4e00-\u9fff]"), ("Arabic", r"[\u0600-\u06ff]"), ("Hebrew", r"[\u0590-\u05ff]"),
           ("Hindi", r"[\u0900-\u097f]"), ("Russian", r"[\u0400-\u04ff]"), ("Greek", r"[\u0370-\u03ff]"), ("Thai", r"[\u0e00-\u0e7f]"), ("another language", r"[\u0980-\u0dff\u0e80-\u109f\u10a0-\u10ff\u1200-\u137f]"))
# Small words that give a language away. None of them are English words.
SMALL = {"Spanish": "el los las una del al por para con que su sus está están es son y pero mañana hoy este esta favor antes hasta cita tengo tenemos necesito recuérdame comprar viernes lunes martes miércoles jueves sábado domingo",
         "French": "le les des du une et est sont pour avec dans que qui sur votre vos nous vous je mon ma mes au aux ce cette avant jusqu demain rappelle acheter lundi mardi mercredi jeudi vendredi samedi dimanche",
         "German": "der das den dem ein eine einen und ist sind für mit auf nicht sie ihr ihre wir ich mein meine bis zum zur am bitte vor morgen kaufen erinnere montag dienstag mittwoch donnerstag freitag samstag sonntag",
         "Portuguese": "os uma do da dos das em não para com que seu sua é são e mas amanhã hoje este esta favor até antes tenho temos preciso comprar segunda terça quarta quinta sexta sábado",
         "Italian": "il lo gli una del della dei di che per con non è sono e ma domani oggi questo questa entro prima fino ho abbiamo comprare lunedì martedì mercoledì giovedì venerdì sabato domenica",
         "Dutch": "het een van en voor met niet zijn wij ik mijn uw naar morgen vandaag graag kopen maandag dinsdag woensdag donderdag vrijdag zaterdag zondag",
         "Polish": "w na z do nie jest są się i oraz dla proszę jutro dzisiaj przed kupić poniedziałek wtorek środa czwartek piątek sobota niedziela",
         "Tagalog": "ang ng mga sa ay at para hindi po ko ako namin natin bukas ngayon bumili miyerkules huwebes biyernes",
         "Vietnamese": "và là của cho với không có này một những được ngày tôi mua mai hôm nay thứ"}
SMALL = {k: set(v.split()) for k, v in SMALL.items()}
DAYS = set("lunes martes miércoles jueves viernes sábado domingo lundi mardi mercredi jeudi vendredi samedi dimanche montag dienstag mittwoch donnerstag freitag samstag sonntag lunedì martedì mercoledì giovedì venerdì sabato domenica".split())
ENGLISH = set("the a an and or of to in on at is are was be been have has i my we our you your it this that for with not no me need buy get remind next week please will can by from do what when".split())


def which(text: str) -> str:
    """The language something is in, or nothing if it's English or there isn't enough to tell."""
    letters = re.findall(r"[^\W\d_]", text)
    if not letters: return ""
    for name, shape in SCRIPTS:
        n = len(re.findall(shape, text)) + (len(re.findall(r"[\u4e00-\u9fff]", text)) if name == "Japanese" and re.search(shape, text) else 0)
        if n > len(letters) * .3: return name
    words = re.findall(r"[^\W\d_]+", text.lower()); mine = sum(w in ENGLISH for w in words)
    n, name = max((sum(w in s for w in words), k) for k, s in SMALL.items()); kinds = len({w for w in words if w in SMALL[name]} - DAYS)  # Lunes on its own could be a name
    return name if kinds >= 2 and n > mine * 2 and n >= len(words) * .15 else ""


def figures(text: str) -> set[str]:
    """Every number in it, without the leading noughts. 1.450,00 and 1,450.00 are the same amount."""
    out = set()
    for x in re.findall(r"\d+(?:[.,]\d+)*", text):
        parts = re.split(r"[.,]", x); out |= {str(int(p)) for p in parts}; out.add(str(int("".join(parts))))
        if len(parts) > 1: out.add(str(int("".join(parts[:-1]))))
    return out


def added(before: str, after: str) -> list[str]:
    """Figures the translation has and the original doesn't. A half past three written as 15:30 may come back as 3:30."""
    have = figures(before); have |= {str(int(h) - 12) for h in have if h.isdigit() and 13 <= int(h) <= 23} | {"0"}
    return sorted(figures(after) - have)
