from __future__ import annotations

import base64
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
from .memory import MemoryError_
from .vault import Key, Locked, Wrong, from_secret, from_word, master, plain_code, spare_code
from .world import Refused

COOKIE, LASTS = "marley", 90 * 86400
TRIES, WAIT = 8, 900
COMMON = set(
    "password password1 password123 passw0rd 12345678 123456789 1234567890 11111111 00000000 qwertyui qwertyuiop qwerty123 iloveyou letmein1 football baseball sunshine princess abcd1234 abc12345 1q2w3e4r welcome1 trustno1 marley123".split()
)
EMAIL = re.compile(
    r"[^\s@<>,;:\"'()\[\]\\]{1,64}@(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,24}"
)


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def _hash(word: str, salt: bytes) -> bytes:
    return hashlib.scrypt(
        unicodedata.normalize("NFKC", word).encode(), salt=salt, n=2**14, r=8, p=1, dklen=32
    )


def address(email) -> str:
    email = str(email or "").strip().lower()
    if len(email) > 200 or not EMAIL.fullmatch(email):
        raise Refused("That doesn’t look like an email address.")
    return email


def good(word, email: str) -> str:
    word = str(word or "")
    if len(word) < 8:
        raise Refused("Use at least 8 characters for your password.")
    if len(word) > 200:
        raise Refused("That password is too long.")
    if word.lower() in COMMON or word.lower() in (email, email.split("@")[0]) or len(set(word)) < 3:
        raise Refused("That password is too easy to guess. Try a few words together.")
    return word


