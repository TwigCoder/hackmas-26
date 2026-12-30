from __future__ import annotations

import html
import http.client
import ipaddress
import json
import math
import re
import socket
import ssl
import threading
import time
import urllib.parse
import urllib.request

EMAIL = re.compile(r"[\w.+-]{1,64}@(?:[\w-]+\.)+[a-z]{2,12}\b", re.I)
PHONE = re.compile(
    r"(?:\+?1[ .-]?)?\(?\b\d{3}\)?[ .-]\d{3}[ .-]\d{4}\b|\b0\d{2,4}[ ]\d{3,4}[ ]\d{3,4}\b"
)
SITE = re.compile(
    r"\b(?:https?://)?(?:www\.)?([a-z0-9][\w-]*(?:\.[a-z0-9][\w-]*)*\.(?:com|org|net|co|co\.uk|org\.uk|edu|gov|io|us|ca|au|nz|ie))\b(?!@)",
    re.I,
)
BEST = [
    "cancel",
    "membership",
    "member",
    "billing",
    "account",
    "support",
    "help",
    "customer",
    "service",
    "care",
    "info",
    "hello",
    "contact",
    "office",
    "enquir",
    "inquir",
    "admin",
    "mail",
    "team",
]
NOT = re.compile(
    r"no-?reply|donotreply|press|media|career|job|recruit|privacy|legal|investor|abuse|webmaster|sentry|example\.|wixpress|\.(?:png|jpe?g|gif|svg|webp)$",
    re.I,
)
PAGES = re.compile(r"contact|cancel|membership|support|help|about|customer", re.I)
UA = "marley-household-agent/1.0 (https://fly.io/hackmas)"
_turn, _last = threading.Lock(), [0.0]


def _base(host: str) -> str:
    p = host.lower().removeprefix("www.").split(".")
    return ".".join(
        p[-3:]
        if len(p) > 2 and p[-2] in ("co", "org", "ac", "gov", "com") and len(p[-1]) == 2
        else p[-2:]
    )


