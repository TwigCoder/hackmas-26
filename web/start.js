'use strict';
/* The first visit: who you are, then an empty home, then four things you do for real. */

// ---- the welcome
let first = null, anew = false;
const MONTHS = Array.from({ length: 12 }, (_, i) => new Date(2024, i, 1).toLocaleDateString([], { month: 'long' }));
const wants = () => S && !S.you.welcomed && !S.practice;

function paper(letter, notes) {
  return el('figure', { class: 'paper' + (notes ? ' noted' : '') }, el('div', { class: 'from' }, letter.from), el('div', { class: 'typed' }, letter.parts.map(([t, n], i) => n ? [el('mark', {}, t), notes ? el('em', {}, n) : ''] : notes && i ? t.replace(/^\.\n/, '') : t)));
}
function field(label, input, note) { return el('label', { class: 'field' }, el('span', {}, label), input, note ? el('small', {}, note) : ''); }
function personRow(p = {}) {
  const row = el('div', { class: 'person' },
    el('input', { type: 'text', 'aria-label': 'Name', placeholder: 'Name', autocomplete: 'off', maxlength: '40', value: p.name || '' }),
    el('select', { 'aria-label': 'Birthday, day' }, el('option', { value: '' }, 'Day'), Array.from({ length: 31 }, (_, i) => el('option', { value: String(i + 1).padStart(2, '0') }, String(i + 1)))),
    el('select', { 'aria-label': 'Birthday, month' }, el('option', { value: '' }, 'Month'), MONTHS.map((m, i) => el('option', { value: String(i + 1).padStart(2, '0') }, m))),
    el('input', { type: 'text', inputmode: 'numeric', 'aria-label': 'Birth year, if you like', placeholder: 'Year', maxlength: '4', autocomplete: 'off' }),
    el('button', { class: 'act', type: 'button', 'aria-label': 'Remove this person', onclick: () => { const box = row.parentElement; row.remove(); if (!box.children.length) box.append(personRow()); } }, 'Remove'));
  return row;
}
function peopleIn(box) {
  return [...box.children].map(r => { const [name, day, month, year] = [...r.querySelectorAll('input,select')].map(i => i.value.trim()); return { name, day, month, year, row: r }; }).filter(p => p.name || p.day || p.month).map(p => {
    if (!p.name) { p.row.querySelector('input').focus(); throw Error('Who has that birthday? Add a name, or remove the line.'); }
    if (!p.day !== !p.month) { p.row.querySelector('select').focus(); throw Error(`Add both the day and the month for ${p.name}, or neither.`); }
    if (p.year && !/^(19|20)\d\d$/.test(p.year)) { p.row.querySelectorAll('input')[1].focus(); throw Error(`The year for ${p.name} should have four digits, like 1984. You can leave it out.`); }
    return { name: p.name, birthday: p.day ? `${p.year && p.month ? p.year + '-' : ''}${p.month}-${p.day}` : '' };
  });
}
function firstPage() {
  const wrong = el('p', { class: 'say', role: 'alert', hidden: true }), fail = t => { wrong.textContent = t; wrong.hidden = !t; };
  const step = n => el('div', { class: 'links', 'aria-hidden': 'true' }, [0, 1, 2].map(i => el('i', { class: i < n ? 'shut' : i === n ? 'now' : '' })));
  const name = el('input', { type: 'text', id: 'myname', autocomplete: 'given-name', maxlength: '40' });
  const one = el('form', { class: 'step', onsubmit: e => { e.preventDefault(); go(1); } }, step(0),
    el('h1', {}, 'Hello. I’m Marley. I look after the small jobs at home.'),
    el('p', { class: 'big' }, 'Give me a letter, a bill or a passing thought. I’ll suggest what to do about it, and you can take back anything I do.'),
    field('What should I call you?', name), el('div', { class: 'go' }, el('button', { class: 'btn main' }, 'Carry on'), el('button', { class: 'act', type: 'button', onclick: () => { location.hash = 'pretend'; } }, 'Look round a pretend home first')),
    el('p', { class: 'fine' }, 'Your home is private to this browser. ' + (S.pinecone.connected ? 'What you add is kept on the computer Marley runs on, with a backup in a Pinecone database belonging to whoever runs him. ' : 'What you add stays on the computer Marley runs on. ') + 'He never pays for anything.'));
  const people = el('div', { class: 'people' }, personRow(), personRow()), food = el('div', { class: 'chips', role: 'group', 'aria-label': 'Food' });
  const chip = f => el('button', { type: 'button', 'aria-pressed': 'false', onclick: e => { const b = e.currentTarget; b.setAttribute('aria-pressed', String(b.getAttribute('aria-pressed') !== 'true')); } }, f);
  const diets = S.you.food.slice(0, 3).map(chip), avoid = S.you.food.slice(3).map(chip);
  diets.forEach(b => b.addEventListener('click', () => diets.forEach(x => { if (x !== b) x.setAttribute('aria-pressed', 'false'); })));
  food.append(el('div', {}, el('span', {}, 'We’re'), diets), el('div', {}, el('span', {}, 'Allergic to'), avoid));
  const done = async (skip, b) => {
    fail('');
    try {
      const who = skip ? [] : peopleIn(people); b.disabled = true;
      const s = await api('welcome', { name: name.value, people: who, food: skip ? [] : [...diets, ...avoid].filter(x => x.getAttribute('aria-pressed') === 'true').map(x => x.textContent) });
      anew = true; S = s; first = null; await refresh(); scrollTo(0, 0); const h = document.querySelector('#tour button.main'); if (h) h.focus({ preventScroll: true });
    } catch (e) { fail(e.message); b.disabled = false; }
  };
  const two = el('form', { class: 'step', hidden: true, onsubmit: e => { e.preventDefault(); done(false, e.submitter || two.querySelector('.main')); } }, step(1), el('h1', { id: 'whoh', tabindex: '-1' }, 'Who’s at home?'),
    el('p', { class: 'big' }, 'I’ll remind you before birthdays, and plan dinners everyone can eat. Skip anything you like; you can tell me later.'),
    el('h2', {}, 'People'), people, el('button', { class: 'act', type: 'button', onclick: () => { people.append(personRow()); people.lastElementChild.querySelector('input').focus(); } }, 'Add someone else'),
    el('h2', {}, 'Food'), food, wrong,
    el('div', { class: 'go' }, el('button', { class: 'btn main' }, 'Show me my home'), el('button', { class: 'btn', type: 'button', onclick: e => done(true, e.currentTarget) }, 'Skip this'), el('button', { class: 'act', type: 'button', onclick: () => go(0) }, 'Back')));
  two.addEventListener('input', () => fail(''));
  const go = n => { one.hidden = n !== 0; two.hidden = n !== 1; side.hidden = n !== 0; if (n) { two.querySelector('h1').textContent = name.value.trim() ? `Who’s at home, ${name.value.trim()}?` : 'Who’s at home?'; two.querySelector('h1').focus({ preventScroll: true }); } else name.focus({ preventScroll: true }); scrollTo(0, 0); };
  const side = el('div', { class: 'show' }, paper(S.you.letter, true), el('p', { class: 'fine' }, 'A letter, the way I read it.'));
  return el('main', { class: 'first' }, el('div', { class: 'mark' }, 'Marley'), el('div', { class: 'two' }, el('div', {}, one, two), side));
}

