# Marley

Marley is a personal agent that fixes broken commands. He tries a remedy on a real machine, runs your command again, and if it still fails he **rewinds the whole machine** with a Sprite checkpoint.

There's a catch. The rewind also erases his own memory of having tried. So before every rewind he writes down what happened in Pinecone and waits until he can read it back. When the Sprite restarts, he wakes up with no idea what he did, asks Pinecone, and tries something else.

Built for [Fly.io Hack-mas 2026](https://fly.io/hackmas/). Marley is the ghost who came back to warn someone about repeating his mistakes.

## See it learn

The page has three things you can break. Try them in this order:

1. **The photo cache.** `no such column: format`. Marley learns that deleting the database and rebuilding it works.
2. **Santa's gift list.** Same error, so he does what worked last time. This time it deletes the only copy of the list. He notices, rewinds, and the list is back. The next remedy, a plain migration, works.
3. **Santa's gift list again.** He goes straight to the migration.

Nothing in that story is scripted. The remedies start with no track record, and the order comes from what he has seen work.

## Use it on your own work

Run these on the Sprite:

```sh
python3 -m marley do "npm test"                          # fix a failing command
python3 -m marley fix "npm test" --with "npm ci"         # teach him a fix; he checks it first
python3 -m marley before "npm test"                      # how has this gone wrong here before?
```

A rewind restores the entire Sprite, so give Marley one of his own.

When Pinecone has nothing useful, he can ask a coding agent for one suggestion. Set `MARLEY_HELPER` to a command that reads a prompt and prints a reply, such as `claude -p`. The suggestion gets the same treatment as any other: checkpoint, try, check.

## How Pinecone is used

Marley has one document index and calls it only through the Sprites Pinecone connector, so there is no API key on the Sprite.

| What | Why |
|---|---|
| Full-text and embedding search in one query, fused | Exact tokens like `EADDRINUSE` matter, and so does meaning |
| Hosted reranker | Scores how well each memory matches this error |
| Win and loss records on each memory | A relevant remedy that keeps failing drops down the list |
| Read-back before every rewind | Pinecone is eventually consistent, and Marley is about to delete the only other copy |
| Trial ids as keys | A crash in the middle can replay a write without counting it twice |

Remedies are ranked by relevance times success rate. History from the same project counts four times as much as history from elsewhere. Values such as ports, modules and file names are stored as blanks, so a fix learned for one carries over to another.

## What he won't do

- **Anything a rewind can't undo.** `git push`, `npm publish`, uploads, `ssh` and similar commands are refused. This is a list of patterns and not a sandbox, so limit the Sprite's network policy if you need a hard guarantee.
- **Run commands from the web.** The page can start the three demos and search. Your own commands go through the CLI.
- **Store obvious secrets.** Common key, token and password formats are removed from error text before it is saved. Unusual formats can slip through.

## Deploy

1. In the Fly dashboard, add the **Pinecone** connector. Limit it to Sprites named `hackmas...` with the label `env:production`.
2. Run:

```sh
fly auth login
./scripts/deploy.sh    # private to your Fly organization
./scripts/check.sh     # plays every story on the real Sprite
```

Set `ORG`, `NAME` or `LABEL` to change the defaults.

## Develop

Marley needs only Python 3.10 or later. The tests also need two packages:

```sh
pip install pinecone pytest
python3 -m pytest tests
./scripts/e2e.sh       # the whole story offline, with real process deaths
```

Offline runs use `scripts/fake_pinecone.py`, which checks each request against the official SDK's own request classes and delays reads after writes. Its search is a crude imitation, so it proves the logic and not the retrieval quality.
