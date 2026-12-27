'use strict';
/* The first visit, the tour, reading letters, writing letters, and answers. */

// ---- the welcome
let first = null;
const wants = () => S && !S.you.welcomed && !S.practice;
function paper(letter, notes) {
  return el('figure', { class: 'paper' }, el('div', { class: 'from' }, letter.from), el('div', { class: 'typed' }, letter.parts.map(([t, n], i) => n ? [el('mark', {}, t), notes ? el('em', {}, n) : ''] : notes && i ? t.replace(/^\.\n/, '') : t)));
}
function personRow() {
  const row = el('div', { class: 'person' }, el('input', { type: 'text', 'aria-label': 'Name', placeholder: 'Name', autocomplete: 'off', maxlength: '40' }), ...(S.you.us ? [monthPick('', 'Birthday'), dayPick('', 'Birthday')] : [dayPick('', 'Birthday'), monthPick('', 'Birthday')]),
    el('button', { class: 'act', type: 'button', 'aria-label': 'Remove this person', onclick: () => { const box = row.parentElement; row.remove(); if (!box.children.length) box.append(personRow()); } }, 'Remove'));
  return row;
}
function peopleIn(box) {
  return [...box.children].map(r => { const [a, b] = r.querySelectorAll('select'), [day, month] = S.you.us ? [b, a] : [a, b]; return { row: r, name: r.querySelector('input').value.trim(), day: day.value, month: month.value, first: a }; }).filter(p => p.name || p.day || p.month).map(p => {
    if (!p.name) { p.row.querySelector('input').focus(); throw Error('Whose birthday is that? Add a name, or remove the line.'); }
    if (!p.day || !p.month) { p.first.focus(); throw Error(`When is ${p.name}’s birthday? Choose the day and the month.`); }
    return { name: p.name, birthday: `${p.month}-${p.day}` };
  });
}
function firstPage() {
  const wrong = el('p', { class: 'say', role: 'alert', hidden: true }), fail = t => { wrong.textContent = t; wrong.hidden = !t; };
  const name = el('input', { type: 'text', id: 'myname', autocomplete: 'given-name', maxlength: '40' });
  const one = el('form', { class: 'step', onsubmit: e => { e.preventDefault(); go(1); } }, 
    el('h1', {}, 'Snap the letter. Skip the paperwork.'),
    el('p', { class: 'big' }, 'I’m Marley. Show me the mail, a school flyer or a bank statement, and I’ll fill in your calendar, your to-do list and where the money goes.'),
    el('label', { class: 'field' }, el('span', {}, 'What’s your first name?'), name), el('div', { class: 'go' }, el('button', { class: 'btn main' }, 'Get started'), el('button', { class: 'act', type: 'button', onclick: () => { location.hash = 'pretend'; } }, 'See an example first')),
    el('p', { class: 'fine' }, `Only this browser can open your account. ${S.pinecone.connected ? 'What you add is saved here and backed up to the owner’s Pinecone database.' : 'What you add is saved on the computer running Marley.'} I never spend money or send anything myself.`));
  const people = el('div', { class: 'people' }, personRow()), chip = f => el('button', { type: 'button', 'aria-pressed': 'false', onclick: e => { const b = e.currentTarget; b.setAttribute('aria-pressed', String(b.getAttribute('aria-pressed') !== 'true')); } }, f);
  const diets = S.you.food.slice(0, 3).map(chip), avoid = S.you.food.slice(3).map(chip);
  diets.forEach(b => b.addEventListener('click', () => diets.forEach(x => { if (x !== b) x.setAttribute('aria-pressed', 'false'); })));
  const done = async (skip, b) => {
    fail('');
    try {
      const who = skip ? [] : peopleIn(people); b.disabled = true;
      S = await api('welcome', { name: name.value, people: who, food: skip ? [] : [...diets, ...avoid].filter(x => x.getAttribute('aria-pressed') === 'true').map(x => x.textContent) });
      first = null; await refresh(); scrollTo(0, 0); const h = document.querySelector('#tour .btn.main'); if (h) h.focus({ preventScroll: true });
    } catch (e) { fail(e.message); b.disabled = false; }
  };
  const ai = el('div', { class: 'step', hidden: true }), brain = again => {
    const a = S.ai, choose = async on => { try { if (a.there) await api('ai', { on }); go(2); } catch (e) { look1.textContent = e.message; } }, look1 = el('p', { class: 'hint', role: 'status' });
    const check = async b => { b.disabled = true; b.textContent = 'Checking'; try { S = await api('connect', {}); brain(true); if (!S.ai.there) ai.querySelector('[role=status]').textContent = 'Nothing’s connected yet. It can take a few seconds after you finish on Fly.io.'; } catch (e) { look1.textContent = e.message; b.disabled = false; b.textContent = 'Check again'; } };
    ai.replaceChildren(el('h1', { tabindex: '-1' }, a.there ? 'Turn on your AI' : 'Connect an AI'), el('p', { class: 'big' }, 'The AI does the work here. It reads your letters, understands messy requests, makes plans and answers questions.'), plugs(),
      a.there ? el('p', { class: 'hint' }, aiSays().split('. ').slice(1).join('. ')) : el('p', { class: 'hint' }, 'Connect one on Fly.io, then come back here. Your key stays with Fly.io, and I never see it.'), look1,
      el('div', { class: 'go' }, a.there ? el('button', { class: 'btn main', type: 'button', onclick: () => choose(true) }, `Turn on ${a.name}`) : el('button', { class: 'btn main', type: 'button', onclick: e => check(e.currentTarget) }, 'Check again'),
        el('button', { class: 'btn', type: 'button', onclick: () => choose(false) }, 'Carry on without AI'), el('button', { class: 'act', type: 'button', onclick: () => go(0) }, 'Back')));
    if (again) ai.querySelector('h1').focus({ preventScroll: true });
  };
  brain();
  const two = el('form', { class: 'step', hidden: true, onsubmit: e => { e.preventDefault(); done(false, two.querySelector('.main')); } }, el('h1', { tabindex: '-1' }, 'Two quick things'),
    el('p', { class: 'big' }, 'Both are optional, and you can change them later.'),
    el('h2', {}, 'Birthdays to remember'), el('p', { class: 'hint' }, 'I’ll remind you in time to get a present.'), people, el('button', { class: 'act', type: 'button', onclick: () => { people.append(personRow()); people.lastElementChild.querySelector('input').focus(); } }, 'Add another'),
    el('h2', {}, 'Food'), el('p', { class: 'hint' }, 'I’ll use this when you ask me to plan dinners.'), el('div', { class: 'chips' }, el('div', { role: 'group', 'aria-label': 'Diet' }, el('span', {}, 'Diet'), diets), el('div', { role: 'group', 'aria-label': 'Allergies' }, el('span', {}, 'Allergies'), avoid)), wrong,
    el('div', { class: 'go' }, el('button', { class: 'btn main' }, 'Continue'), el('button', { class: 'btn', type: 'button', onclick: e => done(true, e.currentTarget) }, 'Skip'), el('button', { class: 'act', type: 'button', onclick: () => go(1) }, 'Back')));
  two.addEventListener('input', () => fail(''));
  const side = el('div', { class: 'show' }, paper(S.you.letter, true));
  const go = n => { [one, ai, two].forEach((x, i) => { x.hidden = i !== n; }); side.hidden = n !== 0; (n ? [one, ai, two][n].querySelector('h1') : name).focus({ preventScroll: true }); scrollTo(0, 0); };
  return el('main', { class: 'first' }, el('div', { class: 'mark' }, 'Marley'), el('div', { class: 'two' }, el('div', {}, one, ai, two), side));
}