// A link from another device. Never followed without asking, in case someone else sent it.
function arrival(id) {
  const back = () => { history.replaceState(null, '', location.pathname); location.reload(); };
  const page = el('main', { class: 'first' }, el('div', { class: 'mark' }, 'Marley'), el('div', { class: 'step' }, el('h1', {}, 'Open this home here?'),
    el('p', { class: 'big' }, 'This link opens a home that was started on another device. Only carry on if you made the link yourself: whoever has it can see everything in that home.'),
    el('div', { class: 'go' }, el('button', { class: 'btn main', type: 'button', onclick: () => { store.set('visitor-before', store.get('visitor') || ''); store.set('visitor', id); back(); } }, 'It’s mine, open it'), el('button', { class: 'btn', type: 'button', onclick: back }, 'No, go to my own'))));
  document.body.classList.add('at-first'); $('first').replaceChildren(page);
}

// ---- the tour: each step is done when you have really done it
function tourAt() {
  const t = S.you.tour; if (t.over || S.practice) return null;
  const given = S.proposals.filter(p => p.given && p.at >= t.from), made = S.links.filter(l => l.at >= t.from && given.some(p => p.id === l.run));
  if (!given.some(p => p.changes.length && p.status !== 'dismissed') && !made.length) return 0;
  if (!made.length) return 1;
  if (!S.links.some(l => l.at >= t.from && l.status === 'undone')) return 2;
  if (!S.proposals.some(p => p.plain && p.at >= t.from && p.status === 'done')) return 3;
  return 4;
}
let tourWas = null;
function drawTour() {
  const at = tourAt(), box = $('tour');
  document.body.dataset.tour = at == null ? '' : at;
  if (at == null) { tourWas = null; return keyed(box, []); }
  const end = what => act('tour', async () => { S = await api('tour', { what }); look = () => scrollTo(0, 0); toast(what === 'clear' ? 'Cleared. This is your home now.' : 'You can see this again from “Your home”, at the bottom.'); });
  const steps = [
    ['Give him something to read', 'You’d normally paste a letter or email, or add a photo of one. Here’s one to practise on.', () => [paper(S.you.letter, false), el('div', { class: 'go' }, el('button', { class: 'btn main', type: 'button', disabled: !!busy, onclick: () => act('give', async () => landed(await api('practise', {}))) }, busy === 'give' ? 'Reading' : 'Have him read this'), el('button', { class: 'btn', type: 'button', onclick: () => hand() }, 'Use one of my own'))]],
    ['Look over what he suggests', 'Nothing has happened yet. Untick or edit anything you don’t want, then agree to the rest.', () => ''],
    ['Now take one back', 'That’s all real now, and any of it can be undone. Press Undo beside one of the changes below.', () => ''],
    ['Ask in your own words', 'The box at the top is for anything: reminders, shopping, birthdays, dinners. Try this one, then agree to it.', () => el('div', { class: 'go' }, el('button', { class: 'btn main', type: 'button', disabled: !!busy, onclick: () => { $('q').value = S.you.try; $('q').focus(); show(true); toast('Press Return to ask him.'); } }, `“${S.you.try}”`))]];
  const rows = steps.map(([head, text, more], i) => [`s${i}`, [at, i === at && busy], () => el('li', { class: i < at ? 'done' : i === at ? 'on' : '', 'aria-current': i === at ? 'step' : null }, el('i', { 'aria-hidden': 'true' }), el('div', {}, el('h3', {}, head, i < at ? el('span', { class: 'hid' }, ', done') : ''), i === at ? [el('p', {}, text), more()] : ''))]);
  keyed(box, [['card', [at, busy], () => el('article', { class: 'tour' }, el('div', { class: 'title' }, el('h2', {}, at === 4 ? 'That’s all there is to it' : 'Four things to try'), at === 4 ? '' : el('button', { class: 'act', type: 'button', onclick: () => end('over') }, 'Skip this')),
    at === 4 ? [el('p', {}, 'He suggests, you decide, and nothing is final. Shall I clear away the examples, so you start with an empty home?'), el('div', { class: 'go' }, el('button', { class: 'btn main', type: 'button', disabled: !!busy, onclick: () => end('clear') }, 'Clear the examples'), el('button', { class: 'btn', type: 'button', disabled: !!busy, onclick: () => end('over') }, 'Keep them'))] : el('ol', {}, rows.map(r => r[2]())))]]);
  if (tourWas !== null && at > tourWas && at !== 1) look = () => { const target = at === 2 ? $('done') : $('tour'); target.scrollIntoView({ block: at === 2 ? 'center' : 'start' }); };
  tourWas = at;
}

