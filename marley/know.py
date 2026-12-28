"""What Marley knows about you and your people: what someone likes, can't eat, or can spend.

Said in passing, it's noticed and kept, and you're told so you can take it back. Each fact is one short line
with a name on it. They're copied to Pinecone, so "somewhere for Priya" finds "can't stand spicy food"
without sharing a word with it. Without Pinecone they're found by name and by words.
"""
from __future__ import annotations

import re

from . import plain, reader
from .mind import similar

YOU = "You"
FEW = 24  # up to this many go to the model whole; past it, the ones that matter are looked up
SAYS = r"(?:really |only |also |usually |mostly |strongly )*(?:prefers?|likes?|loves?|enjoys?|hates?|dislikes?|avoids?|can(?:'|’)?t (?:stand|eat|have|drink|afford)|do(?:es)?(?:n(?:'|’)?t| not) (?:like|eat|drink|want|have)|(?:is|am|are|'m|’m|'re|’re|m) (?:allergic to|vegan|vegetarian|pescatarian|halal|kosher|gluten[- ]free|lactose|dairy[- ]free|into|a (?:vegan|vegetarian|pescatarian|picky eater|big fan of)))"
MINE = re.compile(rf"(?i)(?:^|[.;!,\n]\s*|\b(?:and|but|btw|also|because|since)\s+)i\s*(?P<says>{SAYS})\b(?P<rest>[^.;!?\n]{{0,70}})")
THEIRS = re.compile(rf"(?:^|[.;!\n]\s*|\b(?:and|but|btw|also|because|since)\s+)(?P<who>(?:[Mm]y )?(?:[A-Z][a-z]+|mom|mum|dad|sister|brother|roommate|wife|husband|girlfriend|boyfriend|partner|son|daughter|grandma|grandpa)(?: (?!is\b|are\b|really\b|only\b|also\b|usually\b|do|can|like|love|hate|prefer|enjoy|avoid|dislike)[A-Za-z][a-z]+)?)\s+(?P<says>{SAYS})\b(?P<rest>[^.;!?\n]{{0,70}})")
NOT = {"It", "This", "That", "There", "They", "We", "He", "She", "What", "Who", "The", "My", "If", "When", "Everyone", "Nobody", "Today", "Tomorrow", "Dear", "Hi", "Hey", "Please", "Marley", "Also", "And", "But", "So"}
TURN = (("prefer", "prefers"), ("like", "likes"), ("love", "loves"), ("enjoy", "enjoys"), ("hate", "hates"), ("dislike", "dislikes"), ("avoid", "avoids"), ("don't", "doesn’t"), ("don’t", "doesn’t"), ("do not", "doesn’t"), ("dont", "doesn’t"))


SHARE = re.compile(r"(?:^|[.;!\n]\s*|\b(?:and|but|btw|also)\s+)(?:[Mm]y )?(?:(?:roommate|flatmate|sister|brother|wife|husband|partner|girlfriend|boyfriend|friend)\s+)?(?P<who>[A-Z][a-z]+|(?<=mate )[a-z]+|(?<=ner )[a-z]+|(?<=end )[a-z]+|(?<=ther )[a-z]+|(?<=ter )[a-z]+) (?P<rest>pays (?:for )?(?:half|a third|a quarter|\d+%|[£$€]\d+|all)(?: of)?(?: the| my| our)?[a-z ]{0,30})")  # "my roommate alex pays half the rent"


COMMON = set("it this that there they we he she what who the my if when everyone nobody someone today tomorrow marley also and but so i you dinner lunch breakfast food pasta pizza milk mom mum dad sister brother roommate wife husband girlfriend boyfriend partner son daughter grandma grandpa which how why where everybody anyone something nothing".split())
LOWER = re.compile(r"((?:^|[.;!\n]\s*|\b(?:and|but|btw|also)\s+))([a-z]{2,14})( (?:is|['’]s) (?:a |an |also |really |strictly )?(?:vegan|vegetarian|pescatarian|halal|kosher|gluten|dairy|lactose|allergic|coeliac|celiac)\b| (?:really |only )?(?:loves|likes|hates|prefers|enjoys|avoids) | (?:can['’]?t|doesn['’]?t|does not|cannot) (?:eat|have|drink|like|stand) )")