// A link from another device. Never followed without asking, in case someone else sent it.
function arrival(id) {
  const back = () => { history.replaceState(null, '', location.pathname); location.reload(); };
  document.body.classList.add('at-first');
  $('first').replaceChildren(el('main', { class: 'first' }, el('div', { class: 'mark' }, 'Marley'), el('div', { class: 'step' }, el('h1', {}, 'Open this account here?'),
    el('p', { class: 'big' }, 'This link opens an account from another device. Only continue if it’s yours, or if someone you live with shared it with you.'),
    el('div', { class: 'go' }, el('button', { class: 'btn main', type: 'button', onclick: () => { store.set('visitor-before', store.get('visitor') || ''); store.set('visitor', id); store.set('kept', '1'); back(); } }, 'Open it'), el('button', { class: 'btn', type: 'button', onclick: back }, 'Cancel')))));
}

// ---- the tour: each step is done when you have really done it
const TOUR_END = 6;
function tourAt() {
  const t = S.you.tour; if (t.over || S.practice) return null;
  const given = S.proposals.filter(p => p.given && p.at >= t.from), made = S.links.filter(l => l.at >= t.from && given.some(p => p.id === l.run));
  if (!given.some(p => p.changes.length && p.status !== 'dismissed') && !made.length) return 0;
  if (!made.length) return 1;
  const n = ['tour-cal', 'tour-say', 'tour-money', 'tour-ask'].findIndex(k => store.get(k) !== String(t.from));
  return n < 0 ? TOUR_END : n + 2;
}
// What the practice letter turned into, by the page it's on.
function wentTo() {
  const runs = new Set(S.proposals.filter(p => p.given && p.at >= S.you.tour.from).map(p => p.id)), refs = new Set(S.links.filter(l => runs.has(l.run) && l.status === 'done').map(l => l.ref)), mine = k => S.desk[k].filter(x => refs.has(x.ref));
  const e = mine('event')[0], b = mine('bill')[0], t = mine('task')[0], i = mine('item');
  return [e && ['calendar', 'Calendar', `${e.title}, ${longDay(e.start)}`], b && ['money', 'Money', `${b.title}, ${cash(b)} due ${longDay(b.due)}`], t && ['lists', 'To-dos', `${t.title}${t.due ? `, by ${longDay(t.due)}` : ''}`], i.length && ['lists', 'Shopping', i.map(x => x.title).join(', ')]].filter(Boolean);
}
let tourWas = null;
function drawTour() {
  const at = tourAt(), box = $('tour');
  document.body.dataset.tour = at == null ? '' : at;
  if (at == null) { tourWas = null; return keyed(box, []); }
  const mark = k => { store.set(k, String(S.you.tour.from)); $('toast').hidden = true; };
  const end = what => act('tour', async () => { S = await api('tour', { what }); look = () => scrollTo(0, 0); found = null; if (what === 'clear') toast('Examples removed.'); });
  const steps = [
    ['Show me a letter', 'Paste an email, or add a photo or PDF. Here’s one to practice with.', () => [paper(S.you.letter, false), el('div', { class: 'go' }, el('button', { class: 'btn main', type: 'button', disabled: !!busy, onclick: () => act('give', async () => landed(await api('practise', {}))) }, busy === 'give' ? 'Reading' : 'Read this letter'), el('button', { class: 'btn', type: 'button', onclick: () => hand() }, 'Use my own'))]],
    ['Check what I found', 'Edit anything that’s off, untick what you don’t want, then add the rest.', () => el('div', { class: 'go' }, el('button', { class: 'btn main', type: 'button', disabled: !!busy, onclick: () => { const b = $('needs').querySelector('.btn.main'); if (view !== 'today') go('today'); $('needs').scrollIntoView(); if (b) b.focus({ preventScroll: true }); } }, 'Show me'))],
    ['See where it all went', 'One letter, and everything’s in its place. Tap one to look.', () => [el('ul', { class: 'went' }, wentTo().map(([v, where, what]) => el('li', {}, el('button', { class: 'act', type: 'button', onclick: () => go(v) }, where), el('span', {}, what)))), el('div', { class: 'go' }, el('button', { class: 'btn main', type: 'button', onclick: () => { mark('tour-cal'); draw(); } }, 'Next'))]],
    ['Just say it', S.ai.on ? 'Put it however you like, several things at once. The AI sorts it out.' : 'Type it in the box at the top, whatever it is.', () => el('div', { class: 'go' }, el('button', { class: 'btn main', type: 'button', disabled: !!busy, onclick: () => { mark('tour-say'); ask({ goal: S.you.try }); } }, `“${S.you.try}”`))],
    ['See where your money goes', 'Add a statement from your bank, and I’ll sort the spending and spot the regular bills. Here’s a made-up one.', () => el('div', { class: 'go' }, el('button', { class: 'btn main', type: 'button', disabled: !!busy, onclick: () => act('give', async () => { S = await api('tour', { what: 'statement' }); mark('tour-money'); go('money'); }) }, 'Add the example statement'))],
    ['Ask about the letter', 'I keep every letter, so you can ask instead of digging it out.', () => el('div', { class: 'go' }, el('button', { class: 'btn main', type: 'button', disabled: !!busy, onclick: () => { mark('tour-ask'); act('tour', async () => { await api('tour', { what: 'letter' }); found = await api('ask', { question: S.you.question }); look = () => scrollTo(0, 0); }); } }, `“${S.you.question}”`))]];
  const rows = steps.map(([head, text, more], i) => el('li', { class: i < at ? 'done' : i === at ? 'on' : '', 'aria-current': i === at ? 'step' : null }, el('i', { 'aria-hidden': 'true' }), el('div', {}, el('h3', {}, head, i < at ? el('span', { class: 'hid' }, ', done') : ''), i === at ? [el('p', {}, text), more()] : '')));
  keyed(box, [['card', [at, busy], () => el('article', { class: 'tour' }, el('div', { class: 'title' }, el('h2', {}, at === TOUR_END ? 'You’re set' : 'Quick tour'), at === TOUR_END ? '' : el('button', { class: 'act', type: 'button', onclick: () => end('over') }, 'Skip')),
    at === TOUR_END ? [el('p', {}, 'Now try it with your own mail. Remove the examples and start fresh?'), el('div', { class: 'go' }, el('button', { class: 'btn main', type: 'button', disabled: !!busy, onclick: () => end('clear') }, 'Remove them'), el('button', { class: 'btn', type: 'button', disabled: !!busy, onclick: () => end('over') }, 'Keep them'))] : el('ol', {}, rows))]]);
  if (tourWas !== null && at > tourWas && at === 2) look = () => scrollTo(0, 0);
  tourWas = at;
}