// ---- an empty home should say what it's for
const told0 = l => l.goal === 'What you told me';
function drawIdeas() {
  const runsSoFar = new Set(S.links.filter(l => !told0(l)).map(l => l.run)).size, quiet = tourAt() == null && !S.practice && !$('needs').children.length && runsSoFar < 4;
  const has = k => S.desk[k].length, dinner = S.desk.event.some(e => e.title.startsWith('Dinner:'));
  const all = [
    ['Read a letter or email', S.readers ? 'Pasted, a PDF, or a photo of the page' : 'He finds the dates, deadlines and bills', 'Give him one', () => hand(), false],
    ['Find your regular payments', 'From a bank statement saved as a CSV file', 'Choose a file', () => $('file').click(), has('bill') > 1],
    ['Plan this week’s dinners', 'With one shopping list', 'Plan them', () => ask({ recipe: 'dinners' }), dinner],
    ['Remember a birthday', 'He’ll remind you in time to find a present', 'Add one', () => say('Gran’s birthday is 3 January'), has('person') > 0],
    ['Start a shopping list', 'Say it the way you’d say it aloud', 'Start it', () => say('Buy eggs, bread and bin bags'), has('item') > 0]].filter(r => !r[4]);
  keyed($('ideas'), quiet ? [['ideas', [all.map(r => r[0]), busy], () => el('div', { class: 'ideas' }, el('h2', {}, runsSoFar ? 'Other things he can do' : 'Where to start'), el('ul', {}, all.map(([a, b, c, go]) => el('li', {}, el('span', {}, a, el('small', {}, b)), el('button', { class: 'btn small', type: 'button', disabled: !!busy, 'aria-label': `${c}: ${a}`, onclick: go }, c)))))]] : []);
}
const say = t => { $('q').value = t; $('q').focus(); $('q').select(); show(true); };