def _tidy(says: str, rest: str) -> str:
    """"i prefer" becomes "Prefers", so a fact reads the same whoever it's about."""
    s = f"{says.strip()} {rest.strip(' ,')}".strip(); s = re.sub(r"(?i)^((?:really|only|also|usually|mostly|strongly)\s+)*(?:is|am|are|'m|’m|'re|’re|m)\s+", lambda m: "", s)
    s = re.sub(r"(?i)^((?:really |only |also |usually |mostly |strongly )*)(prefer|like|love|enjoy|hate|dislike|avoid)\b(?!s)", lambda m: m[1] + m[2] + "s", s)
    s = re.sub(r"(?i)^((?:really |only |also )*)(?:don['’]?t|do not)\b", lambda m: m[1] + "doesn’t", s); s = re.sub(r"(?i)\s+(?:please|thanks|thank you|too|though|btw|and|but|so)$", "", s.strip())
    return s[:1].upper() + s[1:]


def catch(typed: str) -> list[tuple[str, str]]:
    """(who, fact) for anything said about somebody. A question isn't a fact, and neither is a plan."""
    if len(typed) > 1500 or re.search(r"\?\s*$", typed) and "." not in typed: return []
    typed = LOWER.sub(lambda x: x[0] if x[2] in COMMON else x[1] + x[2].capitalize() + x[3], typed)  # "sam is vegetarian"
    typed = re.sub(r"(?i)\b([a-z]{2,14}),? who(?:['’]s| is) (?=(?:a |an |also )?(?:vegan|vegetarian|pescatarian|halal|kosher|gluten|dairy|lactose|allergic|coeliac|celiac))", lambda x: x[0] if x[1].lower() in COMMON else f"{x[1].capitalize()}. {x[1].capitalize()} is ", typed)  # "jordan who's gluten free"
    typed = _named(typed); typed = re.sub(r"\s+and\s+(?=[A-Z][a-z]+ (?:is|loves|likes|hates|prefers|enjoys|avoids|can['’]?t|doesn['’]?t) )", ". ", typed)
    out = []
    for m in MINE.finditer(typed): out.append((YOU, m["says"], m["rest"]))
    for m in THEIRS.finditer(typed):
        who = re.sub(r"(?i)^my ", "", m["who"]).strip(); who = re.sub(r"(?i)^(?:sister|brother|roommate|wife|husband|girlfriend|boyfriend|partner|son|daughter)\s+(?=[a-z])", "", who); who = " ".join(w[:1].upper() + w[1:] for w in who.split())
        if who.split()[0] not in NOT: out.append((who, m["says"], m["rest"]))
    good = [(m["who"][:1].upper() + m["who"][1:], m["rest"][:1].upper() + m["rest"][1:].strip()) for m in SHARE.finditer(typed) if m["who"] not in NOT]
    for who, says, rest in out:
        bare = re.search(r"(?i)vegan|vegetarian|pescatarian|halal|kosher|gluten|dairy|picky", says)
        if not bare and len(rest.strip()) < 3 or re.match(r"(?i)\s*(?:to (?:cancel|book|buy|get|add|move|have|go|know|be|see|do|plan|return|ask)|a refund|you|it|this|that|if|when)\b", rest): continue  # "I'd like to cancel" is a request
        if not bare and (reader.DATES.search(rest) or reader.SOON.search(rest) or reader.CLOCK.search(rest)): continue
        good += [(who, p[:1].upper() + p[1:]) for p in re.split(r"\s+and\s+(?=(?:loves|likes|hates|prefers|enjoys|avoids|can|doesn|is)\b)", _tidy(says, rest))]
    return list(dict.fromkeys(good))[:6]


HE = re.compile(r"(?i)(?:,\s*|\s+)(?:and|but|because|since|,)\s+(?:he|she|they)(?:['’](?:s|re)| is| are)?\s+(?=(?:allergic|vegan|vegetarian|pescatarian|halal|kosher|gluten|dairy|lactose|picky|really|only|loves?|likes?|hates?|prefers?|enjoys?|avoids?|can['’]?t|doesn['’]?t|don['’]?t)\b)")


def _named(typed: str) -> str:
    """"Leo has soccer and he's allergic to peanuts": he is Leo."""
    x = HE.search(typed); who = x and re.search(r"(?:^|\b(?:my (?:son|daughter|brother|sister|friend|roommate) )?)([A-Za-z][a-z]{1,13})(?:['’]s)?\b", typed)
    if not who or who[1].lower() in COMMON and who[1].lower() not in ("mom", "mum", "dad", "grandma", "grandpa"): return typed
    bare = re.match(r"(?i)(?:allergic|vegan|vegetarian|pescatarian|halal|kosher|gluten|dairy|lactose|picky)", typed[x.end():]); return f"{typed[:x.start()]}. {who[1].capitalize()} {'is ' if bare else ''}{typed[x.end():]}"