class Accounts:
    def __init__(self, root: Path):
        self.db = sqlite3.connect(
            root / "accounts.db", check_same_thread=False, isolation_level=None
        )
        self.lock, self.slow = threading.RLock(), threading.BoundedSemaphore(2)
        self.gone: set[str] = set()
        (root / "accounts.db").chmod(0o600)
        self.db.executescript("""PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS account (id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, salt BLOB NOT NULL, hash BLOB NOT NULL, home TEXT UNIQUE NOT NULL, made REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS session (token TEXT PRIMARY KEY, account INTEGER NOT NULL, seen REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS code (account INTEGER PRIMARY KEY, hash TEXT NOT NULL, at REAL NOT NULL, tries INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS sent (account INTEGER NOT NULL, at REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS miss (email TEXT NOT NULL, at REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS lock (home TEXT NOT NULL, by TEXT NOT NULL, box BLOB NOT NULL, PRIMARY KEY (home, by));
            PRAGMA secure_delete=ON;
            DELETE FROM lock WHERE by = 'ring' AND home NOT IN (SELECT home FROM lock WHERE by != 'ring');""")
        self.master, self.rings = (
            master(root),
            None,
        )
        if "who" not in [c[1] for c in self.db.execute("PRAGMA table_info(account)")]:
            self.db.execute("ALTER TABLE account ADD COLUMN who BLOB")
        if old := self.db.execute("SELECT id, email FROM account WHERE who IS NULL").fetchall():
            for n, email in old:
                self.db.execute(
                    "UPDATE account SET email = ?, who = ? WHERE id = ?",
                    (self._e(email), self.master.shut(email, "email"), n),
                )
            self.db.execute("DELETE FROM miss")
            self.db.execute("VACUUM")
            self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")

    def _e(self, email: str) -> str:
        return self.master.tag(f"email/{email}")

    def _name(self, who) -> str:
        try:
            return self.master.open(who, "email")
        except (Wrong, TypeError):
            return ""

    def _keep(self, home: str, by: str, opener: Key, key: Key) -> None:
        with self.lock:
            self.db.execute(
                "INSERT OR REPLACE INTO lock VALUES (?, ?, ?)",
                (home, by, opener.shut(base64.b64encode(key.raw).decode(), f"lock/{home}/{by}")),
            )

    def _try(self, home: str, by: str, opener: Key) -> Key | None:
        got = self._one("SELECT box FROM lock WHERE home = ? AND by = ?", home, by)
        try:
            return Key(base64.b64decode(opener.open(got[0], f"lock/{home}/{by}"))) if got else None
        except Wrong:
            return None

    def locked(self, home: str) -> bool:
        return bool(self._one("SELECT 1 FROM lock WHERE home = ? AND by != 'ring'", home))

    def away(self, home: str) -> bool:
        return bool(self._one("SELECT 1 FROM lock WHERE home = ? AND by = 'away'", home))

    def key(self, home: str, token: str = "", who: str = "") -> Key:
        if k := self._try(home, "away", self.master):
            return k
        for secret in filter(None, (token, who)):
            if k := self._try(home, f"seat/{_sha(secret)}", from_secret(secret, "seat")):
                return k
        raise Locked("Only the person whose home it is can open it")

    def new_key(self, home: str, token: str = "", who: str = "", key: Key | None = None) -> Key:
        key = key or Key.new()
        self._keep(home, "away", self.master, key)
        if secret := token or who:
            self._keep(home, f"seat/{_sha(secret)}", from_secret(secret, "seat"), key)
        return key

    def seat(self, home: str, secret: str, key: Key) -> None:
        self._keep(home, f"seat/{_sha(secret)}", from_secret(secret, "seat"), key)

    def _ring(self, home: str, email: str, by: Key, key: Key) -> None:
        if not self.rings:
            return
        old = self._where(home, key)
        try:
            where = self.rings.put_ring(
                by,
                {"home": home, "key": base64.b64encode(key.raw).decode(), "at": round(time.time())},
            )
            with self.lock:
                self.db.execute(
                    "INSERT OR REPLACE INTO lock VALUES (?, 'ring', ?)",
                    (home, key.shut(where, "ring")),
                )
            if old and old != where:
                self.rings.drop_ring(old)
            if key.tag("gone") in self.gone:
                self.rings.drop_ring(where)
                with self.lock:
                    self.db.execute("DELETE FROM lock WHERE home = ? AND by = 'ring'", (home,))
        except MemoryError_ as e:
            print(f"The spare box wasn't kept: {str(e)[:120]}", flush=True)

    def _where(self, home: str, key: Key) -> str:
        got = self._one("SELECT box FROM lock WHERE home = ? AND by = 'ring'", home)
        try:
            return key.open(got[0], "ring") if got else ""
        except Wrong:
            return ""

    def unring(self, home: str, key: Key) -> None:
        self.gone.add(key.tag("gone"))
        if self.rings and (w := self._where(home, key)):
            self.rings.drop_ring(w)

    def guest_ring(self, home: str, who: str, key: Key) -> None:
        self._ring(home, "", from_secret(who, "ring"), key)

    def found(self, by: Key) -> tuple[str, Key] | None:
        try:
            got = self.rings.ring(by) if self.rings else None
        except MemoryError_:
            return None
        key = Key(base64.b64decode(got["key"])) if got else None
        return (got["home"], key) if key and key.tag("gone") not in self.gone else None

    def only_me(self, token: str, on: bool) -> str:
        home, _ = self.home(token)
        key = self.key(home, token)
        if not on:
            self._keep(home, "away", self.master, key)
            with self.lock:
                self.db.execute("DELETE FROM lock WHERE home = ? AND by = 'spare'", (home,))
            return ""
        code = spare_code()
        self._keep(home, "spare", from_secret(plain_code(code), "spare"), key)
        with self.lock:
            self.db.execute("DELETE FROM lock WHERE home = ? AND by = 'away'", (home,))
            self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        return code

    def _one(self, sql: str, *a):
        with self.lock:
            return self.db.execute(sql, a).fetchone()

    def _check(self, word: str, salt: bytes, want: bytes) -> bool:
        with self.slow:
            return hmac.compare_digest(_hash(word, salt), want)

    def home(self, token: str) -> tuple[str, str] | None:
        if not re.fullmatch(r"[\w-]{43}", token or ""):
            return None
        got = self._one(
            "SELECT a.home, a.who, s.seen FROM session s JOIN account a ON a.id = s.account WHERE s.token = ?",
            _sha(token),
        )
        if not got or got[2] < time.time() - LASTS:
            return None
        if got[2] < time.time() - 86400:
            with self.lock:
                self.db.execute(
                    "UPDATE session SET seen = ? WHERE token = ?", (time.time(), _sha(token))
                )
        return got[0], self._name(got[1])

    def taken(self, home: str) -> bool:
        return bool(self._one("SELECT 1 FROM account WHERE home = ?", home))

    def devices(self, email: str) -> int:
        return self._one(
            "SELECT count(*) FROM session s JOIN account a ON a.id = s.account WHERE a.email = ? AND s.seen > ?",
            self._e(email),
            time.time() - LASTS,
        )[0]

    def _open(self, account: int, home: str = "", key: Key | None = None) -> str:
        token = secrets.token_urlsafe(32)
        if key:
            self._keep(home, f"seat/{_sha(token)}", from_secret(token, "seat"), key)
        with self.lock:
            self.db.execute("DELETE FROM session WHERE seen < ?", (time.time() - LASTS,))
            self.db.execute(
                "INSERT INTO session VALUES (?, ?, ?)", (_sha(token), account, time.time())
            )
        return token

    def make(self, email, word, home: str, key: Key | None = None) -> str:
        email = address(email)
        word = good(word, email)
        if self._one("SELECT 1 FROM account WHERE email = ?", self._e(email)):
            raise Refused("There’s already an account with that email. Sign in instead.")
        key = key or self.new_key(home)
        with self.slow:
            by = from_word(email, word)
        if self.found(by):
            raise Refused("There’s already an account with that email. Sign in instead.")
        token = self._add(email, word, by, home, key)
        self._ring(home, email, by, key)
        return token

    def _add(self, email: str, word: str, by: Key, home: str, key: Key) -> str:
        salt = secrets.token_bytes(16)
        with self.slow:
            h = _hash(word, salt)
        try:
            with self.lock:
                n = self.db.execute(
                    "INSERT INTO account (email, salt, hash, home, made, who) VALUES (?, ?, ?, ?, ?, ?)",
                    (self._e(email), salt, h, home, time.time(), self.master.shut(email, "email")),
                ).lastrowid
        except sqlite3.IntegrityError:
            raise Refused("There’s already an account for this. Sign in instead.") from None
        with self.lock:
            self.db.execute("DELETE FROM lock WHERE home = ? AND by LIKE 'seat/%'", (home,))
        self._keep(home, "word", by, key)
        return self._open(n, home, key)

    def _rest(self, email: str) -> None:
        with self.lock:
            self.db.execute("DELETE FROM miss WHERE at < ?", (time.time() - WAIT,))
        if self._one("SELECT count(*) FROM miss WHERE email = ?", email)[0] >= TRIES:
            raise Refused("Too many tries. Wait 15 minutes, or reset your password.")
        if self._one("SELECT count(*) FROM miss WHERE at > ?", time.time() - 60)[0] >= 60:
            raise Refused("A lot of people are signing in. Try again in a minute.")
        with self.lock:
            self.db.execute("INSERT INTO miss VALUES (?, ?)", (email, time.time()))

    def enter(self, email, word) -> str:
        email = address(email)
        word = str(word or "")[:200]
        self._rest(self._e(email))
        got = self._one("SELECT id, salt, hash, home FROM account WHERE email = ?", self._e(email))
        ok = self._check(word, got[1] if got else b"0" * 16, got[2] if got else b"0" * 32)
        with self.slow:
            by = from_word(email, word)
        if not got or not ok:
            back = self.found(by)
            if got or not back:
                raise Refused("That email and password don’t match.")
            home, key = back
            self._forgive(self._e(email))
            self._keep(home, "away", self.master, key)
            with self.lock:
                self.db.execute("DELETE FROM account WHERE home = ?", (home,))
            token = self._add(email, word, by, home, key)
            with self.lock:
                self.db.execute(
                    "INSERT OR REPLACE INTO lock VALUES (?, 'ring', ?)",
                    (home, key.shut(by.tag("where"), "ring")),
                )
            return token
        home = got[3]
        self._forgive(self._e(email))
        key = self._try(home, "word", by) or self._try(home, "away", self.master)
        if key:
            if not self._one("SELECT 1 FROM lock WHERE home = ? AND by = 'word'", home):
                self._keep(home, "word", by, key)
            if not self._where(home, key):
                self._ring(home, email, by, key)
        elif self.locked(home):
            raise Refused(
                "Your password is right, but it doesn’t open your home. Reset it with your recovery code."
            )
        return self._open(got[0], home, key)

    def _forgive(self, email: str) -> None:
        with self.lock:
            self.db.execute("DELETE FROM miss WHERE email = ?", (email,))

    def leave(self, token: str) -> None:
        with self.lock:
            self.db.execute("DELETE FROM session WHERE token = ?", (_sha(token or ""),))
            self.db.execute("DELETE FROM lock WHERE by = ?", (f"seat/{_sha(token or '')}",))

    def leave_others(self, token: str) -> None:
        with self.lock:
            self.db.execute(
                "DELETE FROM session WHERE account = (SELECT account FROM session WHERE token = ?) AND token != ?",
                (_sha(token), _sha(token)),
            )
            self.db.execute(
                "DELETE FROM lock WHERE by LIKE 'seat/%' AND by != ? AND home = (SELECT a.home FROM session s JOIN account a ON a.id = s.account WHERE s.token = ?)",
                (f"seat/{_sha(token)}", _sha(token)),
            )

    def _set(self, account: int, word: str) -> None:
        salt = secrets.token_bytes(16)
        with self.slow:
            h = _hash(word, salt)
        with self.lock:
            self.db.execute(
                "UPDATE account SET salt = ?, hash = ? WHERE id = ?", (salt, h, account)
            )

    def change(self, token: str, old, new) -> None:
        n, who, salt, h, home = self._one(
            "SELECT a.id, a.who, a.salt, a.hash, a.home FROM session s JOIN account a ON a.id = s.account WHERE s.token = ?",
            _sha(token),
        )
        email = self._name(who)
        new = good(new, email)
        self._rest(self._e(email))
        if not self._check(str(old or "")[:200], salt, h):
            raise Refused("That isn’t your current password.")
        self._forgive(self._e(email))
        key = self.key(home, token)
        self._relock(home, email, new, key)
        self._set(n, new)
        self.leave_others(token)

    def _relock(self, home: str, email: str, word: str, key: Key) -> None:
        with self.slow:
            by = from_word(email, word)
        self._keep(home, "word", by, key)
        self._ring(home, email, by, key)

    def drop(self, home: str) -> None:
        with self.lock:
            self.db.execute("DELETE FROM lock WHERE home = ?", (home,))
            if got := self._one("SELECT id FROM account WHERE home = ?", home):
                for t, c in (
                    ("session", "account"),
                    ("code", "account"),
                    ("sent", "account"),
                    ("account", "id"),
                ):
                    self.db.execute(f"DELETE FROM {t} WHERE {c} = ?", got)

    def forgot(self, email, mail, inbox: str) -> None:
        email = address(email)
        if not mail or not inbox:
            raise Refused("I can’t send email from here yet, so I can’t reset a password.")
        got = self._one("SELECT id FROM account WHERE email = ?", self._e(email))
        if not got:
            return
        with self.lock:
            now = time.time()
            self.db.execute("DELETE FROM sent WHERE at < ?", (now - 86400,))
            if (
                self._one(
                    "SELECT count(*) FROM sent WHERE account = ? AND at > ?", got[0], now - 3600
                )[0]
                >= 3
                or self._one("SELECT count(*) FROM sent")[0] >= 40
            ):
                return
            code = f"{secrets.randbelow(10**6):06d}"
            self.db.execute("INSERT INTO sent VALUES (?, ?)", (got[0], now))
            self.db.execute(
                "INSERT OR REPLACE INTO code VALUES (?, ?, ?, 0)",
                (got[0], _sha(f"{got[0]}:{code}"), now),
            )

        def post():
            try:
                mail(
                    "POST",
                    f"/v0/inboxes/{quote(inbox, safe='')}/messages/send",
                    {
                        "to": [email],
                        "subject": "Reset your Marley password",
                        "text": f"Your code is {code}. It works for 15 minutes.\n\nIf you didn't ask for this, ignore it and your password stays the same.",
                    },
                    timeout=20,
                )
            except Unreachable as e:
                print(f"A reset code wasn't sent: {str(e)[:160]}", flush=True)

        threading.Thread(target=post, daemon=True).start()

    def reset(self, email, code, word, spare="") -> str:
        email = address(email)
        word = good(word, email)
        no = Refused("That code is wrong or has run out. Ask for a new one if you need it.")
        with self.lock:
            got = self._one(
                "SELECT a.id, c.hash, c.at, c.tries, a.home FROM account a JOIN code c ON c.account = a.id WHERE a.email = ?",
                self._e(email),
            )
            if not got or got[2] < time.time() - 900 or got[3] >= 5:
                raise no
            self.db.execute("UPDATE code SET tries = tries + 1 WHERE account = ?", (got[0],))
        if not hmac.compare_digest(
            _sha(f"{got[0]}:{re.sub(r'[^0-9]', '', str(code or ''))}"), got[1]
        ):
            raise no
        home = got[4]
        key = self._try(home, "away", self.master)
        if (
            not key
            and self.locked(home)
            and not (key := self._try(home, "spare", from_secret(plain_code(spare), "spare")))
        ):
            raise Refused(
                "Your home only opens with your password or your recovery code. Type the recovery code too."
                if not spare
                else "That recovery code doesn’t open your home. Check it and try again."
            )
        with self.lock:
            if not self.db.execute(
                "DELETE FROM code WHERE account = ? AND hash = ?", (got[0], got[1])
            ).rowcount:
                raise no
            self.db.execute("DELETE FROM session WHERE account = ?", (got[0],))
            self.db.execute("DELETE FROM lock WHERE home = ? AND by LIKE 'seat/%'", (home,))
        if key:
            self._relock(home, email, word, key)
        self._set(got[0], word)
        self._forgive(self._e(email))
        return self._open(got[0], home, key)
