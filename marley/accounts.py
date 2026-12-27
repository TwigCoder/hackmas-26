"""Accounts: an email and a password that open the same home from anywhere.

Trying Marley needs no account. Making one ties the home you already have to it, and from then on only signing in opens it.
Passwords are kept as scrypt hashes, sign-ins and codes as SHA-256, so the file on its own opens nothing.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import sqlite3
import threading
import time
import unicodedata
from pathlib import Path
from urllib.parse import quote

from .apps.gateway import Unreachable
from .world import Refused

COOKIE, LASTS = "marley", 90 * 86400
TRIES, WAIT = 8, 900  # wrong passwords for one email before a rest
COMMON = set("password password1 password123 passw0rd 12345678 123456789 1234567890 11111111 00000000 qwertyui qwertyuiop qwerty123 iloveyou letmein1 football baseball sunshine princess abcd1234 abc12345 1q2w3e4r welcome1 trustno1 marley123".split())
EMAIL = re.compile(r"[^\s@<>,;:\"'()\[\]\\]{1,64}@(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,24}")


def _sha(s: str) -> str: return hashlib.sha256(s.encode()).hexdigest()
def _hash(word: str, salt: bytes) -> bytes: return hashlib.scrypt(unicodedata.normalize("NFKC", word).encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)


def address(email) -> str:
    email = str(email or "").strip().lower()
    if len(email) > 200 or not EMAIL.fullmatch(email): raise Refused("That doesn’t look like an email address.")
    return email


def good(word, email: str) -> str:
    word = str(word or "")
    if len(word) < 8: raise Refused("Use at least 8 characters for your password.")
    if len(word) > 200: raise Refused("That password is too long.")
    if word.lower() in COMMON or word.lower() in (email, email.split("@")[0]) or len(set(word)) < 3: raise Refused("That password is too easy to guess. Try a few words together.")
    return word


class Accounts:
    def __init__(self, root: Path):
        self.db = sqlite3.connect(root / "accounts.db", check_same_thread=False, isolation_level=None); self.lock, self.slow = threading.RLock(), threading.BoundedSemaphore(2)
        (root / "accounts.db").chmod(0o600)
        self.db.executescript("""PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS account (id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, salt BLOB NOT NULL, hash BLOB NOT NULL, home TEXT UNIQUE NOT NULL, made REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS session (token TEXT PRIMARY KEY, account INTEGER NOT NULL, seen REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS code (account INTEGER PRIMARY KEY, hash TEXT NOT NULL, at REAL NOT NULL, tries INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS sent (account INTEGER NOT NULL, at REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS miss (email TEXT NOT NULL, at REAL NOT NULL);""")

    def _one(self, sql: str, *a):
        with self.lock: return self.db.execute(sql, a).fetchone()

    def _check(self, word: str, salt: bytes, want: bytes) -> bool:
        with self.slow: return hmac.compare_digest(_hash(word, salt), want)

    # -- who's here
    def home(self, token: str) -> tuple[str, str] | None:
        """(their home, their email) for a sign-in that's still good."""
        if not re.fullmatch(r"[\w-]{43}", token or ""): return None
        got = self._one("SELECT a.home, a.email, s.seen FROM session s JOIN account a ON a.id = s.account WHERE s.token = ?", _sha(token))
        if not got or got[2] < time.time() - LASTS: return None
        if got[2] < time.time() - 86400:
            with self.lock: self.db.execute("UPDATE session SET seen = ? WHERE token = ?", (time.time(), _sha(token)))
        return got[0], got[1]

    def taken(self, home: str) -> bool: return bool(self._one("SELECT 1 FROM account WHERE home = ?", home))
    def devices(self, email: str) -> int: return self._one("SELECT count(*) FROM session s JOIN account a ON a.id = s.account WHERE a.email = ? AND s.seen > ?", email, time.time() - LASTS)[0]

    def _open(self, account: int) -> str:
        token = secrets.token_urlsafe(32)
        with self.lock:
            self.db.execute("DELETE FROM session WHERE seen < ?", (time.time() - LASTS,)); self.db.execute("INSERT INTO session VALUES (?, ?, ?)", (_sha(token), account, time.time()))
        return token

    # -- in and out
    def make(self, email, word, home: str) -> str:
        email = address(email); word = good(word, email)
        if self._one("SELECT 1 FROM account WHERE email = ?", email): raise Refused("There’s already an account with that email. Sign in instead.")
        salt = secrets.token_bytes(16)
        with self.slow: h = _hash(word, salt)
        try:
            with self.lock: n = self.db.execute("INSERT INTO account (email, salt, hash, home, made) VALUES (?, ?, ?, ?, ?)", (email, salt, h, home, time.time())).lastrowid
        except sqlite3.IntegrityError: raise Refused("There’s already an account for this. Sign in instead.")
        return self._open(n)

    def _rest(self, email: str) -> None:
        with self.lock: self.db.execute("DELETE FROM miss WHERE at < ?", (time.time() - WAIT,))
        if self._one("SELECT count(*) FROM miss WHERE email = ?", email)[0] >= TRIES: raise Refused("Too many tries. Wait 15 minutes, or reset your password.")
        if self._one("SELECT count(*) FROM miss WHERE at > ?", time.time() - 60)[0] >= 60: raise Refused("A lot of people are signing in. Try again in a minute.")
        with self.lock: self.db.execute("INSERT INTO miss VALUES (?, ?)", (email, time.time()))  # counted before it's checked, so a burst of guesses can't slip through

    def enter(self, email, word) -> str:
        email = address(email); word = str(word or "")[:200]; self._rest(email)
        got = self._one("SELECT id, salt, hash FROM account WHERE email = ?", email)
        ok = self._check(word, got[1] if got else b"0" * 16, got[2] if got else b"0" * 32)  # as slow for an email nobody has
        if not got or not ok: raise Refused("That email and password don’t match.")
        self._forgive(email); return self._open(got[0])

    def _forgive(self, email: str) -> None:
        with self.lock: self.db.execute("DELETE FROM miss WHERE email = ?", (email,))

    def leave(self, token: str) -> None:
        with self.lock: self.db.execute("DELETE FROM session WHERE token = ?", (_sha(token or ""),))

    def leave_others(self, token: str) -> None:
        with self.lock: self.db.execute("DELETE FROM session WHERE account = (SELECT account FROM session WHERE token = ?) AND token != ?", (_sha(token), _sha(token)))

    def _set(self, account: int, word: str) -> None:
        salt = secrets.token_bytes(16)
        with self.slow: h = _hash(word, salt)
        with self.lock: self.db.execute("UPDATE account SET salt = ?, hash = ? WHERE id = ?", (salt, h, account))

    def change(self, token: str, old, new) -> None:
        """A new password, and everywhere else is signed out."""
        n, email, salt, h = self._one("SELECT a.id, a.email, a.salt, a.hash FROM session s JOIN account a ON a.id = s.account WHERE s.token = ?", _sha(token)); new = good(new, email); self._rest(email)
        if not self._check(str(old or "")[:200], salt, h): raise Refused("That isn’t your current password.")
        self._forgive(email); self._set(n, new); self.leave_others(token)

    def drop(self, home: str) -> None:
        with self.lock:
            if got := self._one("SELECT id FROM account WHERE home = ?", home):
                for t, c in (("session", "account"), ("code", "account"), ("sent", "account"), ("account", "id")): self.db.execute(f"DELETE FROM {t} WHERE {c} = ?", got)

    # -- a forgotten password
    def forgot(self, email, mail, inbox: str) -> None:
        """Sends a code if there's such an account, and says the same thing either way."""
        email = address(email)
        if not mail or not inbox: raise Refused("I can’t send email from here yet, so I can’t reset a password.")
        got = self._one("SELECT id FROM account WHERE email = ?", email)
        if not got: return
        with self.lock:
            now = time.time(); self.db.execute("DELETE FROM sent WHERE at < ?", (now - 86400,))
            if self._one("SELECT count(*) FROM sent WHERE account = ? AND at > ?", got[0], now - 3600)[0] >= 3 or self._one("SELECT count(*) FROM sent")[0] >= 40: return
            code = f"{secrets.randbelow(10 ** 6):06d}"; self.db.execute("INSERT INTO sent VALUES (?, ?)", (got[0], now)); self.db.execute("INSERT OR REPLACE INTO code VALUES (?, ?, ?, 0)", (got[0], _sha(f"{got[0]}:{code}"), now))
        def post():
            try: mail("POST", f"/v0/inboxes/{quote(inbox, safe='')}/messages/send", {"to": [email], "subject": "Reset your Marley password", "text": f"Your code is {code}. It works for 15 minutes.\n\nIf you didn't ask for this, ignore it and your password stays the same."}, timeout=20)
            except Unreachable as e: print(f"A reset code wasn't sent: {str(e)[:160]}", flush=True)
        threading.Thread(target=post, daemon=True).start()  # so the time it takes says nothing either

    def reset(self, email, code, word) -> str:
        email = address(email); word = good(word, email); no = Refused("That code is wrong or has run out. Ask for a new one if you need it.")
        with self.lock:
            got = self._one("SELECT a.id, c.hash, c.at, c.tries FROM account a JOIN code c ON c.account = a.id WHERE a.email = ?", email)
            if not got or got[2] < time.time() - 900 or got[3] >= 5: raise no
            self.db.execute("UPDATE code SET tries = tries + 1 WHERE account = ?", (got[0],))
        if not hmac.compare_digest(_sha(f"{got[0]}:{re.sub(r'[^0-9]', '', str(code or ''))}"), got[1]): raise no
        with self.lock:
            if not self.db.execute("DELETE FROM code WHERE account = ? AND hash = ?", (got[0], got[1])).rowcount: raise no
            self.db.execute("DELETE FROM session WHERE account = ?", (got[0],))
        self._set(got[0], word); self._forgive(email); return self._open(got[0])
