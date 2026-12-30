"""The lock. Every home has its own key, and what it keeps is encrypted with it, here and in Pinecone.

A home's key is random and is never written down as it is. It's kept in boxes, and each box opens with something else:

  word    the person's password
  seat    a device that's signed in, or the private link of a home without an account
  spare   the recovery code, when there is one
  away    the server's own key, so alerts and email work while nobody is here. Someone who wants only their own
          password to open their home can take this box away.

AES-256-GCM from the `cryptography` package does the encrypting. Every box is tied to what it's for, so one can't be
passed off as another.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import unicodedata
import zlib
from functools import lru_cache
from pathlib import Path

try:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
except ImportError as e:  # never quietly go without
    raise SystemExit("Marley encrypts what it keeps, and needs one package to do it. Run: python3 -m pip install cryptography") from e

SIZE = 1024  # numbers in one of Pinecone's meaning vectors
BLUR = .25  # how much noise goes on each one that's kept, next to its own length. Scores drop by 3%, the order hardly changes
_dice = secrets.SystemRandom()
STOP = set("a an the to of in on for and or is it this that i my me we our you your do does did have has had what when where who how much many be are was were will can with at by from as if so".split())


class Wrong(Exception):
    """The key doesn't open this, or somebody has changed it."""


class Locked(Exception):
    """Only the person themselves can open this home, and they aren't here."""


def _mac(key: bytes, text: str) -> bytes: return hmac.new(key, text.encode(), hashlib.sha256).digest()


class Key:
    """One home's key, and everything that's done with it. Each job gets its own key made from it."""

    def __init__(self, raw: bytes):
        if len(raw) != 32: raise ValueError("A key is 32 bytes")
        self.raw = raw; self._box = AESGCM(_mac(raw, "marley/box")); self._name, self._word, self._term = (_mac(raw, f"marley/{x}") for x in ("name", "word", "term")); self._turn = None

    @classmethod
    def new(cls) -> "Key": return cls(secrets.token_bytes(32))
    def sub(self, what: str) -> "Key": return Key(_mac(self.raw, f"marley/sub/{what}"))
    def __repr__(self) -> str: return "Key(...)"  # so it can't end up in a log

    # -- words that can be opened again
    def shut(self, text: str, about: str = "") -> bytes:
        data = text.encode(); small = zlib.compress(data, 6) if len(data) > 400 else data; packed = len(small) < len(data)
        n = secrets.token_bytes(12); return b"\x01" + n + self._box.encrypt(n, (b"z" if packed else b"-") + (small if packed else data), about.encode())

    def open(self, box: bytes, about: str = "") -> str:
        try:
            if box[:1] != b"\x01": raise Wrong("That isn’t one of my boxes")
            data = self._box.decrypt(box[1:13], box[13:], about.encode())
        except (InvalidTag, ValueError) as e: raise Wrong("This key doesn’t open that") from e
        return (zlib.decompress(data[1:]) if data[:1] == b"z" else data[1:]).decode()

    def shut_text(self, text: str, about: str = "") -> str: return base64.b64encode(self.shut(text, about)).decode()
    def open_text(self, box: str, about: str = "") -> str:
        try: raw = base64.b64decode(box, validate=True)
        except (ValueError, TypeError) as e: raise Wrong("That isn’t one of my boxes") from e
        return self.open(raw, about)

    # -- things that can only be matched, never read
    def tag(self, text: str) -> str:
        """The same name always gets the same tag, and only with this key."""
        return _mac(self._name, text).hex()[:32]

    def words(self, text: str) -> str:
        """Each word as a tag, so Pinecone can match and rank words without knowing one of them."""
        return " ".join("w" + _mac(self._word, w).hex()[:14] for w in stems(text))

    def terms(self, indices: list[int], values: list[float]) -> dict:
        """The same for the numbered words of Pinecone's sparse model, whose numbering is public."""
        out: dict[int, float] = {}
        for i, v in zip(indices, values):
            n = int.from_bytes(hmac.new(self._term, str(int(i)).encode(), hashlib.sha256).digest()[:4], "big"); out[n] = max(out.get(n, 0), float(v))
        return {"indices": sorted(out), "values": [out[n] for n in sorted(out)]}

    def turn(self, v: list[float], blur: bool = False) -> list[float]:
        """A meaning vector, turned by this home's own secret rotation. Distances stay the same, so search still works,
        but the numbers no longer line up with the public model or with any other home's. What's kept is blurred as well,
        so somebody who knows a few sentences and their vectors can't solve for the rotation exactly."""
        if len(v) != SIZE: raise ValueError(f"Expected {SIZE} numbers")
        if self._turn is None: self._turn = [_round(_mac(self.raw, f"marley/turn/{n}")) for n in range(3)]
        out = [float(x) for x in v]
        for signs, order in self._turn: out = _spread([out[i] * s for i, s in zip(order, signs)])
        if blur:
            size = sum(x * x for x in out) ** .5 * BLUR; rough = [_dice.gauss(0, 1) for _ in range(SIZE)]; by = size / sum(x * x for x in rough) ** .5
            out = [x + y * by for x, y in zip(out, rough)]
        return [round(x, 7) for x in out]