def _safe(host: str) -> str:
    if "." not in host or host.endswith((".internal", ".local", ".localhost")):
        raise OSError("not a public site")
    got = {i[4][0] for i in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
    if not got or not all(ipaddress.ip_address(a).is_global for a in got):
        raise OSError("not a public site")
    return sorted(got, key=lambda a: ":" in a)[0]


def page(url: str, hops: int = 3) -> tuple[str, str]:
    u = urllib.parse.urlsplit(url if "://" in url else f"https://{url}")
    if u.scheme not in ("http", "https") or u.port not in (None, 80, 443) or not u.hostname:
        raise OSError("not a web page")
    ip = _safe(u.hostname)
    c = http.client.HTTPSConnection(u.hostname, timeout=7)
    c.sock = ssl.create_default_context().wrap_socket(
        socket.create_connection((ip, 443), timeout=7), server_hostname=u.hostname
    )
    try:
        c.request(
            "GET",
            (u.path or "/") + (f"?{u.query}" if u.query else ""),
            headers={"User-Agent": UA, "Accept": "text/html"},
        )
        r = c.getresponse()
        if r.status in (301, 302, 303, 307, 308) and hops:
            return page(urllib.parse.urljoin(u.geturl(), r.getheader("Location") or "/"), hops - 1)
        if r.status != 200 or "html" not in (r.getheader("Content-Type") or ""):
            raise OSError(f"answered {r.status}")
        got, until = b"", time.time() + 10
        while len(got) < 700_000 and time.time() < until and (more := r.read1(65536)):
            got += more
        return u._replace(scheme="https").geturl(), got.decode("utf-8", "replace")
    finally:
        c.close()


def _pick(text: str, site: str = "") -> str:
    found = list(
        dict.fromkeys(
            e.lower().strip(".")
            for e in EMAIL.findall(html.unescape(urllib.parse.unquote(text)))
            if not NOT.search(e)
        )
    )
    own = [e for e in found if not site or _base(e.split("@")[1]) == _base(site)] or (
        [e for e in found if f"mailto:{e}" in text.lower()] if site else []
    )
    return min(
        own,
        key=lambda e: next((n for n, w in enumerate(BEST) if w in e.split("@")[0]), 50),
        default="",
    )


def on_site(site: str, get=page) -> dict:
    where, first = get(site)
    host = urllib.parse.urlsplit(where).hostname or ""
    links = {
        urllib.parse.urljoin(where, html.unescape(h)).split("#")[0]
        for h, t in re.findall(r"(?is)<a\b[^>]*?href=[\"']([^\"'#]+)[^>]*>(.{0,200}?)</a>", first)
        if PAGES.search(h + " " + re.sub(r"<[^>]+>", " ", t))
    }
    near = sorted(
        (
            link
            for link in links
            if _base(urllib.parse.urlsplit(link).hostname or "") == _base(host) and link != where
        ),
        key=lambda link: (
            not re.search(r"cancel", link, re.I),
            not re.search(r"contact", link, re.I),
            len(link),
        ),
    )[:3]
    best = {"email": _pick(first, host), "page": where}
    for link in near:
        if best["email"] and next((n for n, w in enumerate(BEST) if w in best["email"]), 50) < 6:
            break
        try:
            at, text = get(link)
        except (OSError, ValueError, http.client.HTTPException):
            continue
        if e := _pick(text, host):
            if not best["email"] or "contact" in link or "cancel" in link:
                best = {"email": e, "page": at}
    return (
        best
        if best["email"]
        else {
            "email": "",
            "page": next((link for link in near if "contact" in link.lower()), where),
        }
    )


def on_map(name: str, town: dict, get=None) -> dict:
    q = urllib.parse.urlencode(
        {
            "q": f"{name}, {town['name']}, {town['area']}".strip(", "),
            "format": "jsonv2",
            "extratags": 1,
            "limit": 5,
        }
    )
    with _turn:
        time.sleep(max(0, _last[0] + 1.1 - time.time()))
        _last[0] = time.time()
        if get:
            rows = get(q)
        else:
            with urllib.request.urlopen(
                urllib.request.Request(
                    f"https://nominatim.openstreetmap.org/search?{q}", headers={"User-Agent": UA}
                ),
                timeout=8,
            ) as r:
                rows = json.loads(r.read())
    want = set(re.findall(r"[a-z0-9]{3,}", name.lower())) - {"the", "and", "inc", "llc", "ltd"}
    for x in rows:
        if not want or not want <= set(re.findall(r"[a-z0-9]{3,}", str(x.get("name", "")).lower())):
            continue
        if (
            "lat" in town
            and "lat" in x
            and math.hypot(
                float(x["lat"]) - town["lat"],
                (float(x["lon"]) - town["lon"]) * math.cos(math.radians(town["lat"])),
            )
            > 0.5
        ):
            continue
        t = x.get("extratags") or {}

        def g(k):
            return t.get(k) or t.get(f"contact:{k}") or ""

        if g("website") or g("email") or g("phone"):
            return {
                "name": x["name"],
                "site": g("website"),
                "email": g("email"),
                "phone": g("phone"),
                "place": ", ".join(str(x.get("display_name", "")).split(", ")[1:4]),
            }
    return {}


def find(m, name: str, letter: str = "") -> dict:
    out = {
        "name": name,
        "email": _pick(
            re.sub(r"(?im)[\w.+-]*@agentmail\.to|^(?:to|cc|delivered-to):.*$", " ", letter)
        )
        if letter
        else "",
        "phone": (x := PHONE.search(letter)) and x[0] or "",
        "site": "",
        "from": "",
        "link": "",
    }
    if out["email"]:
        return {**out, "from": "letter"}
    if m.made_up or not name:
        return out
    kept = m.journal.get("contacts") or {}
    k = name.lower()
    if (had := kept.get(k)) and time.time() - had["at"] < (30 if had["email"] else 1) * 86400:
        return {**out, **had}
    site = next((s[1] for s in SITE.finditer(EMAIL.sub(" ", letter))), "") if letter else ""
    if not site and (town := m.journal.get("town")):
        try:
            got = on_map(name, town)
        except (OSError, ValueError):
            got = {}
        site = got.get("site", "")
        out |= {
            "phone": out["phone"] or got.get("phone", ""),
            "email": got.get("email", ""),
            "site": site,
            "from": "map" if got else "",
            "link": "https://www.openstreetmap.org/copyright" if got else "",
            "place": got.get("place", ""),
        }
    if site and not out["email"]:
        try:
            got = on_site(site)
            out |= {"email": got["email"], "site": site, "from": "site", "link": got["page"]}
        except (OSError, ValueError, http.client.HTTPException):
            out |= {"site": site}
    m.journal.set(
        "contacts",
        dict(
            list(
                {
                    **kept,
                    k: {
                        **{
                            x: out.get(x, "")
                            for x in ("email", "phone", "site", "from", "link", "place")
                        },
                        "at": time.time(),
                    },
                }.items()
            )[-60:]
        ),
    )
    return out