def without(typed: str) -> str:
    """What's left to do once the facts are taken out, or nothing when that isn't clear."""
    t = _named(typed); x = re.search(r"\. (?=[A-Z][a-z]+ (?:is|loves|likes|hates|prefers|enjoys|avoids|can|doesn|don))", t)
    return t[:x.start()].strip() if t != typed and x and len(t[:x.start()]) > 8 else ""


def only(typed: str) -> bool:
    """The whole message is telling me something, with nothing to do."""
    left = re.sub(r"(?i)\b(?:fyi|btw|just so you know|remember|hey|hi|marley|also|and|but)\b", " ", THEIRS.sub(" ", MINE.sub(" ", SHARE.sub(" ", typed))))
    return bool(catch(typed)) and len(re.sub(r"\W+", "", left)) < 4


def rows(m) -> list[dict]: return sorted(m.mind.all("fact"), key=lambda r: r["at"])


def add(m, who: str, said: str, source: str = "you") -> dict | None:
    """Keeps one. The same thing again changes nothing, and a newer version replaces the old."""
    who = " ".join(who.split())[:40] or YOU; said = " ".join(said.split()).strip(" .")[:160]
    if who.lower() in ("me", "i", "myself", "you", "user"): who = YOU
    if (own := (m.journal.get("name") or "").split(" ")[0]) and who.lower() == own.lower(): who = YOU
    if len(said) < 3: return None
    said = re.sub(rf"(?i)^{re.escape(who)}(?:['’]s)?\s+|^(?:they|he|she|you|i)\s+(?:is|are|am)?\s*", "", said); said = re.sub(r"(?i)^(?:(?:is|are|am)\s+)?(?:an? (?=vegan|vegetarian|pescatarian))?", "", said)
    said = said[:1].upper() + said[1:]; mine = [r for r in rows(m) if r["who"].lower() == who.lower()]
    if any(r["said"].lower() == said.lower() for r in mine): return None
    if len(mine) > 60: return None
    for r, s in zip(mine, similar(said, [r["said"] for r in mine])):
        if s > .72 and (source == "you" or r.get("source") != "you"): m.mind.forget("fact", r["id"])
    row = m.mind.remember("fact", f"{who}: {said}", said=said, who=mine[0]["who"] if mine else who, source=source)
    return {"id": row["id"], "who": row["who"], "said": said}


def state(m) -> list[dict]: return [{"id": r["id"], "who": r["who"], "said": r["said"]} for r in rows(m)]


def people(m) -> list[str]: return list(dict.fromkeys([*(r["who"] for r in rows(m) if r["who"] != YOU), *(p["name"] for p in m.apps["desk"].list("person"))]))


def named(m, text: str) -> list[str]:
    """The people you know who are in this."""
    return [p for p in people(m) if re.search(rf"(?i)\b{re.escape(p.split()[0])}\b", text)]


def about(m, text: str = "", who: list[str] | None = None) -> list[dict]:
    """The facts that bear on something: everyone named in it, you, and whatever is close in meaning."""
    all_ = rows(m); want = {w.lower() for w in [*(who or []), *named(m, text)]}
    if len(all_) <= FEW and who is None: return all_
    first = [r for r in all_ if r["who"].lower() in want or r["who"] == YOU]
    if who is None:
        close = {r["id"] for s, r in sorted(zip(similar(text, [r["text"] for r in all_]), all_), key=lambda x: -x[0])[:8] if s > .05}
        if m.mind.cloud and m.mind.online:
            try: close |= {d["_id"] for d in m.mind.cloud.like(m.mind.scope + "fact", text, 8)}
            except Exception: pass
        first += [r for r in all_ if r["id"] in close and r not in first]
    return first[-40:]


def lines(m, text: str = "", who: list[str] | None = None) -> str:
    """For the model: what's known, one line each. Notes count too."""
    got = [f"{r['who']}: {r['said']}" for r in about(m, text, who)]
    got += [f"Note: {n['title']}. {n['text']}"[:200] for n in m.apps["desk"].list("note") if re.search(r"(?i)allerg|vegan|vegetarian|eat|food|diet|like|love|hate|size", n["title"] + n["text"])][:8]
    return "\n".join(dict.fromkeys(got))