def _round(seed: bytes) -> tuple[list[int], list[int]]:
    """Which numbers change sign, and what order they go in."""
    noise = hashlib.shake_256(seed).digest(SIZE // 8 + SIZE * 4)
    signs = [1 if noise[i // 8] >> (i % 8) & 1 else -1 for i in range(SIZE)]; at = SIZE // 8; order = list(range(SIZE))
    for i in range(SIZE - 1, 0, -1): j = int.from_bytes(noise[at + i * 4:at + i * 4 + 4], "big") % (i + 1); order[i], order[j] = order[j], order[i]
    return signs, order


def _spread(v: list[float]) -> list[float]:
    """Mixes every number into every other without changing any distance (a Walsh-Hadamard transform)."""
    h, n = 1, len(v)
    while h < n:
        for i in range(0, n, h * 2):
            a, b = v[i:i + h], v[i + h:i + h * 2]; v[i:i + h] = [x + y for x, y in zip(a, b)]; v[i + h:i + h * 2] = [x - y for x, y in zip(a, b)]
        h *= 2
    s = n ** -.5; return [x * s for x in v]


@lru_cache(maxsize=4000)
def _stem(w: str) -> str: return re.sub(r"(?:ing|ed|es|s)$", "", w) if len(w) > 4 else w


def stems(text: str) -> list[str]:
    flat = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    return [_stem(w) for w in re.findall(r"[a-z0-9]+(?:[-/][a-z0-9]*\d[a-z0-9]*)?", flat) if w not in STOP][:1500]


# -- keys made from what a person knows ---------------------------------------------------------
def from_word(email: str, word: str) -> Key:
    """Slow on purpose, so guessing passwords is. The same email and password make the same key on any computer."""
    salt = hashlib.sha256(f"marley/word/{email.strip().lower()}".encode()).digest()
    return Key(hashlib.scrypt(unicodedata.normalize("NFKC", word).encode(), salt=salt, n=2 ** 15, r=8, p=1, dklen=32, maxmem=64 * 1024 * 1024))


def from_secret(secret: str, what: str) -> Key:
    """From something long and random already: a sign-in, a private link or a recovery code."""
    return Key(_mac(hashlib.sha256(secret.encode()).digest(), f"marley/{what}"))


def spare_code() -> str:
    """Twenty letters and figures nobody can guess, without the ones that look alike."""
    s = "".join(secrets.choice("ABCDEFGHJKMNPQRSTVWXYZ23456789") for _ in range(20)); return "-".join(s[i:i + 5] for i in range(0, 20, 5))


def plain_code(s) -> str: return re.sub(r"[^A-Z0-9]", "", str(s or "").upper())


def master(root: Path) -> Key:
    """The server's own key. It lives away from the data it protects: a copied data folder is no use without it."""
    if given := os.environ.get("MARLEY_MASTER_KEY"): return Key(hashlib.sha256(given.encode()).digest())
    path = Path(os.environ.get("MARLEY_KEY_FILE") or root.parent / f".{root.name}-key")
    try: return Key(base64.b64decode(path.read_text().strip()))
    except FileNotFoundError: pass
    k = Key.new(); path.parent.mkdir(parents=True, exist_ok=True)
    try: fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError: return Key(base64.b64decode(path.read_text().strip()))
    with os.fdopen(fd, "w") as f: f.write(base64.b64encode(k.raw).decode()); f.flush(); os.fsync(f.fileno())
    return k


SECRETS = re.compile(r"\bAIza[\w-]{30,}|\bAQ\.[\w-]{30,}|\bsk-[\w-]{20,}|\bpcsk_\w{20,}|\bam_[\w-]{20,}|\bgh[pousr]_\w{30,}|\bgithub_pat_\w{30,}|\bxox[abp]-[\w-]{20,}|\bAKIA[A-Z0-9]{16}\b|-----BEGIN [A-Z ]*PRIVATE KEY-----")


def canon(v) -> str: return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
