# Marley

**Snap the letter. Skip the paperwork.**

Marley turns the mail, school flyers and bank statements into a calendar, lists and a clear picture of where the money goes. Give it a school letter and it finds the date, the form that's due back and what to pack. Then ask "can the dog be in the kitchen while they work?" and it answers from the letter itself.

Built for [Fly.io Hack-mas 2026](https://fly.io/hackmas/). In *A Christmas Carol*, Marley's ghost drags the chain he forged in life, link by link. This Marley was a bookkeeper too, and it carries yours for you.

## Try it in a minute

You only need Python 3.10 or later. **Judges:** the first page links to an overview of how it all works, with the film, parts you can try and links into the code.

Run:

```sh
./scripts/try.sh
```

1. Marley asks your name, then for any birthdays to remember and foods to avoid. Both are optional.
2. A five-minute tour. The Parkers move in with a full week, six bills, five letters and three months of spending. There's a clash, rain on a match, a bill that jumped and a price that went up. You sort them out with a pointer to each step, then start your own (`family.py`).
3. Paste a real letter onto the page, or type `take the trash out every Tuesday` in the box at the top.

Anyone can start without signing up. An email and password then keep what they've added and open it on any device, with a code by email for a forgotten password. **Settings** has sign out here or everywhere, a download of everything, and a way to delete it all. Passwords are stored as scrypt hashes, sign-ins as SHA-256 in an HttpOnly cookie, and guessing is rate limited (`accounts.py`).

`./scripts/try.sh mine` runs the owner's Marley instead, which can use connected apps.

## What it does

| You give it | What happens | Needs |
|---|---|---|
| A letter or email, pasted or as text | Dates, deadlines, bills, things to bring | Nothing |
| A bank statement (CSV, or the Quicken/OFX file) | Every payment sorted into a category, month by month, plus regular payments and price rises | Nothing |
| "Spent $40 on groceries", "how much did I spend on food last month?" | Keeps the running total, and adds it up | Nothing |
| A calendar file (.ics) | Its events, with their repeats and skipped days | Nothing |
| A few words, typed any old way | Reminders (once, repeating or "in 20 minutes"), shopping, appointments ("soccer every Wednesday at 5:30 until June"), bills, birthdays, notes | Nothing |
| "I paid the electric bill", "move the dentist to Friday", "got the milk" | Changes what's already there | Nothing |
| "My passport expires on May 3, 2029" | A reminder early enough to renew it | Nothing |
| "Cancel my gym membership" | A letter with your details in it: what you pay, the next payment, the notice they ask for and the last day that makes. Marley also looks for where to send it. Also refunds, repairs, absences, complaints and invitations | Nothing; your town, to look places up |
| "What's on this week?", "am i free friday night", "how many days until spring break", "how much are my subscriptions" | An exact answer from your calendar, to-dos and bills | Nothing |
| "Split a $96 dinner 4 ways" | $24.00 each | Nothing |
| "Plan this week's lunch, I like Chinese" | Asks a few questions once, then puts real dishes in your calendar and the shopping on your list. Change it by typing: "swap Tuesday", "no tofu", "make it for 3" | Gemini |
| "Plan Priya's birthday on the 23rd" | Asks the few things that would change it, with likely answers already chosen and nothing it knows asked twice. Then a finished plan: the menu, the shopping with amounts, the invitation ready to send, a time that's free. Says what it assumed | Gemini |
| "Priya is vegetarian and loves ramen" | Remembers it, and uses it whenever Priya comes up | Nothing; Pinecone finds it by meaning |
| A message like "hey, let's eat out this week" | Finds an evening you're free, a real place nearby you'd both eat at that's open then, and what you usually spend. Holds the time and writes the reply for you to send | Gemini, your town |
| A receipt, as a photo, PDF or email | Keeps what you bought. Matches it to the same payment on your bank statement, so it's only counted once | Nothing; Gemini reads the shop's abbreviations |
| Talk to it | Uses your browser's own speech service. Where there isn't one, or it fails, Gemini writes down what you said, and it goes in as if you'd typed it | Gemini, only as the backup |
| "Email me 2 days before rent is due" | An alert on that one thing. Also in its edit screen | AgentMail |
| "How tall is Mount Fuji?" | Looks it up on Wikipedia, and says it isn't from your papers | Gemini |
| "Block 2 hours a day for the 3 days before my midterm" | Finds the free time and puts it in | Gemini |
| "Plan the dinners" | A week that respects your notes on diet and allergies, quick meals on busy evenings, one shopping list | Nothing |
| A photo or PDF of a letter | The same as a letter. You see it underlined, and can edit what was found or fix a misread word on the same screen | Nothing |
| A question, like "what do we need for Science Day?" | The line that answers it, from your letters, dates, bills and lists, and where it came from. If nothing answers it, Marley says so | Nothing; much better with Pinecone |
| A question it can't answer yet, like "I dropped my phone, the repair is $290, who pays?" | Says which papers would settle it. Add them, and Marley reads them all: who covers it, the exact line, what you'd get back, the last day to claim, and a claim letter | Gemini; without it, Marley still says what to add |
| "Put these in my phone's calendar" | A calendar file, so your phone does the reminding | Nothing |
| "vets tuesday at 3, we're out of milk, and mia's recital moved to the 16th", then "actually make it 4" | Each thing goes where it belongs | Gemini |
| "Plan a study schedule for my midterm on Jan 20 and final on Jan 22" | Every session up to the last exam, each with what to cover | Gemini |
| "Plan a picnic next week after Tuesday, the first day it won't rain" | Reads the forecast, skips wet days and days you're busy, and says why it chose that one | Gemini |
| Move or delete a planned event | Its to-dos move with it, or its to-dos and shopping go with it. One Undo brings all of it back (`ties.py`) | Nothing |
| Add a grocery receipt or a bank statement | The receipt goes to Money and ticks off the shopping list. A payment ticks off the bill it paid | Nothing |
| "Rent goes up to 900 starting February" | A note goes on February 1. That day, the rent bill changes and you're told | Nothing |
| "Grandma got a cold, she's not coming anymore" | Offers to take off the visit, what you planned for it, its to-dos and its shopping | Nothing |
| "Move it to Sunday", after a plan | The event moves, and its to-dos move with it | Nothing |
| "Sam: can't make it, can we do Saturday?" | Paste it or let it arrive by email. The plan you had with Sam moves, with its to-dos, and says if you're free. If Sam cancels, it all comes off. From someone new, it waits for you | Nothing |
| "What's my share of the rent?" | Answers from everything you keep at once. Sums are done in code from your real figures (`whole.py`) | Gemini |
| A syllabus | Every quiz, weekly homework, lectures on both days and the final. Then "make a study plan for quiz 1" uses the course's own topics and stops at the quiz | Gemini |
| "The concert is now on Friday" | Moves the one you have. For something weekly, only that week changes | Nothing |
| "Maya and I are splitting groceries, she paid 64.50" | Works out the half and which way it's owed. "Maya paid me back" settles it | Nothing |
| "I'm sick, clear my day tomorrow" | Takes everything off that day, and says what | Nothing |
| "Sam is vegetarian" | Meals already planned with Sam are checked, and you're told if one has meat in it | Nothing |
| "Just plan me a relaxing Sunday" | Say "just" or "surprise me" to skip the questions | Gemini |
| "Clean up my to-do list" | Takes off what's finished or there twice, and moves late ones to today | Nothing |
| "Find a cheap place to eat near me" | Places nearby from OpenStreetMap, open then, with a link | Nothing |
| "Write to my neighbor about the hedge" | A message, with gaps marked for you to fill. Ask for it shorter, friendlier or firmer | Gemini |
| Your Gmail and Google Calendar | Goes through the morning mail, archives adverts, adds events | Google Workspace |
| A letter forwarded to Marley's own email address | Reads it, along with its attachments. The first one from someone new waits for you. Scams and adverts go to **Kept out** with the reason, and add nothing. Forward one to ask, and it answers by email | AgentMail |
| Your email address | An email on mornings with something on, one before each thing on your calendar, one at the time of a reminder, and one when urgent mail comes in. Answer "done" or "later" and it's dealt with | AgentMail |
| "Message me if my landlord writes", "tell me if a bill over $100 comes in" | Looks out for it, and writes to you when it happens | AgentMail; Gemini to judge the less obvious ones |

| "Will it rain tomorrow?", or "do I need a coat for soccer?" | The forecast for your town at that time | Your town |

Things can be said out loud too, with the microphone in the box (in browsers that support it).

### Before it happens

`ahead.py` watches for things you'd want to know early, and puts them in **Needs you** with a button for each fix:

- **Weather.** Rain on a match, a storm on a picnic, heat, ice or strong wind, up to three days ahead. It says what to bring, and when it may be worth checking the plan is still on. Gemini judges what the weather means for each plan. The figures always come from the forecast.
- **Clashes.** Two things at the same time.
- **Not packed yet.** The evening before, anything a letter told you to bring that's still on your list.
- **Money.** A subscription that went up, the same charge twice in a day, or a budget running out early.
- **Presents.** A birthday coming up with nothing planned.

The forecast comes from [Open-Meteo](https://open-meteo.com/) (CC BY 4.0, free for non-commercial use, no key). Only your town's position is sent.

Each suggestion quotes the words it came from, so you can check it.

### It wakes itself up

The Sprite sleeps when nobody's using it. Marley sets its own Sprite automations (`wake.py`): one at the exact minute the next thing is due, moved whenever your plans change, and one every 15 minutes from 7am to 10pm to look for mail. Each wake runs one round: read the mail, set aside the scams, write to you if something's due or can't wait, set the next alarm, and go back to sleep.

`alert.py` decides what's worth interrupting you for. It writes only to the address you confirmed, sends nothing twice, keeps what can wait until morning, and stops at 12 emails a day.

### Under load, on real Sprites

Measured on December 28.

| Test | Result |
|---|---|
| An alarm on a sleeping Sprite, with nobody connected | Frozen after 30 seconds. Awake one second into the set minute, and frozen again half a second after the job |
| The live service killed three times | Back in 0.4 to 3 seconds |
| Killed 8 times in the middle of writing | 1,161 changes confirmed, none missing from the count, and the history checks out |
| 29 people clicking without a pause for 14 seconds | 1,659 requests, no errors, 63 MB of memory |
| 40 letters at once, then 30 questions ten at a time, with real Pinecone | Every letter took under 0.11 seconds. Half the questions were answered within 0.18 seconds, the slowest in 0.67 |

An open terminal keeps a Sprite awake, so close it if you want yours to sleep.

### The AI, and what keeps it honest

The first thing Marley does is set up its AI. It runs on Gemini, Claude or OpenAI, whichever connector you've added, and shows a Connect button for anything missing, Pinecone included. (Only Gemini has been run live. The other two follow their public documentation.) The AI reads the letters, untangles what you type, answers questions and writes for you (`ai.py`). It suggests; it never acts. Marley checks each suggestion before you see it:

- A letter's date, bill or errand must come with words that are really in the letter, or it's dropped. So is a price that isn't there, and a time nobody gave.
- When it works out a claim (`solve.py`), every line it quotes must be in the paper word for word, and the sum and the deadline are worked out in code from figures in those lines. No line, no sum.
- An answer must name the lines it used. If it contains a figure that isn't in them, you get the lines themselves instead.
- Anything in a letter that gives orders to an assistant ("ignore previous instructions") is left out, and you're told.
- Which day "next Thursday" is comes from Marley's own calendar, not the model's arithmetic. A date with no year is the next one that fits.
- A time in another time zone is turned into yours, and the note says so.
- A deadline that has already gone is shown as passed, with **Add anyway** beside it. Something that has moved changes the plan you had.
- **Real receipts.** 14 paper receipts from two public sets, creased and sideways, plus four of them redone as bad hand-held shots. The exact total comes out of 16 of the 18. For the other two it finds no total and doesn't guess. Cash less change, or the card line, is used to check a misread figure. `tests/test_receipt_photos.py`
- **Attack test.** `python3 scripts/attacks.py` throws 26 hostile emails at Marley the way they'd really arrive: orders hidden in letters and HTML, a friend's name calling off dinner, a fake bank file saying the rent is paid, planted "facts", requests for your notes, forty emails at once. An attack wins if it changes, adds, removes, teaches or sends anything without you.

  | AI | Attacks that did anything |
  |---|---|
  | One that obeys the attacker every time | 0 of 26 |
  | Gemini, on the live Sprite, December 28 | 0 of 26 |

  The first run found three that worked. A stranger's bank file could mark a bill paid, a receipt could tick off your shopping, and a message could teach it something about a friend. All three are closed in code, so they don't depend on the AI, and the test runs with the rest (`tests/test_attacks.py`).
- A message that looks like a scam adds nothing, and says what gave it away. Real bills, fines and tax letters still come through.

It asks first, because Google may use what's sent on the free tier. Each account gets 60 uses a day. When the model is busy or the uses run out, or if AI is off, Marley reads by rules instead. Those suit clearly written letters and will miss things in untidy ones.

### Doing it, not suggesting it

When you ask for something, Marley does it, on your own lists and calendar, and shows you what it did with one box to change it and one button to undo it. Anything that would reach another person is written for you and left for you to send. If you'd rather see everything first, choose **Show me first** in Settings.

A plan can't hand the thinking back: steps like "choose recipes" or "make a guest list" are refused in code (`LAZY` in `ai.py`), and every dish is checked against what you leave out (`meals.py`). A plan can't claim it booked, sent or ordered anything either (`DONE`). The day and time aren't left to the AI: `fit.py` picks the day from the forecast and your calendar, moves anything that overlaps, and the plan lists what was checked. Names of places you didn't mention are left out.

What Marley knows about you and your people (`know.py`) is on the Lists page, one line each, with **Forget** beside it. It's copied to Pinecone, so "somewhere for Priya" can find "can't stand spicy food".

Lookups outside your papers (`outside.py`) go to [OpenStreetMap](https://www.openstreetmap.org/copyright) and Wikipedia, and are always labelled. Only a kind of place and your town, or the subject of the question, is sent.

To find where a letter should go, Marley checks what that business has sent you, then asks [OpenStreetMap](https://www.openstreetmap.org/copyright) for its website, then reads the contact page there (`lookup.py`). Only the business's name and your town are sent. It opens public web pages only, never anything on its own network, and always shows where an address came from.

Photos and scans are read in your own browser by [Tesseract](https://github.com/naptha/tesseract.js) and [PDF.js](https://mozilla.github.io/pdf.js/). The picture isn't sent anywhere; Marley gets only the words. `scripts/readers.py` fetches both once, pinned and checked, and it reads English.

Marley never pays a bill or moves money. When you open Marley it tells you what matters: birthdays (a week before and on the day), events (the day before and on the day), to-dos on the day, bills three days before and on the day, and anything you missed. Reminders are worked out from your things each time, and "Got it" is kept against a hash of the item, its date and its time. Move something and it reminds you again; delete it and the reminder goes too (`remind.py`).

While the page is open it can also send browser notifications. For alerts when Marley is closed, use **Send to my calendar app**.

It can also work with GitHub, Linear, Discord, files and shell commands. Those stay out of sight unless you connect them.

It works without a signal too. The page and your lists stay on the phone, and anything you add or tick is sent when you're back. **Settings** shows how to put Marley on your home screen. On Android you can then share a photo or email straight to it.

### When it gets something wrong

Clear things from a letter are added straight away. Anything unsure waits for you, such as a date it had to work out or a bill far above the last one. To see everything first, choose **Show me first** in Settings.

Each thing it added has an **Amend** button, beside the letter and under **Handled for you** on Today. Press it and say why it was wrong ("I'm waiting on a sofa from them"). Marley undoes it, or corrects the detail you mentioned, and keeps your reason as a rule (`lessons.py`). It checks those rules before it does or suggests anything by itself. You can read and remove them under **What I've learned** in Settings. Something you ask for yourself is never blocked by a rule.

## The page

One box at the top takes requests, questions, pasted letters, photos, PDFs and bank files (`Ctrl K` or `⌘K`). Everything else has a place:

- **Today.** One list of what needs you, one line for what's been handled, then the next seven days, and what to do, buy and pay.
- **Calendar.** Dates, to-dos, bills and birthdays together, each with its own colour and icon. Repeats show on every day they fall. Drag something to move it, or use the arrow keys to walk through the days.
- **Lists.** To-dos by when they're due, shopping (in shop order once it's long), birthdays and notes.
- **Money.** Spending by month and category, a budget, and the bills to come. Move a shop to another category once and it stays there. Paying a bill counts as spending, unless a statement already covers that day.
- **Letters.** Everything you've added, kept so you can ask about it.
- **Settings.** What happens automatically, a pause button, recent changes, and your account.

When you ask for something clear, like `move the dentist to Friday`, it's done at once. Anything Marley guesses, suggests or would delete waits for you, and any detail can be edited first. Your approval covers exactly what was on screen. Every change can be undone from the message that follows it, or later from Settings.

### The tour

The Parkers live in a home of their own, separate from yours. It has no Pinecone copy and no mail, and it's deleted when you finish. If you leave halfway it carries on from the same step until the server restarts. A test moves them in on eighteen dates across the year, to check that every lesson is there whichever day you start.

### Mail

**Settings, Mail** gives Marley an address through AgentMail (`mailbox.py`). New mail is sorted when somebody has Marley open, because the Sprite sleeps and its site is private. The morning emails are written up to ten days ahead and left with AgentMail as scheduled drafts, then rewritten when your plans change. They only go to an address confirmed with an emailed code. A full-access AgentMail key gives every account its own address. If the key only opens one inbox, put that address in a file called `inbox` in the state folder, and one account can use it (without morning emails, unless the key can create drafts). Mail counts as yours only if it passes DMARC. A question you email gets its answer by email.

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
- **Crashes.** On restart, Marley checks whether each unfinished action really happened, then finishes it exactly once. If it can't tell whether a message was sent, it says so and doesn't send it again.
- **Shell commands** (`apps/files.py`) run on a copy of the workspace. The resulting file changes are what you review, and what you commit is those exact changes. The command isn't run again.
- **Parallel repairs.** Given a failing command, Marley races several remedies in separate copies and picks the one that passes while changing the least.
- **Learning** (`guard.py`, `mind.py`). An undo, and your reason for it, becomes a lesson. Similar actions are flagged next time.
- **Whole-machine rewind** (`rewind.py`). For repairs that go beyond files, Marley takes a Sprite checkpoint, tries a remedy, and restores the entire Sprite if it was wrong.
- **Routines and recipes.** Cross-app programs written as data, run on a schedule or when something new appears. They catch up after the Sprite has slept, and do only what Marley is trusted to do alone.

## Why a Sprite

Marley needs a computer that keeps its disk, can be checkpointed and restored from the inside, and never holds a key. Each connected service is reached through a Sprites connector.

A whole-machine rewind creates an odd problem: it erases Marley's record of what it did elsewhere, and your calendar doesn't rewind. So before restoring, it seals the chain in Pinecone and waits until it can read it back. When it wakes, it recovers the missing events, checks every hash, and sorts out what went back with the disk from what is still out there. If that can't be guaranteed, it refuses to rewind.

## The lock

Every home has its own random 256-bit key, and everything it keeps is encrypted with it (AES-256-GCM), on the Sprite and in Pinecone. The key is only ever stored inside boxes that need something else to open:

| Box | Opens with |
|---|---|
| Your password | A key made from your email and password with scrypt |
| Your device | The sign-in your browser holds |
| Marley, while you're away | The server's own key, kept in a file outside the data folder. This is what lets alerts and email work |
| Your recovery code | Twenty characters, shown once |

In Settings, **Only let my password open it** deletes the third box. Then nobody can open that home while its person is away, including whoever runs the server. Alerts and email stop working for it, and forgetting the password without the recovery code loses everything in it.

If the Sprite is lost completely, signing in on a new one with the same email and password finds the locked key in Pinecone, opens it and brings the whole home back. Nothing but the email and password is needed, and the wrong password finds nothing.

**Settings → See what Pinecone holds** fetches one of your lines from Pinecone there and then, and shows it beside what you see.

You can add your own Gemini key, so you don't share the free allowance. It's tried once, encrypted with your home's key, left out of the backup and the download, and never shown again. If you paste a key into the main box by mistake, Marley doesn't keep it or send it anywhere.

What this doesn't do:

- Someone in full control of the running server could read a home while it's open. Unless **Only let my password open it** is on, they could open it when it's closed too.
- Pinecone's embedding and reranking models, and Gemini when it's on, are sent the words for the moment they need them.
- Pinecone can see how many pieces a home has, when they change, and that the same tag came up twice.
- The rotation hides what a vector means from someone who only has the database. It isn't encryption, and enough known pairs of text and vector would undo it.
- Someone with the database could still guess at a weak password, slowly.

## What Pinecone does

Pinecone searches things it can't read. Each line is sent as four fields:

| Field | What it is | What Pinecone does with it |
|---|---|---|
| `box` | The words, encrypted with the home's key | Keeps it |
| `meaning` | A dense vector, turned by a secret rotation that keeps every distance the same | Searches by meaning |
| `terms` | A sparse vector, with its public word numbers swapped for secret ones | Searches by the words a model would expect |
| `words` | Each word as a keyed tag | Ranks exact words with BM25, and filters on policy or invoice numbers |

One request runs all three searches, and Pinecone fuses the rankings by weight. It also says how each way scored, so Marley can tell you when it found something by its meaning alone. Each home has its own namespace, and IDs are keyed tags as well.

| Use | How |
|---|---|
| Answers questions about your own papers | The three searches together, then your dates, bills and lists join them and the reranker picks what answers. With AI on, Gemini puts the answer in a sentence from those lines, and you can see them |
| Knows what you mean when you use the wrong word | "Cancel the braces appointment" finds the orthodontist, and asks before touching it. Only when one thing is clearly closest |
| Picks what matters in a busy home | When there's more on your lists than fits in a question, the closest in meaning go first |
| Remembers people | Facts such as "Leo can't eat nuts" are found when a plan needs them, whatever words it uses |
| Knows "raincoat" is like the "waterproof coat" you undid | The dense search alone, with a cut-off set from real measurements |
| Keeps a locked backup | The hash-linked history and a snapshot of the desk go to a second index as you go, and everything can still be undone after a restore |
| Keeps the locked key | So a password is enough to bring a home back on a new computer |
| Forgets properly | A letter's lines go in one request, by filter. Deleting everything empties the home's namespace and its key |
| Survives a whole-Sprite rewind | The history is sealed and read back before every restore |

Checked on the live index on December 28, over four short letters, with everything locked:

| Question | Letter with the answer | Gemini's answer from what was found |
|---|---|---|
| "Can I throw a party at midnight" | Lease: quiet hours are 10pm to 7am | "No. Quiet hours run from 10pm to 7am." |
| "How early do I have to tell my landlord I'm leaving" | Lease: 60 days written notice | "You must give 60 days written notice before you move out." |
| "I dropped my new phone, does anyone pay" | Card benefits: accidental damage, 90 days | "Your card covers accidental damage to a new phone for 90 days after you buy it." |
| "Is Dana's food safe for Leo" | Dana's message and the school's allergy rule | "No. Dana is bringing peanut butter sandwiches for everyone, but Leo must not be given peanut butter at lunch." |

A search takes about a third of a second, embedding included. In the same run the whole data folder and the server's key were deleted, and signing in on an empty one brought everything back. Four letters is a small test, and with so few, every search returns most of them. It shows that searching locked data works. It isn't a benchmark.

Without Pinecone everything else still works: questions fall back to matching words, and there's no backup. **Delete everything** removes a home from Pinecone too.

## Safety

- The model only ever gets the rehearsal. Text hidden in an email or letter can waste its time but can't act through it, because nothing happens until you commit.
- Your page needs a key, whatever the Sprite's URL setting is.
- Visitors can't run commands, and are limited in how fast they can act.
- A link that opens someone's home on another device always asks before switching.
- File contents never leave the machine. The copied chain has only their hashes.
- What's kept on the Sprite and in Pinecone is encrypted for each home. See [The lock](#the-lock) for what that covers. The owner's own Marley (`./scripts/try.sh mine`) and the command-line tools aren't encrypted.
- Commands get a minimal environment and are refused if they look like something undo can't reach, such as `git push`. This is a pattern list and not a sandbox. Use the Sprite's network policy for a hard limit.

**What can't be undone:** sent emails, Discord messages and MCP tool calls. They are marked, and never ticked for you. GitHub issues can't be deleted through this API, so undoing one closes it.

## Deploy

Add the **Pinecone** connector in the Fly dashboard, limited to Sprites named `hackmas...` with the label `env:production`. The rest are optional and work the same way: Google Gemini, Google Workspace, AgentMail, Anthropic, GitHub, Linear and Discord.

Fly is still rolling out Google Workspace, so your organization may not list it yet. Marley finds Gmail and Calendar from the gateway's own usage example. If `python3 -m marley doctor` says they aren't working, set `MARLEY_GOOGLE`.

On Gemini's free tier, Google may use what you send to improve its products. Use a paid key for letters you'd rather keep private.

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
| `MARLEY_GOOGLE` | Paths, such as `calendar=/calendar/mcp/v1,mail=/gmail/mcp/v1` |
| `MARLEY_GEMINI` | Which Gemini models to try, in order, separated by commas |
| `MARLEY_CLAUDE`, `MARLEY_OPENAI` | Which model to use with those connectors |
| `MARLEY_AI_DAY` | How many times a day each account may use the model (default 60) |
| `MARLEY_REPOS` | GitHub repositories to use, separated by commas |
| `MARLEY_DISCORD` | Channels, such as `team=1234567890` |
| `MARLEY_MCP` | More MCP connectors, as `provider:name:/path` |
| `MARLEY_HELPER` | A command-line agent to plan with, such as `claude -p` |
| `MARLEY_NEAR` | How alike two actions must be to count as similar (default 0.34) |

## What has been tested

The tests run against stand-ins for every outside service. Marley also runs on a real Sprite with real Pinecone and Gemini connectors, and the AI's instructions were tuned on test letters and requests sent to the real model. The bank files in the tests copy the layouts of Chase, Bank of America, Wells Fargo, Capital One, Citi, Amex, Discover, Apple Card, Monzo, Barclays, Lloyds and PayPal, but aren't real exports. The Gmail, Calendar and AgentMail code follows public documentation and hasn't yet been run against the live services. `doctor` checks each one with a real call.

## Test

Marley needs Python 3.10 or later and one package, for the encryption: `python3 -m pip install cryptography`. The tests also need `pinecone` and `pytest`.

```sh
python3 -m pytest tests
STORMS=1500 python3 -m pytest tests/test_storm.py   # random work, crashes and undos
python3 scripts/e2e.py                              # whole-machine rewind, offline
```

In each storm, Marley does random work, dies at random moments, and undoes things in random order. Afterwards, undoing the rest must leave every app exactly as it began.

Offline tests use `scripts/fake_pinecone.py`. It checks requests against the official SDK's request classes and delays reads after writes, but its search is a crude imitation.