// ---- reading a letter where you can see it
const still = matchMedia('(prefers-reduced-motion:reduce)');
function placed(text, quote) {
  const esc = w => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), w = quote.replace(/…$/, '').split(/\s+/).filter(Boolean), cut = /…$/.test(quote);
  for (const n of [6, 4, 3]) {
    if (w.length < n) continue;
    const a = w.slice(0, n).map(esc).join('\\s+'), z = w.slice(-Math.min(2, w.length - n)).map(esc).join('\\s+');
    const m = (!cut && w.length > n + 1 && new RegExp(`${a}[\\s\\S]{0,400}?${z}`, 'i').exec(text)) || new RegExp(`${a}[^.!?\\n]*`, 'i').exec(text);
    if (m) return [m.index, m.index + m[0].length];
  }
  return null;
}
/* One screen for a letter: it's underlined as it's read, and what was found is listed beside
   it, ready to edit, untick or add. Closing it early keeps the suggestions on Today. */
let scan = null;
function review(p, photo, sure) {
  const text = p.letter.text, found = new Map();
  for (const c of p.changes) {
    const q = /^It says: ([\s\S]+?)(?:\. I |  ?I took | No time | I worked out |$)/.exec(c.why || ''), at = q && placed(text, q[1]); if (!at) continue;
    at[1] += /^[.,;:!)]*/.exec(text.slice(at[1]))[0].length; const k = at.join(); if (!found.has(k)) found.set(k, { at, ns: [] }); found.get(k).ns.push(c.n);
  }
  const marks = [...found.values()].sort((a, b) => a.at[0] - b.at[0]);
  for (let n = 1; n < marks.length; n++) if (marks[n].at[0] < marks[n - 1].at[1]) { marks[n - 1].ns.push(...marks[n].ns); marks.splice(n--, 1); }
  const mine = scan = { id: p.id, p, photo, sure, marks, shown: 0, fixing: false }, kids = []; let from = 0;
  marks.forEach((m, i) => {
    const pick_ = () => { if (i >= scan.shown) return; const c = live().changes.find(x => m.ns.includes(x.n) && canEdit(x)); if (c) { editing = `${scan.id}-${c.n}`; draw(); const r = $('scanRows').querySelector('.edit'); if (r) r.scrollIntoView({ block: 'nearest' }); } };
    m.el = el('mark', { tabindex: '-1', role: 'button', onclick: pick_, onkeydown: e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pick_(); } } }, text.slice(...m.at));
    kids.push(text.slice(from, m.at[0]), m.el); from = m.at[1];
  });
  kids.push(text.slice(from)); $('scanHead').textContent = p.letter.title; $('scanText').replaceChildren(...kids);
  const d = $('scan'); d.oncancel = e => { e.preventDefault(); scan && scan.shown < marks.length ? showAll() : shutScan(); }; d.onclick = e => { if (e.target === d && !editing) scan.shown < marks.length ? showAll() : shutScan(); };
  drawScan(); if (!d.open) d.showModal(); $('scanPaper').scrollTop = 0;
  const step = () => { if (scan !== mine || mine.shown >= marks.length) return; mine.shown++; drawScan(); marks[mine.shown - 1].el.scrollIntoView({ block: 'nearest' }); setTimeout(step, still.matches ? 150 : Math.max(650, Math.min(1100, 3600 / marks.length))); };
  setTimeout(step, still.matches ? 200 : 900);
}
const live = () => S.proposals.find(p => p.id === scan.id) || scan.p;
const showAll = () => { scan.shown = scan.marks.length; drawScan(); };
function shutScan(said) {
  const p = scan && live(), kept = p && ['waiting', 'partly'].includes(p.status) && left(p).length && said !== false; scan = null; editing = null;
  $('scan').close(); document.body.append($('toast')); draw();
  if (kept) toast('I’ve left this on Today for later.');
}
function drawScan() {
  if (!scan) return;
  const p = live(), { marks, shown } = scan, reading = shown < marks.length, open_ = ['waiting', 'partly'].includes(p.status), set = open_ ? pick(p) : new Set(p.changes.map(c => c.n)), place = c => { const i = marks.findIndex(m => m.ns.includes(c.n)); return i < 0 ? marks.length : i; };
  const all = (open_ ? left(p) : p.changes).slice().sort((a, b) => place(a) - place(b) || a.n - b.n), rows = all.filter(c => !reading || place(c) < shown), chosen = all.filter(c => set.has(c.n)), n = chosen.length;
  marks.forEach((m, i) => { m.el.className = (i < shown ? 'on' : '') + (m.ns.some(x => set.has(x)) ? '' : ' off') + (editing && m.ns.some(x => editing === `${p.id}-${x}`) ? ' at' : ''); m.el.tabIndex = i < shown && open_ ? 0 : -1; });
  $('scanSaid').textContent = reading ? shown ? `Found ${words(rows.length, 'thing')} so far` : scan.photo ? 'Reading your photo' : 'Reading your letter' : p.said || 'There was nothing to add from that.';
  $('scanGist').textContent = reading ? '' : p.letter && p.letter.gist || ''; $('scanGist').hidden = !$('scanGist').textContent;
  $('scanNote').textContent = scan.sure < 75 ? 'Parts of this photo were hard to read, so check the dates and amounts.' : ''; $('scanNote').hidden = reading || !(scan.sure < 75);
  keyed($('scanRows'), rows.map((c, i) => [`s${c.n}`, [c, set.has(c.n), editing === `${p.id}-${c.n}`, busy, full.has(`${p.id}-${c.n}`), open_], () => open_ ? change(p, { ...c, why: '' }, set, null) : el('div', { class: 'row plain' }, el('span', { class: 'app' }, LABEL[c.kind]), el('div', { class: 'body' }, el('b', {}, nameOf(c))))]));
  const btn = (t, run, main) => el('button', { class: main ? 'btn main' : 'btn', type: 'button', 'data-f': main ? 'go' : t, disabled: !!busy || (main && open_ && (!n || S.stopped)), onclick: run }, t);
  keyed($('scanFeet'), [['f', [reading, [...set], all.length, busy, open_, S.stopped, p.seal], () => el('div', { class: 'go' }, reading ? btn('Skip ahead', showAll) : open_ && all.length ? [btn(busy === 'commit' ? 'Adding' : !n ? 'Nothing ticked' : n === 1 ? 'Add it' : n === all.length ? `Add all ${n}` : `Add ${n}`, () => approve(p, chosen, 'Add'), true), btn('Decide later', () => shutScan()), el('button', { class: 'act', type: 'button', disabled: !!busy, onclick: () => act('dismiss', async () => { await api('dismiss', { id: p.id }); shutScan(false); toast('Dismissed.'); }) }, 'Dismiss')] : btn('Done', () => shutScan(false), true))]]);
  $('scanFeet').hidden = !!editing;  // finish the edit first, so it can't be lost
  $('scanFix').hidden = reading || scan.fixing || !open_ && p.status !== 'empty'; $('scanText').hidden = scan.fixing; $('scanWords').hidden = !scan.fixing;
}
function fixWords() {
  scan.fixing = true; const b = $('scanWords').querySelector('textarea'); b.value = scan.p.letter.text; drawScan(); b.focus({ preventScroll: true }); b.setSelectionRange(0, 0);
  $('scanWords').onsubmit = e => { e.preventDefault(); const t = b.value.trim(), was = scan; if (!t) return b.focus(); if (t === was.p.letter.text.trim()) { was.fixing = false; return drawScan(); }
    act('give', async () => { if (was.id) await api('dismiss', { id: was.id }); if (was.p.paper) await api('paper/drop', { id: was.p.paper }); editing = null; await landed(await api('give', { name: 'Pasted', text: t }), { photo: was.photo }); }); };
  $('scanBack').onclick = () => { scan.fixing = false; drawScan(); };
}

