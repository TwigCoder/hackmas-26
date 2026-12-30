from __future__ import annotations

from ..world import CLEAN, App, Refused

SHOW = "id identifier title description priority url trashed state { id name } team { id key }"


class Linear(App):
    name, title = "linear", "Linear"
    kinds = {"issue": {"create": CLEAN, "update": CLEAN, "remove": CLEAN}}

    def __init__(self, http):
        self.http, self._teams, self.names = http, None, {}

    def gql(self, query: str, **variables):
        out = self.http("POST", "/graphql", {"query": query, "variables": variables})
        if out.get("errors"):
            raise Refused("Linear: " + out["errors"][0]["message"][:200])
        return out["data"]

    @property
    def teams(self):
        if self._teams is None:
            rows = self.gql("{ teams { nodes { id key states { nodes { id name } } } } }")["teams"][
                "nodes"
            ]
            self._teams = {
                t["key"]: (t["id"], {s["name"]: s["id"] for s in t["states"]["nodes"]})
                for t in rows
            }
        return self._teams

    def link(self, ref):
        return self.names.get(ref)

    def _fields(self, i):
        self.names[self.ref("issue", i["id"])] = i.get("url") or i["identifier"]
        return {
            "title": i["title"],
            "description": i.get("description") or "",
            "priority": i["priority"],
            "state": i["state"]["name"],
            "team": i["team"]["key"],
            "id": i["identifier"],
        }

    def list(self, kind, **query):
        rows = self.gql(f"query {{ issues(first: 100) {{ nodes {{ {SHOW} }} }} }}")["issues"][
            "nodes"
        ]
        return [
            {"ref": self.ref("issue", i["id"]), **self._fields(i)}
            for i in rows
            if not i.get("trashed")
        ]

    def _get(self, ref):
        return self.gql(
            f"query($id: String!) {{ issue(id: $id) {{ {SHOW} }} }}", id=self.tail(ref)[1]
        )["issue"]

    def read(self, ref):
        i = self._get(ref)
        return None if not i or i.get("trashed") else self._fields(i)

    def _input(self, fields, team):
        bad = set(fields) - {"title", "description", "priority", "state", "team"}
        if bad:
            raise Refused(f"Can't set {', '.join(sorted(bad))} on a Linear issue")
        out = {k: v for k, v in fields.items() if k in ("title", "description", "priority")}
        if "state" in fields:
            states = self.teams[team][1]
            if fields["state"] not in states:
                raise Refused(f"No state called {fields['state']}. Choose from {', '.join(states)}")
            out["stateId"] = states[fields["state"]]
        return out

    def create(self, kind, fields, key):
        team = fields.get("team") or next(iter(self.teams))
        i = self.gql(
            "mutation($input: IssueCreateInput!) { issueCreate(input: $input) { issue { id } } }",
            input={
                "id": uuid_from(key),
                "teamId": self.teams[team][0],
                **self._input(fields, team),
            },
        )
        return self.ref("issue", i["issueCreate"]["issue"]["id"])

    def find(self, kind, fields, key):
        ref = self.ref("issue", uuid_from(key))
        try:
            return ref if self.read(ref) else None
        except Refused:
            return None

    def update(self, ref, fields):
        self.gql(
            "mutation($id: String!, $input: IssueUpdateInput!) { issueUpdate(id: $id, input: $input) { success } }",
            id=self.tail(ref)[1],
            input=self._input(fields, self._fields(self._get(ref))["team"]),
        )

    def remove(self, ref):
        self.gql(
            "mutation($id: String!) { issueDelete(id: $id) { success } }", id=self.tail(ref)[1]
        )


def uuid_from(key: str) -> str:
    import uuid

    return str(uuid.UUID(bytes=__import__("hashlib").sha256(key.encode()).digest()[:16], version=4))
