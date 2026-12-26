# Marley

**A personal agent you can undo.**

Marley works across your apps: GitHub, Linear, Discord, tasks, files, shell commands and any MCP server. Ask for something and he rehearses it first, in a private overlay of your real apps. You see every change before it happens. Once it's real, every action is a link in a chain, and you can take back any single one.

Built for [Fly.io Hack-mas 2026](https://fly.io/hackmas/). In *A Christmas Carol*, Marley's ghost drags the chain he forged in life, link by link. This Marley lets you break a link.

## Try it in a minute

To run it on your own computer with pretend apps, you only need Python 3.10 or later:

```sh
./scripts/try.sh
```

The practice page gives every visitor their own pretend GitHub, Linear and Discord. The real adapters talk to them.

1. You arrive mid-morning. Marley has already tidied some issues on his own, and one bigger job is waiting for you.
2. Do the seven changes he suggests. He left the Discord message for you to decide, because it can't be undone.
3. Press **Have someone else edit an issue**, then undo one link. Only what depended on it goes too, and the other person's edit stays.
4. Type `remind me to ring Mum tomorrow at 6pm`, `close #44` or `fix a broken command` in the box at the top.

## The page

Everything is on one page, in the order you need it.

- **The brief.** One sentence: what Marley did, what needs you, what's next.
- **One box** to ask for something, find anything, or run anything (`Ctrl K` or `⌘K`).
- **Decisions**, with the exceptions already picked out. Edit the wording before you agree. Your approval covers exactly what was on screen, and is refused if the proposal has changed.
- **The chain.** Undo one link, a whole job, or everything since a point in time.
- **What he may do alone**, set for each kind of action. Agree to something five times without taking it back and he offers to stop asking. Undo something he did alone and he goes back to asking. What can't be fully undone always needs you.
- **Stop.** It takes hold between two actions, lasts until you start him again, and tells you what did and didn't happen.

## How it works

```
 your request ─▶ planner ─▶ rehearsal ─▶ guard ─▶ you ─▶ live ─▶ apps
                 (model or   (overlay:     (rules,          (journals first,
                  recipe)     reads real,   past undos,      then acts)
                              writes don't) permanence)          │
                                                                 ▼
                                      Pinecone  ◀── copy ──  the chain
```

- **Rehearsal** (`world.py`). Reads come from your apps and writes land in a copy-on-write overlay. A planner sees its own changes as if they were real, including things it has just "created". Placeholders become real references when you commit.
- **The chain** (`journal.py`). An append-only, hash-linked event log in SQLite. Each action is recorded before it happens, with what is needed to reverse it.
- **Undo** (`world.py`). Follows dependencies, so undoing one action takes only what relied on it. Each field is merged three ways, so other people's later edits are kept. A true conflict is left alone and reported.
- **Crashes.** On restart, Marley checks whether each unfinished action really happened, then finishes it exactly once. If he can't tell whether a message was sent, he says so and doesn't send it again.
- **Shell commands** (`apps/files.py`) run on a copy of the workspace. The resulting file changes are what you review, and what you commit is those exact changes. The command isn't run again.
- **Parallel repairs.** Given a failing command, Marley races several remedies in separate copies and picks the one that passes while changing the least.
- **Learning** (`guard.py`, `mind.py`). An undo, and your reason for it, becomes a lesson. Similar actions are flagged next time.
- **Whole-machine rewind** (`rewind.py`). For repairs that go beyond files, Marley takes a Sprite checkpoint, tries a remedy, and restores the entire Sprite if it was wrong.
- **Routines and recipes.** Cross-app programs written as data, run on a schedule or when something new appears. They catch up after the Sprite has slept, and do only what Marley is trusted to do alone.

## Why a Sprite

Marley needs a computer that keeps its disk, can be checkpointed and restored from the inside, and never holds a key. Each connected service is reached through a Sprites connector.

A whole-machine rewind creates an odd problem: it erases Marley's record of what he did elsewhere, and GitHub doesn't rewind. So before restoring, he seals the chain in Pinecone and waits until he can read it back. When he wakes, he recovers the missing events, checks every hash, and sorts out what went back with the disk from what is still out there. If that can't be guaranteed, he refuses to rewind.

## What Pinecone does

| Use | Feature |
|---|---|
| Knowledge that survives a machine rewind | Documents API, with read-back before every restore |
| "You undid something like this" | Integrated embeddings, searched by meaning |
| Matching an error to remedies that worked | Full-text and embeddings fused, then reranked and weighted by track record |
| Lessons shared between your Sprites | Metadata filters |

Without Pinecone everything else still works, using a local word search. The exception is the whole-machine rewind.

## Safety

- The model only ever gets the rehearsal. Text hidden in an issue can waste its time but can't act through it, because nothing happens until you commit.
- Your page needs a key, whatever the Sprite's URL setting is.
- Practice visitors can't choose commands. They can only run the bundled example.
- File contents never leave the machine. The copied chain has only their hashes.
- The chain does include text from your apps, such as issue titles and bodies, and it's copied to your own Pinecone project. Don't connect Pinecone if you don't want that.
- Commands get a minimal environment and are refused if they look like something undo can't reach, such as `git push`. This is a pattern list and not a sandbox. Use the Sprite's network policy for a hard limit.

**What can't be undone:** Discord messages and MCP tool calls. They are marked, and never ticked for you. GitHub issues can't be deleted through this API, so undoing one closes it.

## Deploy

Add the **Pinecone** connector in the Fly dashboard, limited to Sprites named `hackmas...` with the label `env:production`. GitHub, Linear, Discord and Anthropic are optional and work the same way.

```sh
fly auth login
./scripts/deploy.sh practice    # the page for visitors
./scripts/deploy.sh mine        # your own, with your apps
./scripts/check.sh practice
./scripts/check.sh mine         # includes real whole-Sprite rewinds
```

Settings go in `~/marley-state/settings.env` on the Sprite:

| Setting | Meaning |
|---|---|
| `MARLEY_REPOS` | GitHub repositories to use, separated by commas |
| `MARLEY_DISCORD` | Channels, such as `team=1234567890` |
| `MARLEY_MCP` | More MCP connectors, as `provider:name:/path` |
| `MARLEY_HELPER` | A command-line agent to plan with, such as `claude -p` |
| `MARLEY_NEAR` | How alike two actions must be to count as similar (default 0.6) |

Reminders, notes, appointments and simple issue chores work without a model. Open-ended requests need one: an Anthropic connector or `MARLEY_HELPER`. Reminders appear on the page; Marley doesn't send notifications.

## Test

Marley uses only the Python standard library, version 3.10 or later. The tests need `pip install pinecone pytest`.

```sh
python3 -m pytest tests
STORMS=1500 python3 -m pytest tests/test_storm.py   # random work, crashes and undos
python3 scripts/e2e.py                              # whole-machine rewind, offline
```

In each storm, Marley does random work, dies at random moments, and undoes things in random order. Afterwards, undoing the rest must leave every app exactly as it began.

Offline tests use `scripts/fake_pinecone.py`. It checks requests against the official SDK's request classes and delays reads after writes, but its search is a crude imitation.