// ---- writing a letter
const KINDS = { cancel: ['Cancel something', 'What do you want to cancel?', 'gym membership'], refund: ['Ask for a refund', 'What was it for?', 'the kettle I bought'], repair: ['Report a problem at home', 'What’s wrong?', 'the heating isn’t working'], absence: ['Explain an absence', 'Who’s away, and when?', 'Leo is sick today'], complain: ['Make a complaint', 'What’s it about?', 'a delivery that never came'], accept: ['Accept an invitation', 'What’s the event?', 'Priya’s party'], decline: ['Turn down an invitation', 'What’s the event?', 'Priya’s party'] };
const OTHER = ['Something else', 'Who’s it to, and what do you want to say?', 'ask my neighbor to trim the hedge'];
function write(kind, about, ready) {
  const d = $('write'), wrong = el('p', { class: 'say', role: 'alert', hidden: true }), fail = t => { wrong.textContent = t; wrong.hidden = !t; };
  const shut = el('button', { class: 'act', type: 'button', onclick: () => d.close() }, 'Close');
  const ask = () => {
    const pick = el('select', { id: 'wk' }, [...Object.entries(KINDS), ...(S.ai.on ? [['other', OTHER]] : [])].map(([k, v]) => el('option', { value: k, selected: k === kind }, v[0]))), box = el('input', { id: 'wa', type: 'text', maxlength: '600', autocomplete: 'off' }), label = el('label', { for: 'wa' }), set = () => { const k = KINDS[pick.value] || OTHER; label.textContent = k[1]; box.placeholder = `For example, ${k[2]}`; };
    pick.onchange = set; set(); box.value = about || '';
    d.replaceChildren(el('form', { novalidate: true, onsubmit: async e => { e.preventDefault(); if (!box.value.trim()) { box.focus(); return fail('Tell me a little about it first.'); } const b = e.target.querySelector('.main'); b.disabled = true; b.textContent = 'Writing'; try { edit(await api('draft', { kind: pick.value, about: box.value.trim() })); } catch (x) { b.disabled = false; b.textContent = 'Write it'; fail(x.message); } } },
      el('h2', { id: 'writeHead' }, 'Write a letter'), el('div', { class: 'fields' }, el('div', { class: 'f wide' }, el('label', { for: 'wk' }, 'What kind?'), pick), el('div', { class: 'f wide' }, label, box)), wrong, el('div', { class: 'go' }, el('button', { class: 'btn main' }, 'Write it'), shut)));
    box.focus();
  };
  const edit = v => {
    const to = el('input', { id: 'we', type: 'email', placeholder: 'name@example.com', autocomplete: 'off' }), sub = el('input', { id: 'ws', type: 'text' }), body = el('textarea', { id: 'wb', rows: '12' }), gaps = el('p', { class: 'hint' }), after = el('div', { class: 'go' });
    sub.value = v.subject; body.value = v.body; const look0 = () => { const n = (body.value.match(/\[[^\]]+\]/g) || []).length; gaps.textContent = n ? `${cap(words(n, 'gap'))} to fill in, shown in [brackets].` : ''; }; body.oninput = look0; look0();
    const sent = () => { after.replaceChildren(el('span', { class: 'hint' }, 'Want a reminder if they don’t reply?'), el('button', { class: 'btn small', type: 'button', onclick: async () => { try { await api('do', { op: 'create', target: 'desk:task', fields: { title: v.chase, due: v.again } }); await refresh(); d.close(); toast(`I’ll remind you ${/^[A-Z][a-z]+day$/.test(dayName(v.again)) ? 'on ' : ''}${longDay(v.again)}.`); } catch (x) { fail(x.message); } } }, 'Remind me in 2 weeks')); };
    d.replaceChildren(el('form', { onsubmit: e => e.preventDefault() }, el('h2', { id: 'writeHead' }, 'Here’s a draft'),
      v.says ? el('p', { class: 'aside' }, `Your letter from ${v.from} says: “${v.says}”`) : v.from ? el('p', { class: 'hint' }, `I used details from your letter from ${v.from}.`) : '',
      el('div', { class: 'fields' }, el('div', { class: 'f wide' }, el('label', { for: 'we' }, 'Email address (if you’re emailing it)'), to), el('div', { class: 'f wide' }, el('label', { for: 'ws' }, 'Subject'), sub), el('div', { class: 'f wide' }, el('label', { for: 'wb' }, 'Message'), body)), gaps, S.ai.on ? changing(sub, body, look0, fail) : '', wrong,
      el('div', { class: 'go' }, el('button', { class: 'btn main', type: 'button', onclick: async () => { try { await navigator.clipboard.writeText(body.value); toast('Copied.'); sent(); } catch { body.select(); fail('Your browser wouldn’t let me copy it. It’s selected, so you can copy it yourself.'); } } }, 'Copy'), el('button', { class: 'btn', type: 'button', onclick: () => { location.href = `mailto:${encodeURIComponent(to.value.trim())}?subject=${encodeURIComponent(sub.value)}&body=${encodeURIComponent(body.value.replace(/\n/g, '\r\n'))}`; sent(); } }, 'Open in email'), shut), after));
    d.scrollTop = 0;
  };
  d.onclick = e => { if (e.target === d) d.close(); }; ready ? edit(ready) : ask(); d.showModal();
}