// ---- handing him things
const save = (blob, name) => { const a = el('a', { href: URL.createObjectURL(blob), download: name }); a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000); };
let handName = '';
function handShow(head, note, busyNow) {
  const d = $('hand'); $('handHead').textContent = head; $('handNote').textContent = note; $('handWrong').hidden = true; $('handBusy').hidden = !busyNow; $('handText').hidden = !!busyNow;
  d.querySelector('.btn.main').hidden = !!busyNow; $('handFile').hidden = !!busyNow; if (!d.open) d.showModal();
}
function hand() {
  handName = ''; $('handText').value = '';
  handShow('Give him something to read', S.readers || S.sees ? 'A letter or email, a photo of one, a PDF, a bank statement (CSV) or a calendar file.' : 'Letters and emails as text, bank statements (CSV) and calendar files. He can’t read photos or PDFs yet.');
  $('handText').focus();
}
let reading = 0;
async function check(file, note) {
  const mine = ++reading; $('handSaid').textContent = `Reading ${file.name || 'your photo'}`; $('handBar').value = 0;
  handShow('Reading it now', `This happens on your own device. The picture isn’t sent anywhere. The first one takes a little longer. ${note || ''}`.trim(), true);
  try {
    const r = await Reader.read(file, p => { if (mine === reading) $('handBar').value = p; }); if (mine !== reading) return;
    if (!r.seen) { $('hand').close(); return giveText(r.text); }
    $('handText').value = r.text; handShow('Here’s what I read', `${r.sure < 75 ? 'Parts of this were hard to read. ' : ''}Check the dates and amounts against the page, and correct anything I got wrong.`); $('handText').focus({ preventScroll: true }); $('handText').setSelectionRange(0, 0); $('handText').scrollTop = 0;
  } catch (e) { if (mine !== reading) return; $('handText').value = ''; handShow('Give him something to read', 'You can also paste the words in here.'); $('handWrong').textContent = e.message; $('handWrong').hidden = false; }
}
function wireHand() {
  const d = $('hand');
  $('handForm').onsubmit = e => { e.preventDefault(); const t = $('handText').value.trim(); if (!t) { $('handWrong').textContent = 'Paste something in first, or choose a file.'; $('handWrong').hidden = false; return $('handText').focus(); } d.close(); giveText(t); };
  $('handFile').onclick = () => { d.close(); $('file').click(); };
  $('handShut').onclick = () => d.close(); d.addEventListener('close', () => { reading++; });
  d.onclick = e => { if (e.target === d) d.close(); };
}

// ---- your home
let erasing = false, copyHome = () => {};
function drawYours() {
  const on = S.home, link = (t, go) => el('li', {}, el('button', { class: 'act', type: 'button', disabled: !!busy, onclick: go }, t));
  $('yours').hidden = !!S.practice;
  const lasting = S.home && !S.practice && !store.get('kept') && tourAt() == null && new Set(S.links.filter(l => !told0(l)).map(l => l.run)).size >= 3;
  keyed($('back'), lasting ? [['b', busy, () => el('div', { class: 'back' }, el('div', {}, el('h2', {}, 'Keep a way back in'), el('p', {}, 'Your home opens only from this browser. Save its private link somewhere safe, and you can’t lose it.')), el('div', { class: 'go' }, el('button', { class: 'btn small', type: 'button', onclick: () => copyHome() }, 'Copy the link'), el('button', { class: 'act', type: 'button', onclick: () => { store.set('kept', 'no'); draw(); } }, 'Not now')))]] : []);
  if (S.practice) return;
  keyed($('yourList'), [['tour', busy, () => link('Show me round again', () => act('tour', async () => { S = await api('tour', { what: 'again' }); look = () => scrollTo(0, 0); }))],
    ...(on ? [['pretend', busy, () => link('Look round a pretend home', () => { location.hash = 'pretend'; })],
      ['device', busy, () => link('Open it on another device', copyHome = async () => { const url = `${location.origin}/#home=${me}`; try { await navigator.clipboard.writeText(url); store.set('kept', '1'); draw(); toast('Link copied. Anyone who has it can open your home, so send it only to yourself.'); } catch { trouble(`Open this on your other device, and keep it to yourself: ${url}`); } })]] : []),
    ['save', busy, () => link('Download everything', () => act('save', async () => { save(new Blob([JSON.stringify(await api('export', {}), null, 2)], { type: 'application/json' }), 'marley.json'); }))],
    ...(on ? [['erase', [erasing, busy], () => erasing ? el('li', { class: 'erase' }, el('p', {}, 'This deletes everything in your home for good. It can’t be undone.'), el('div', { class: 'go' }, el('button', { class: 'btn small danger', type: 'button', disabled: !!busy, onclick: () => act('erase', async () => { await api('erase', {}); erasing = false; first = null; told.clear(); picks.clear(); open.clear(); look = () => scrollTo(0, 0); }) }, 'Delete everything'), el('button', { class: 'btn small', type: 'button', onclick: () => { erasing = false; draw(); } }, 'Keep it'))) : link('Delete everything and start again', () => { erasing = true; draw(); })]] : [])]);
}

