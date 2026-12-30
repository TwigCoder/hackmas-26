from __future__ import annotations

import re

from ..world import CLEAN, TRACE, App, Refused
from .gateway import Unreachable

MARK = "\n\n<!-- marley:%s -->"
FIELDS = ("title", "body", "state", "labels", "assignees")


class GitHub(App):
    name, title = "github", "GitHub"
    drifts = ("updated", "comments")
    kinds = {
        "issue": {"create": TRACE, "update": CLEAN},
        "comment": {"create": CLEAN, "update": CLEAN, "remove": CLEAN},
    }

    def __init__(self, http, repos: list[str] | None = None, web: bool = True):
        self.http, self._repos, self.web = http, repos, web

    @property
    def repos(self) -> list[str]:
        if self._repos is None:
            rows = self.http("GET", "/user/repos?sort=pushed&per_page=10&affiliation=owner") or []
            self._repos = [r["full_name"] for r in rows if not r.get("archived")]
        return self._repos

    @staticmethod
    def _issue(i: dict) -> dict:
        return {
            "title": i["title"],
            "body": re.sub(r"\s*<!-- marley:[\w-]+ -->", "", i.get("body") or ""),
            "state": i["state"],
            "labels": sorted(
                item["name"] if isinstance(item, dict) else item for item in i.get("labels", [])
            ),
            "assignees": sorted(a["login"] for a in i.get("assignees", [])),
            "updated": (i.get("updated_at") or "")[:10],
            "comments": i.get("comments", 0),
        }

    def _parts(self, ref):
        kind, owner, repo, number = self.tail(ref)
        if not number.isdigit():
            raise Refused(f"{ref} is not a GitHub {kind}")
        return kind, f"{owner}/{repo}", number

    def list(self, kind, repo: str = "", state: str = "open", **query):
        if kind != "issue":
            raise Refused("Open an issue to see its comments")
        out = []
        for name in [repo] if repo else self.repos:
            for i in self.http("GET", f"/repos/{name}/issues?state={state}&per_page=100"):
                if "pull_request" not in i:
                    out.append(
                        {
                            "ref": self.ref("issue", name, i["number"]),
                            "repo": name,
                            **self._issue(i),
                        }
                    )
        return out

    def read(self, ref):
        kind, repo, n = self._parts(ref)
        try:
            if kind == "comment":
                c = self.http("GET", f"/repos/{repo}/issues/comments/{n}")
                return {
                    "body": re.sub(r"\s*<!-- marley:[\w-]+ -->", "", c["body"]),
                    "issue": self.ref("issue", repo, c["issue_url"].rsplit("/", 1)[1]),
                }
            return {"repo": repo, **self._issue(self.http("GET", f"/repos/{repo}/issues/{n}"))}
        except Unreachable as e:
            if e.status in (404, 410):
                return None
            raise

    def create(self, kind, fields, key):
        if kind.startswith("comment"):
            _, repo, n = self._parts(fields["issue"])
            c = self.http(
                "POST", f"/repos/{repo}/issues/{n}/comments", {"body": fields["body"] + MARK % key}
            )
            return self.ref("comment", repo, c["id"])
        repo = (
            kind.split("/", 1)[1]
            if "/" in kind
            else fields.get("repo") or (self.repos[0] if len(self.repos) == 1 else "")
        )
        if not repo:
            raise Refused("Say which repo, for example owner/name")
        body = {k: v for k, v in fields.items() if k in ("title", "labels", "assignees")}
        i = self.http(
            "POST", f"/repos/{repo}/issues", {**body, "body": fields.get("body", "") + MARK % key}
        )
        return self.ref("issue", repo, i["number"])

    def find(self, kind, fields, key):
        if kind.startswith("comment"):
            _, repo, n = self._parts(fields["issue"])
            rows = self.http("GET", f"/repos/{repo}/issues/{n}/comments?per_page=100")
            return next(
                (
                    self.ref("comment", repo, c["id"])
                    for c in rows
                    if f"marley:{key} " in (c["body"] or "")
                ),
                None,
            )
        for repo in [fields["repo"]] if fields.get("repo") else self.repos:
            for i in self.http("GET", f"/repos/{repo}/issues?state=all&per_page=50"):
                if f"marley:{key} " in (i.get("body") or ""):
                    return self.ref("issue", repo, i["number"])
        return None

    def update(self, ref, fields):
        kind, repo, n = self._parts(ref)
        bad = set(fields) - ({"body"} if kind == "comment" else set(FIELDS))
        if bad:
            raise Refused(f"Can't change {', '.join(sorted(bad))} on a GitHub {kind}")
        self.http(
            "PATCH", f"/repos/{repo}/issues/{'comments/' if kind == 'comment' else ''}{n}", fields
        )

    def remove(self, ref):
        kind, repo, n = self._parts(ref)
        if kind == "comment":
            self.http("DELETE", f"/repos/{repo}/issues/comments/{n}")
        else:
            self.http(
                "PATCH",
                f"/repos/{repo}/issues/{n}",
                {"state": "closed", "state_reason": "not_planned"},
            )

    def gone(self, fields):
        return fields is None or fields.get("state") == "closed"

    def link(self, ref):
        kind, repo, n = self._parts(ref)
        if kind != "issue":
            return None
        return f"https://github.com/{repo}/issues/{n}" if self.web else f"{repo}#{n}"