// ---- when there's room, what else I can do
const told0 = l => l.goal === 'What you told me';
const say = t => { $('q').value = t; $('q').focus(); $('q').select(); show(true); };
function drawIdeas() {
  const runsSoFar = new Set(S.links.filter(l => !told0(l)).map(l => l.run)).size, quiet = tourAt() == null && !S.practice && !$('needs').children.length && runsSoFar < 6, has = k => S.desk[k].length;
  const all = [
    ['Read a letter', S.readers ? 'Paste it, or add a photo or PDF' : 'Paste it, or add a file', 'Add a letter', () => hand(), S.papers.length > 1],
    ['Remind you of things', 'Once, or every Tuesday', 'Try it', () => say('Take the trash out every Tuesday'), S.desk.task.some(t => t.every)],
    ['Write a letter for you', 'Cancel something, ask for a refund, report a problem', 'Write one', () => write(), false],
    ['Plan this week’s dinners', 'With a shopping list', 'Plan them', () => ask({ recipe: 'dinners' }), S.desk.event.some(e => e.title.startsWith('Dinner:'))],
    ['Show where your money goes', 'From a bank statement (CSV file)', 'Choose a file', () => $('file').click(), S.money.files.length > 0],
    ['Remember a birthday', 'With time to get a present', 'Add one', () => thing('person'), has('person') > 0]].filter(r => !r[4]);
  keyed($('ideas'), quiet && all.length ? [['ideas', [all.map(r => r[0]), busy], () => el('div', { class: 'ideas' }, el('h2', {}, 'Things I can do'), el('ul', {}, all.map(([a, b, c, go]) => el('li', {}, el('span', {}, a, el('small', {}, b)), el('button', { class: 'btn small', type: 'button', disabled: !!busy, 'aria-label': `${c}: ${a}`, onclick: go }, c)))))]] : []);
}

