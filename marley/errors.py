"""Turn raw command output into something worth remembering, and safe to store."""
from __future__ import annotations

import hashlib
import re
import shlex

ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
SECRET = [
    re.compile(r"\b(?:sk|pk|rk|pcsk|ghp|gho|ghs|github_pat|xox[abprs]|glpat|AKIA)[-_]?[A-Za-z0-9_\-]{12,}"),
    re.compile(r"\beyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]*"),
    re.compile(r"(?<=://)[^/\s:@]+:[^/\s@]+(?=@)"),
    re.compile(r"(?i)(?<=bearer )[\w.\-~+/=]{8,}"),
    re.compile(r"(?i)\b((?:[\w-]*(?:password|passwd|secret|token|api[_-]?key))[\"']?\s*[=:]\s*[\"']?)[^\s\"',;]+"),
]
LOUD = re.compile(
    r"(error|exception|fatal|fail|denied|refus|cannot|can't|unable|not found|no such|"
    r"missing|invalid|already|bad interpreter|unexpected|undefined|mismatch|panic)", re.I)

# Values that change between occurrences of the same mistake.
SLOTS = [
    ("module", re.compile(r"(?:No module named|Cannot find (?:module|package))\s+['\"]([\w@./-]+)['\"]")),
    ("port", re.compile(r"(?:address already in use|EADDRINUSE|port)\D{0,40}?(\d{2,5})\b", re.I)),
    ("column", re.compile(r"(?:no such column|unknown column|has no column named):?\s+['\"`]?([\w.]+)", re.I)),
    ("lock", re.compile(r"['\"]([^'\"\s]+\.lock)['\"]")),
    ("script", re.compile(r"(?:^|\s)(\./[\w./-]+|/[\w./-]+\.(?:sh|py|pl|rb)):[^\n]*(?:permission denied|bad interpreter|not found)", re.I | re.M)),
]


def redact(text: str) -> str:
    for pattern in SECRET:
        text = pattern.sub(lambda m: (m.group(1) if m.groups() else "") + "[redacted]", text)
    return text


def excerpt(output: str, limit: int = 1200) -> str:
    """Keep the lines that say what went wrong; the last loud ones matter most."""
    lines = [l.rstrip() for l in ANSI.sub("", output).splitlines() if l.strip()]
    loud = [l for l in lines if LOUD.search(l)]
    picked = (loud or lines)[-6:]
    return redact("\n".join(picked))[-limit:]


def slots(error: str) -> dict[str, str]:
    found = {}
    for name, pattern in SLOTS:
        m = pattern.search(error)
        if m:
            found[name] = m.group(1)
    return found


def signature(error: str) -> str:
    """The error with its incidental parts removed, so repeats look alike."""
    text = error
    for name, value in slots(error).items():
        text = text.replace(value, "{%s}" % name)
    text = re.sub(r"0x[0-9a-f]+", "{addr}", text, flags=re.I)
    text = re.sub(r"(?:/[\w.@-]+){2,}", "{path}", text)
    text = re.sub(r"\b\d{2,}\b", "{n}", text)
    return re.sub(r"[ \t]+", " ", text).strip()


def generalise(remedy: str, error: str) -> str:
    for name, value in sorted(slots(error).items(), key=lambda kv: -len(kv[1])):
        remedy = re.sub(r"(?<![\w.])" + re.escape(value) + r"(?![\w])", "{%s}" % name, remedy)
    return remedy


def fill(template: str, error: str) -> str | None:
    """Fill a remembered remedy for this error. Slot values come from untrusted
    output, so they are always shell-quoted. None means a value is missing."""
    values = slots(error)
    missing = False

    def sub(m: re.Match) -> str:
        nonlocal missing
        value = values.get(m.group(1))
        if value is None or value.startswith("-"):
            missing = True
            return ""
        return shlex.quote(value)

    names = "|".join(n for n, _ in SLOTS)
    out = re.sub(r"\{(%s)\}" % names, sub, template)
    return None if missing else out


def key(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()[:20]


# A checkpoint rewinds a disk. It cannot recall a pushed commit or a sent request.
# Where a command name can stand, so that a path like /home/sprite/x isn't mistaken for one.
START = r"(?:^|[;&|(`\n]|\b(?:sudo|exec|env|xargs|then|do|nohup|time)\s)\s*(?:\w+=\S*\s+)*(?:[^\s;&|]*/)?"
IRREVERSIBLE = [
    (re.compile(r"\bgit\s+(?:\S+\s+)*push\b"), "pushes to a remote"),
    (re.compile(r"\b(?:npm|yarn|pnpm|cargo|gem|twine|poetry|docker)\s+(?:publish|push|upload|yank|unpublish)\b"), "publishes a package"),
    (re.compile(r"\b(?:curl|wget)\b.*(?:-X\s*(?!GET)|--request|--data|\s-d\b|\s-F\b|--form|--post|-T\b|--upload)"), "sends data over the network"),
    (re.compile(r"\b(?:curl|wget)\b[^|]*\|\s*(?:sudo\s+)?(?:ba|z|da)?sh\b"), "runs a downloaded script"),
    (re.compile(START + r"(?:(?:ssh|scp|sftp|sendmail|mail)(?![\w./-])|rsync\s[^;&|]*:)"), "reaches another machine"),
    (re.compile(START + r"(?:fly|flyctl|sprite|sprite-env|terraform|kubectl|aws|gcloud|gh)(?![\w./-])"), "changes something outside this disk"),
    (re.compile(START + r"(?:shutdown|reboot|halt|poweroff|mkfs\S*)(?![\w./-])"), "stops or wipes the machine"),
]


def irreversible(command: str) -> str | None:
    for pattern, why in IRREVERSIBLE:
        if pattern.search(command):
            return why
    return None