// ---- asking about what you've given him
const asking = q => q.length > 5 && (/\?\s*$/.test(q) || /^(what|when|where|who|which|how|why|did|does|do we|do i|is|are|was|has|have)\b/i.test(q));
let found = null;
const find = q => act('find', async () => { found = await api('ask', { question: q }); look = () => $('answer').scrollIntoView({ block: 'center' }); });
const given = at => { const d = ago(at); return d === 'just now' || /min ago$/.test(d) ? 'given to him today' : `given to him ${dayOf(new Date(at * 1000)) === dayOf(now()) ? 'today' : new Date(at * 1000).toLocaleDateString([], { day: 'numeric', month: 'long' })}`; };
const source = a => a.kind === 'paper' ? el('button', { class: 'act', type: 'button', onclick: () => openPaper(a.paper) }, `From “${a.title}”, ${given(a.at)}`) : el('span', { class: 'none' }, { date: 'From your dates', task: 'From your list', bill: 'From your bills', birthday: 'From your birthdays', note: 'From your notes', list: 'From your shopping list' }[a.kind]);
function drawPapers() {
  keyed($('answer'), found ? [['a', found, () => el('article', { class: 'card answered' }, el('div', { class: 'top' }, el('p', {}, found.question),
    found.answers.length ? [el('blockquote', {}, found.answers[0].said), source(found.answers[0])] : [el('blockquote', {}, 'I can’t find that in anything of yours.'), el('p', {}, found.papers ? 'I only answer from letters you’ve given me and what’s in your home. I don’t guess.' : 'Give me a letter or email and I’ll be able to answer questions about it.')],
    found.answers.length > 1 ? el('ul', {}, el('li', { class: 'none' }, 'It could also be'), found.answers.slice(1).map(a => el('li', {}, a.said, ' ', source(a)))) : ''),
    el('div', { class: 'feet' }, el('button', { class: 'btn small', type: 'button', onclick: () => { found = null; draw(); } }, 'Done')))]] : []);
  $('papers').hidden = !S.papers.length;
  keyed($('paperList'), S.papers.slice(0, 8).map(p => [p.id, p, () => el('li', {}, el('button', { class: 'act', type: 'button', onclick: () => openPaper(p.id) }, p.title), el('small', {}, given(p.at).replace('given to him ', '').replace('today', 'Today')))]));
}
const openPaper = async id => { try { const p = await api('paper', { id }), d = $('sheet1'); $('paperHead').textContent = p.title; $('paperText').textContent = p.text; d.showModal(); d.scrollTop = 0; $('paperShut').onclick = () => d.close(); d.onclick = e => { if (e.target === d) d.close(); };
  $('paperDrop').onclick = () => { d.close(); act('forget', async () => { await api('paper/drop', { id }); if (found && found.answers.some(a => a.paper === id)) found = null; toast(`He’s forgotten “${p.title}”. Anything you agreed to from it is still there.`); }); }; } catch (e) { trouble(e.message); } };

function drawStart() {
  const w = wants(); document.body.classList.toggle('at-first', !!w); $('sheet').hidden = $('bar').hidden = !!w;
  if (w) { if (!first) { first = firstPage(); $('first').replaceChildren(first); document.title = 'Welcome to Marley'; } return true; }
  if ($('first').firstChild) $('first').replaceChildren();
  drawTour(); drawIdeas(); drawYours();
  // Only show what has something in it. A new home isn't a wall of empty boxes.
  const used = S.links.some(l => !told0(l)), touring = tourAt() != null;
  $('done').hidden = !used; $('money').hidden = !S.desk.bill.some(b => !b.paid); $('trust').hidden = !used || touring; $('learned').hidden = (!used || touring) && !S.rules.length;
  return false;
}