// ---- adding a letter
const save = (blob, name) => { const a = el('a', { href: URL.createObjectURL(blob), download: name }); a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000); };
function handShow(head, note, busyNow) {
  const d = $('hand'); $('handHead').textContent = head; $('handNote').textContent = note; $('handWrong').hidden = true; $('handBusy').hidden = !busyNow; $('handText').hidden = !!busyNow;
  d.querySelector('.btn.main').hidden = !!busyNow; $('handFile').hidden = !!busyNow; $('handSnap').hidden = !!busyNow || !S.readers || !matchMedia('(pointer:coarse)').matches; if (!d.open) d.showModal();
}
function hand() {
  $('handText').value = '';
  handShow('Add a letter', S.readers || S.sees ? 'Paste the words, or choose a photo, PDF, bank statement (CSV) or calendar file.' : 'Paste the words, or choose a bank statement (CSV) or calendar file.');
  $('handText').focus();
}
// A camera often sees a full stop as a comma. A long line ending in one, before a line that starts a sentence, was a full stop.
const stops = t => t.split('\n').map((l, i, all) => /,$/.test(l) && l.split(' ').length > 4 && /^[A-Z][a-z]+ [a-z]/.test(all[i + 1] || '') && !/^(dear|many|thank|kind|best|yours|with|hi|hello)\b/i.test(l) ? l.slice(0, -1) + '.' : l).join('\n');
let turnNo = 0;
async function check(file, note) {
  const mine = ++turnNo; $('handSaid').textContent = `Reading ${file.name || 'your photo'}`; $('handBar').value = 0;
  handShow('Reading your photo', `This happens on your device, so the picture isn’t uploaded. The first one takes longer. ${note || ''}`.trim(), true);
  try {
    const r = await Reader.read(file, p => { if (mine === turnNo) $('handBar').value = p; }); if (mine !== turnNo) return;
    if (!r.seen) { $('hand').close(); return giveText(r.text); }
    $('hand').close(); giveText(stops(r.text), '', { photo: true, sure: r.sure });
  } catch (e) { if (mine !== turnNo) return; $('handText').value = ''; handShow('Add a letter', 'You can also paste the words in here.'); $('handWrong').textContent = e.message; $('handWrong').hidden = false; }
}
function wireHand() {
  $('scanFix').onclick = fixWords;
  const d = $('hand');
  $('handForm').onsubmit = e => { e.preventDefault(); const t = $('handText').value.trim(); if (!t) { $('handWrong').textContent = 'Paste something first, or choose a file.'; $('handWrong').hidden = false; return $('handText').focus(); } d.close(); giveText(t); };
  $('handFile').onclick = () => { d.close(); $('file').click(); };
  $('handSnap').onclick = () => { d.close(); $('snap').click(); }; $('snap').onchange = () => { if ($('snap').files.length) giveFiles($('snap').files); $('snap').value = ''; };
  $('handShut').onclick = () => d.close(); d.addEventListener('close', () => { turnNo++; });
  d.onclick = e => { if (e.target === d) d.close(); };
}

