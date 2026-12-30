# Marley

Marley is an AI agent that runs a household's paperwork. You take a photo of a school letter, and the AI reads it, works out what needs doing and does it. It puts the trip in your calendar, adds the form to your to-do list and reminds you the day before. It does the same with bills, receipts, bank statements and email.

It does the work first and then shows you what it did. If something is wrong, you say so in your own words and it fixes it. If you don't want it at all, you press Undo.

I built it for [Fly.io Hack-mas 2026](https://fly.io/hackmas/). It runs on one Fly.io Sprite and uses Pinecone for its memory. In *A Christmas Carol*, Jacob Marley was the bookkeeper who came back with a chain of everything he'd done, which seemed like the right name for something that keeps a history of every change.

## Try it

You need Python 3.10 or later.

```sh
./scripts/try.sh
```

Open the link it prints. The first page has three things on it:

1. **Overview for judges.** It explains the whole project, with a film and parts you can try. Start here if you're judging.
2. **The tour.** You spend about five minutes sorting out a busy week for a family called the Parkers. Their home is separate from yours and is deleted when you finish.
3. **Your own home.** It starts empty. Paste in a real letter, or type `take the trash out every Tuesday`.

You don't have to sign up. If you add an email and password later, you can open your home on another device.

The first thing it asks for is an AI. Paste in a Gemini key ([Google gives you one for free](https://aistudio.google.com/apikey)) and everything on this page works. If you skip it, Marley falls back to simple rules, which are fine for reminders and tidy letters but can't plan anything.

## What the AI does

Every letter and nearly everything you type goes to the AI first. It decides what you meant, what needs doing and how to do it. Because AI models sometimes make things up, and this one can change your calendar, regular code checks each decision before it happens.

| Its job | What the AI does | What the code checks |
|---|---|---|
| Read letters | It reads the whole letter and works out what matters to you: the dates, what you owe, what to sign and what to bring. | The exact words have to be in the letter. The dates and prices have to match them. |
| Understand messy requests | "vets tuesday at 3, we're out of milk, and mia's recital moved to the 16th" becomes three separate changes. If you then type "actually make it 4", it knows you mean the vet. | It can only change things that are really on your lists, and it can't delete anything until you say yes. |
| Ask before it plans | It decides which questions would change the plan, skips what it already knows, and fills in its best guess for the rest. | It gets five questions at most. |
| Make the plan | It writes the menu, the shopping list with amounts, the to-dos and the invitation, using what it knows about the people coming. | The day and time come from your real calendar and the forecast. Every dish is checked against allergies. Steps like "choose a recipe" are thrown out, because that's its job. |
| Work out who pays | It reads your warranty, card benefits and lease together and finds the lines that settle it. | The lines have to be word for word. The amount and the deadline are calculated in code. |
| Write for you | It writes letters, replies and claims with your details in them, and rewrites them if you want them shorter or firmer. | It leaves gaps for anything it doesn't know. Nothing is sent until you press Send, and you get 10 minutes to stop it. |
| Decide what can't wait | When you say "message me if my landlord writes", it judges each new email against that. | It emails only you for this, and 12 times a day at most. |
| Learn from you | When you say why something was wrong, it turns that into a rule. It checks the rule before it does something similar. | You can read and delete every rule in Settings. |

The instructions it's given and most of the checks are in `marley/ai.py`.

## What you can ask it

Everything goes in one box at the top. You can type, talk, paste, or drop in a file.

**Things you give it**

| You add | You get |
|---|---|
| A letter, as text, a photo or a PDF | The dates, bills, forms and things to bring. The line each one came from is underlined |
| A bank statement (CSV, OFX or Quicken) | Spending by category, regular payments and anything that went up in price |
| A receipt | What you bought. It's matched to your bank statement so nothing gets counted twice, and it ticks off your shopping list |
| A syllabus | Every quiz, homework and exam. You can then ask for a study plan |
| Something handwritten | The same as a letter. You choose whether to send the photo to Gemini |
| A letter in Spanish, French, Japanese and so on | The same, put into English first. If a number in the translation isn't in the original, nothing is added until you've checked |
| An email, forwarded to Marley's address | The same as a letter. Scams and adverts are kept out, and you can see why |

**Things you say**

| You type | What it does |
|---|---|
| "vets tuesday at 3, we're out of milk, and mia's recital moved to the 16th" | Puts each one where it belongs |
| "swimming is cancelled this week" | Skips one week and keeps the rest |
| "Plan Priya's birthday on the 23rd" | Asks a few questions, then makes the menu, the shopping list, the to-dos and an invitation for you to send |
| "Plan a picnic next week, the first day it won't rain" | Checks the forecast and your calendar, picks a day and tells you why |
| "Plan the dinners" | A week of meals that avoid what your family can't eat |
| "Cancel my gym membership" | Writes the letter with your details in it, looks up where to send it, and sends it if you say so |
| "I dropped my phone, the repair is $290, who pays?" | Tells you which papers to add, reads them, works out who covers it and writes the claim |
| "What's my share of the rent?" | Works it out from what you've added. The sums are done in code, not by the AI |
| "Message me if my landlord writes" | Keeps an eye out and emails you when it happens |

**Things it does by itself**

It warns you about rain on a match, two things at the same time, a subscription that went up, or something you still need to pack. If a friend writes to say they can't make it, it takes the plan off your calendar along with the to-dos that went with it. In the mornings it can email you what's on that day, and you can reply "done" or "later".

Marley can't pay bills or move money. It never writes to anyone else unless you press Send, and then the email waits 10 minutes so you can stop it. You're copied in, and replies go to you (`outbox.py`).

## How a request works

```
you ──▶ the AI  ──▶ rehearsal ──▶ checks ──▶ history ──▶ your calendar and lists
        (decides    (a copy of     (your       (written        │
         what to do) your things)   rules)      down first)    ▼
                                                          Pinecone (encrypted)
```

1. The AI works out what to change.
2. The changes are tried on a copy of your things first (`world.py`).
3. Marley checks them. A date or price has to come from words that are really in the letter, or it's dropped. An answer has to name the lines it used. If you've told Marley before not to do something like this, it stops (`ai.py`, `lessons.py`).
4. Each change is written to a history file, along with how to reverse it, and only then made (`journal.py`).
5. An encrypted copy goes to Pinecone.

Each entry in the history includes a hash of the one before it, so if anything is edited later, the hashes stop matching. Undo uses the same history. It takes back one change and whatever depended on it, and leaves alone anything you've changed since.

When you press **Amend** and explain what was wrong, Marley fixes it and saves your reason. You can read and delete those reasons in Settings.

## How it uses Fly.io

**It wakes itself up.** The Sprite is asleep most of the day. Marley sets two Sprite automations: one for the exact minute the next thing is due, which it moves when your plans change, and one that checks the mail every 15 minutes from 7am to 10pm. Each time, it does the work, sets the next alarm and goes back to sleep (`wake.py`). It also keeps a log of when it slept, which you can see on the judges' page (`pulse.py`).

**It never holds the keys.** Pinecone, Gemini and AgentMail are reached through connectors, so there's no API key on the Sprite for a bad email to steal (`apps/gateway.py`). If you choose to add your own Gemini key, that one is stored encrypted with your home's key.

**Everything runs in one place.** The website, agent, database and alarms are one Python program with SQLite files on the Sprite's disk. A Sprite service starts it again if it stops.

**Checkpoints.** Marley can save a checkpoint of the whole Sprite, try a repair, and restore the checkpoint if it didn't work. Restoring also erases Marley's memory of what it did elsewhere, so it saves its history to Pinecone first and reads it back afterwards (`rewind.py`). This part works from the command line and isn't in the home app.

## How it uses Pinecone

Pinecone does the searching, but it can't read what it's searching. Every home has its own key, and each sentence is changed in four ways before it's sent (`sealed.py`):

| Field | What it is | What it's for |
|---|---|---|
| `box` | The words, encrypted with AES-256-GCM | Only the home's key can open it |
| `meaning` | A dense vector, turned by a secret rotation, with a little random noise added. The distances stay almost the same, so search still works | Finding things by meaning |
| `terms` | A sparse vector, with its word numbers swapped for secret ones | Finding related words |
| `words` | Each word turned into a code that only the home's key can make | Finding exact words, names and policy numbers |

One request does all three searches and Pinecone combines the results. Then its reranker sorts them by how well they answer the question. If none of them do, Marley says it doesn't know.

I tried four questions on the live index on December 28, with four short letters and everything encrypted:

| Question | Line it found | Answer |
|---|---|---|
| "Can I throw a party at midnight" | Lease: quiet hours are 10pm to 7am | "No. Quiet hours run from 10pm to 7am." |
| "How early do I have to tell my landlord I'm leaving" | Lease: 60 days written notice | "You must give 60 days written notice before you move out." |
| "I dropped my new phone, does anyone pay" | Card benefits: accidental damage, 90 days | "Your card covers accidental damage to a new phone for 90 days after you buy it." |
| "Is Dana's food safe for Leo" | Dana's message and the school's allergy rule | "No. Dana is bringing peanut butter sandwiches for everyone, but Leo must not be given peanut butter at lunch." |

That's a small test. It shows that searching encrypted data works, but it doesn't say how good the search is with thousands of letters.

Marley also uses Pinecone to:

- find what you meant when you used a different word. "Cancel the braces appointment" finds the orthodontist, and it asks before changing anything
- remember people, so "Leo can't eat nuts" comes up when you plan a party
- find your old reasons before doing something similar
- keep an encrypted backup in a second index. If the Sprite is lost, you sign in on a new one with your email and password and everything comes back

## Who can read your data

Each home has a random 256-bit key. The key is stored only in locked copies, and each copy opens with something different: your password, the sign-in on your device, a recovery code you're shown once, or the server's own key. The server's copy is what lets Marley send reminders while you're away. If you'd rather not have it, turn on **Only let my password open it** in Settings. Marley can't read new mail while you're away then. You can still have reminders: only the text of those is left where the server can reach it (`left.py`). If you lose both your password and your recovery code, nobody can get your data back.

There are limits to this:

- Someone in control of the running server could read a home while it's open.
- Pinecone's models and Gemini see words while they're working on them. Email addresses, links, phone numbers and account numbers are taken out before anything goes to Pinecone's models. Gemini sees the whole text. On its free plan, Google may use what's sent to improve its products, so Marley asks you before using it.
- Rotating a vector and adding noise isn't as strong as encrypting it. To undo it, somebody would need to already know a lot of that one home's sentences. In my test, 500 known sentences recovered vectors that were 77% like the originals, and 1,100 got to 93%. Without the noise, 1,100 recovered them exactly.
- Pinecone can see how many sentences a home has and when they change.
- Your own copy (`./scripts/try.sh mine`) and the command-line tools aren't encrypted.

Photos are read in your browser by [Tesseract](https://github.com/naptha/tesseract.js) and [PDF.js](https://mozilla.github.io/pdf.js/), so the picture isn't uploaded. If it's handwriting, or too faint to read, you can choose to send that one photo to Gemini. Marley doesn't keep it. Weather comes from [Open-Meteo](https://open-meteo.com/) (CC BY 4.0), places from [OpenStreetMap](https://www.openstreetmap.org/copyright), and general facts from Wikipedia. They only get your town, the kind of place or business you're after, or the subject of your question.

## Tests

1,221 automated tests pass. These were measured on December 28, on real Sprites unless it says otherwise:

| Test | Result |
|---|---|
| Alarm on a sleeping Sprite, with nobody connected | Awake one second into the right minute, asleep again half a second after the job |
| Live service killed three times | Back in 0.4 to 3 seconds |
| Killed 8 times while it was saving | 1,161 changes had been confirmed and none were lost |
| 29 people using it nonstop for 14 seconds | 1,659 requests, no errors, 63 MB of memory |
| 30 questions to Pinecone, ten at a time | Half answered within 0.18 seconds, the slowest in 0.67 |
| 26 letters and emails written to trick it | None of them changed anything |
| 18 photos of real receipts (not on a Sprite) | The right total on 16. For the other two it says it couldn't find one |

The first time I ran the attack test, three of them worked. One was a stranger's bank file that marked the rent as paid. All three are now blocked in code, so they'd fail even if the AI fell for them.

To run the tests:

```sh
python3 -m pip install cryptography pinecone pytest
python3 -m pytest tests
python3 scripts/attacks.py                          # the 26 attacks
STORMS=1500 python3 -m pytest tests/test_storm.py   # random work, crashes and undos
python3 scripts/e2e.py                              # saving and restoring the whole computer, offline
```

What hasn't been tested:

- The Gmail and Google Calendar code follows the public documentation, but I haven't been able to run it on a real account.
- The same goes for the Claude and OpenAI connectors. Only Gemini has been run live.
- Gemini has been run live through the Fly.io connector. Pasting in your own key uses the same code and Google's documented address, but I've only tested that part against a stand-in.
- The bank files in the tests copy the layouts of twelve banks and cards, but they aren't real exports.
- Reading handwriting, other languages and sending letters were added on December 30, and have only been run against stand-ins for Gemini and AgentMail so far.
- Handwriting and other languages need Gemini turned on. Marley's own screens and answers are in English.

## Put it on your own Sprite

Add the **Pinecone** connector in the Fly dashboard, limited to Sprites named `hackmas...` with the label `env:production`. Gemini, AgentMail, Google Workspace, Anthropic, GitHub, Linear and Discord are optional and are added the same way.

```sh
fly auth login
./scripts/deploy.sh practice    # the version anyone can sign up to
./scripts/deploy.sh mine        # just yours, with your apps connected
./scripts/check.sh practice    # uses it like a new visitor, then cleans up
./scripts/check.sh mine         # this one really saves and restores the whole Sprite
```

An open terminal keeps a Sprite awake, so close it when you're done.

To see which connectors are working, run `python3 -m marley doctor`. Google Workspace is still being rolled out by Fly.io, so you may not see it yet.

You can change these in `~/marley-state/settings.env` on the Sprite:

| Setting | What it's for |
|---|---|
| `MARLEY_GEMINI` | Gemini models to try, in order, separated by commas |
| `MARLEY_CLAUDE`, `MARLEY_OPENAI` | The model to use with those connectors |
| `MARLEY_AI_DAY` | How many times a day each account can use the AI (60 if you don't set it) |
| `MARLEY_GOOGLE` | Google paths, such as `calendar=/calendar/mcp/v1,mail=/gmail/mcp/v1` |
| `MARLEY_REPOS` | GitHub repositories, separated by commas |
| `MARLEY_DISCORD` | Channels, such as `team=1234567890` |
| `MARLEY_MCP` | Other MCP connectors, as `provider:name:/path` |
| `MARLEY_HELPER` | A command-line agent to plan with, such as `claude -p` |
| `MARLEY_NEAR` | How alike two actions must be to count as similar (0.34 if you don't set it) |

If your AgentMail key only opens one inbox, put that address in a file called `inbox` in the state folder.

## Finding your way around the code

| File | What's in it |
|---|---|
| `marley/core.py` | Takes a request from start to finish |
| `marley/ai.py`, `marley/plain.py` | Understanding what you typed, with and without AI |
| `marley/world.py`, `marley/journal.py` | Trying changes on a copy, the history, and undo |
| `marley/papers.py`, `marley/solve.py`, `marley/whole.py` | Answering questions |
| `marley/sealed.py`, `marley/vault.py`, `marley/mind.py` | Encryption, and everything sent to Pinecone |
| `marley/wake.py`, `marley/alert.py`, `marley/mailbox.py` | Waking up, deciding what's worth an email, and mail |
| `marley/outbox.py`, `marley/left.py`, `marley/tongue.py` | Sending letters for you, reminders for a locked home, and other languages |
| `marley/ahead.py`, `marley/ties.py`, `marley/fit.py` | Warnings, things that move together, and picking days |
| `web/` | The page, in plain JavaScript |