// ---- your account
let erasing = false, copyHome = () => {};
function drawYours() {
  const on = S.home, link = (t, go) => el('li', {}, el('button', { class: 'act', type: 'button', disabled: !!busy, onclick: go }, t));
  $('yours').hidden = !!S.practice; $('back').hidden = !!S.practice; if (S.practice) return;
  const lasting = on && !store.get('kept') && tourAt() == null && new Set(S.links.filter(l => !told0(l)).map(l => l.run)).size >= 3;
  keyed($('back'), lasting && view === 'today' ? [['b', busy, () => el('div', { class: 'back' }, el('h2', {}, 'Save your private link'), el('p', {}, 'Your account only opens in this browser. Keep the link somewhere safe so you can always get back in, or share it with someone you live with.'), el('div', { class: 'go' }, el('button', { class: 'btn small', type: 'button', onclick: () => copyHome() }, 'Copy my link'), el('button', { class: 'act', type: 'button', onclick: () => { store.set('kept', 'no'); draw(); } }, 'Not now')))]] : []);
  keyed($('yourList'), [
    ...(on ? [['device', busy, () => link('Copy my private link', copyHome = async () => { const url = `${location.origin}/#home=${me}`; try { await navigator.clipboard.writeText(url); store.set('kept', '1'); draw(); toast('Link copied. Anyone with it can open your account, so be careful who you share it with.'); } catch { trouble(`Your private link: ${url}`); } })]] : []),
    ['tour', busy, () => link('Take the tour again', () => act('tour', async () => { S = await api('tour', { what: 'again' }); look = () => scrollTo(0, 0); }))],
    ...(on ? [['pretend', busy, () => link('See an example household', () => { location.hash = 'pretend'; })]] : []),
    ['save', busy, () => link('Download my data', () => act('save', async () => { save(new Blob([JSON.stringify(await api('export', {}), null, 2)], { type: 'application/json' }), 'marley.json'); }))],
    ...(on ? [['erase', [erasing, busy], () => erasing ? el('li', { class: 'erase' }, el('p', {}, 'This permanently deletes everything, including the backup.'), el('div', { class: 'go' }, el('button', { class: 'btn small danger', type: 'button', disabled: !!busy, onclick: () => act('erase', async () => { await api('erase', {}); forgetKept(); erasing = false; first = null; found = null; told.clear(); picks.clear(); open.clear(); look = () => scrollTo(0, 0); }) }, 'Delete everything'), el('button', { class: 'btn small', type: 'button', onclick: () => { erasing = false; draw(); } }, 'Cancel'))) : link('Delete everything', () => { erasing = true; draw(); })]] : [])]);
}

// ---- questions
const asking = q => q.length > 5 && !/^what (should|can|could) (i|we) (cook|make|eat)\b/i.test(q) && !/^(can|could|would|will) you\b.*\b(remind|add|buy|get|put|book|cancel|write|delete|remove|move|plan|save|note|mark|draft|tell)\b/i.test(q) && (/\?\s*$/.test(q) || /^(what|when|where|who|whats|whens|wheres|whos|which|how|why|did|does|do we|do i|is|are|am i|was|has|have|can|could|should)\b/i.test(q));
let found = null;
const find = q => act('find', async () => { found = await api('ask', { question: q }); look = () => scrollTo(0, 0); });
const onDay = at => { const d = new Date(at * 1000); return dayOf(d) === dayOf(now()) ? 'Today' : d.toLocaleDateString([], { day: 'numeric', month: 'short' }); };
const source = a => a.kind === 'paper' ? el('button', { class: 'act', type: 'button', onclick: () => openPaper(a.paper) }, `From “${a.title}”`) : el('span', { class: 'none' }, { date: 'From your calendar', task: 'From your to-dos', bill: 'From your bills', birthday: 'From your birthdays', note: 'From your notes', money: 'Added up from your spending', list: 'From your shopping list' }[a.kind]);
function agendaList(f) {
  const out = []; let head = '';
  for (const r of f.agenda) { const h = r.when < dayOf(now()) ? 'Overdue' : longDay(r.when); if (h !== head) { head = h; out.push(el('li', { class: 'dayhead' }, h)); } out.push(el('li', { class: 'when' }, el('span', { class: 'none' }, r.time ? clock(r.time) : LABEL[r.kind]), el('span', {}, r.title, r.note ? `, ${r.note}` : ''))); }
  return out;
}
function drawPapers() {
  const f = found, close = () => el('button', { class: 'btn small', type: 'button', onclick: () => { found = null; draw(); } }, 'Close');
  keyed($('answer'), f ? [['a', f, () => el('article', { class: 'card answered' }, el('div', { class: 'top' }, el('p', {}, f.question),
    f.agenda ? [el('blockquote', {}, f.agenda.length ? `${cap(words(f.agenda.length, f.money ? 'bill' : 'thing'))} ${f.name}.` : `Nothing ${f.name}.`), el('ul', {}, agendaList(f))]
      : f.told ? [el('blockquote', {}, f.told), el('details', { class: 'where' }, el('summary', {}, 'Where that’s from'), el('ul', {}, f.answers.map(a => el('li', {}, a.said, ' ', source(a)))))]
      : f.answers.length ? [el('blockquote', {}, f.answers[0].said), source(f.answers[0])] : [el('blockquote', {}, f.papers ? 'Nothing you’ve added says.' : 'I don’t have a letter about that yet.'), el('p', {}, f.papers ? 'If it’s in a letter or email, add it and ask again.' : 'Add the letter or email it would be in, and ask again.')],
    f.answers.length > 1 && !f.told ? el('ul', {}, el('li', { class: 'none' }, 'Also'), f.answers.slice(1).map(a => el('li', {}, a.said, ' ', source(a)))) : '',
    (f.related || []).length ? el('ul', {}, el('li', { class: 'none' }, 'Here’s what I do have on it'), f.related.map(a => el('li', {}, a.said, ' ', source(a)))) : ''), el('div', { class: 'feet' }, f.answers.length || f.agenda ? '' : el('button', { class: 'btn small', type: 'button', onclick: () => hand() }, 'Add a letter'), close()))]] : []);
  keyed($('paperList'), S.papers.length ? S.papers.map(p => [p.id, p, () => el('li', {}, el('button', { class: 'open', type: 'button', onclick: () => openPaper(p.id) }, p.title, p.gist ? el('small', {}, p.gist) : ''), el('span', { class: 'none' }, onDay(p.at)))]) : [['none', 0, () => el('li', { class: 'none' }, 'No letters yet. Add one and I’ll keep it here, so you can ask about it later.')]]);
  $('askPapers').hidden = !S.papers.length;
}
const openPaper = async id => { try { const p = await api('paper', { id }), d = $('sheet1'); $('paperHead').textContent = p.title; $('paperText').textContent = p.text; $('paperGist').textContent = p.gist || ''; $('paperGist').hidden = !p.gist; d.showModal(); d.scrollTop = 0; $('paperShut').onclick = () => d.close(); d.onclick = e => { if (e.target === d) d.close(); };
  $('paperDrop').onclick = () => { d.close(); act('forget', async () => { await api('paper/drop', { id }); if (found && found.answers.some(a => a.paper === id)) found = null; toast(`Deleted “${p.title}”. Anything you added from it is still here.`); }); }; } catch (e) { trouble(e.message); } };

function drawStart() {
  const w = wants(); document.body.classList.toggle('at-first', !!w); $('sheet').hidden = $('bar').hidden = !!w;
  if (w) { if (!first) { first = firstPage(); $('first').replaceChildren(first); document.title = 'Welcome to Marley'; } return true; }
  if ($('first').firstChild) $('first').replaceChildren();
  drawTour(); drawIdeas(); drawYours();
  $('done').hidden = !S.links.some(l => !told0(l));
  $('learnedBox').hidden = !S.rules.length && !S.regrets.length;
  return false;
}
