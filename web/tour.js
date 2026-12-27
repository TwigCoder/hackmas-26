'use strict';
/* The practice run. A made-up family moves into a home of their own (family.py), you do each thing
   for real with a pointer to where, and at the end that home is deleted. A step is done when you've
   done it, however you got there. */

const mineFrom = () => { const runs = new Set(S.proposals.filter(p => p.given).map(p => p.id)); return S.links.filter(l => runs.has(l.run) && l.status === 'done'); };
const trip = () => { const l = mineFrom().find(l => l.kind === 'event' && /zoo/i.test(l.what)); return l && rowOf(l); };
const inNeeds = re => [...$('needList').children].find(li => re.test(li.textContent)), buttonIn = (li, re) => li && [...li.querySelectorAll('button')].find(b => re.test(b.textContent));
const navTo = v => document.querySelector(`#nav a:nth-child(${VIEWS.findIndex(x => x[0] === v) + 1})`);
const on = (v, head, then) => view === v ? then() : [navTo(v), head, `Open ${VIEWS.find(x => x[0] === v)[1]}.`];
const chips = list => el('div', { class: 'tries' }, list.map(t => el('button', { class: 'btn small', type: 'button', onclick: () => typeIn(t) }, t)));
const ahead_ = k => S.ahead.some(a => a.kind === k), sent = () => S.proposals.find(p => p.mail), dinners = () => S.proposals.find(p => p.recipe === 'dinners'), open_ = p => p && ['waiting', 'partly'].includes(p.status);
const nextUp = () => el('button', { class: 'btn main', type: 'button', onclick: () => { tick(TOUR[tourAt()]); draw(); } }, 'Next');
// [step, chapter, where to point, when it's done, when it applies]
const STEPS = {
  move: ['Meet the family'],
  today: ['Your day', () => on('today', 'Start with today', () => [buttonIn(inNeeds(/library/i), /Done/) || inNeeds(/library/i), 'Start with what needs you', 'The library books were due yesterday. Say they’re back.']), () => !S.reminders.some(r => /library/i.test(r.text))],
  rain: ['Your day', () => on('today', 'Back to today', () => [buttonIn(inNeeds(/soccer/i), /Remind/) || inNeeds(/soccer/i), 'Rain on the match', 'I check your plans against the forecast. Have me remind you what to bring.']), () => !ahead_('weather'), () => ahead_('weather')],
  clash: ['Your day', () => on('today', 'Back to today', () => [buttonIn(inNeeds(/overlap/i), /dentist/i) || inNeeds(/overlap/i), 'Two things at once', 'Move the dentist. Change the start to 2pm and save, and the end moves with it.']), () => !ahead_('clash'), () => ahead_('clash')],
  letter: ['Letters and mail'], fix: ['Letters and mail'],
  cal: ['Letters and mail', () => {
    const e = trip(), day = e.start.slice(0, 10); if (view !== 'calendar') return [navTo('calendar'), 'See where it went', `“${e.title}” is on the calendar now. Open it.`];
    if (picked !== day) return showing !== day.slice(0, 7) ? [$(day > showing ? 'calNext' : 'calBack'), 'It’s in another month', 'Go to the month the trip is in.'] : [document.querySelector(`[data-day="${day}"]`).closest('.cell'), 'There it is', `Press ${fullDay(day)}. You can drag things to another day here too.`];
    return [[...$('dayList').querySelectorAll('.open')].find(b => b.textContent.startsWith(e.title)), 'Open it', 'You can change anything I add.'];
  }, null, () => trip()],
  bill: ['Letters and mail'],
  mail: ['Letters and mail', () => sent() && on('today', 'You’ve got mail', () => [buttonIn(inNeeds(/booster/i), /Add/) || inNeeds(/booster/i), 'From someone new, so I ask', 'Say yes once, and their mail is sorted without asking from then on.']), () => sent() && !open_(sent())],
  say: ['Just say it', () => [$('ask'), 'Tell me things, however you like', S.ai.on ? 'Say several at once. Pick one, or type or say your own.' : 'Pick one, or type your own.', chips(S.trial.say)]],
  ask: ['Just say it', () => [$('ask'), 'Ask instead of searching', 'The answers are in the family’s letters. I keep every one.', chips(S.trial.ask)]],
  money: ['Money'],
  pay: ['Money', () => on('money', 'See where it goes', () => [$('spend').querySelector('.bar-row'), 'This is where most of it goes', 'Press it to see each payment.']), null, () => S.money.files.length > 1],
  price: ['Money', () => on('today', 'I noticed something', () => [buttonIn(inNeeds(/went up/i), /Update/) || inNeeds(/went up/i), 'A price crept up', 'It was in the statement you just gave me. Update the bill, or write to cancel it.']), () => !ahead_('price'), () => ahead_('price')],
  dinners: ['Bigger jobs', () => open_(dinners()) ? on('today', 'Your dinners are ready', () => [$('needList').querySelector('.card .btn.main') || inNeeds(/dinner/i), 'Look it over, then add it', 'Quick meals on busy days, a shopping list to match, and no nuts, because of Leo.']) : [$('ask'), 'Hand over a bigger job', 'I’ll plan the week around what’s already on.', el('div', { class: 'tries' }, el('button', { class: 'btn small', type: 'button', onclick: () => ask({ recipe: 'dinners' }) }, 'Plan this week’s dinners'))], () => dinners() && !open_(dinners())],
  write: ['Bigger jobs', () => [$('ask'), 'Get a letter written', 'I’ll use what’s in the gym’s own letter. I never send anything myself.', chips([S.trial.cancel])]],
  undo: ['You’re in charge', () => {
    if (!S.desk.item.some(i => i.got)) return on('today', 'Everything can be undone', () => [$('todayShop').querySelector('.box'), 'Tick something off by mistake', 'Go on, pick anything.']);
    const b = $('toast').hidden ? null : $('toast').querySelector('button'); return b ? [b, 'Now take it back', 'Nearly everything I do can be undone like this.'] : [$('ask'), 'Now take it back', 'You can just ask.', chips(['Undo that'])];
  }, null, () => S.desk.item.length],
  auto: ['You’re in charge', () => on('settings', 'You decide how much I do', () => [$('firstSet'), 'You decide how much I do', 'I add what’s clear from a letter. Choose Show me first to check everything yourself.', nextUp()])] };
const TOUR = Object.keys(STEPS), TOUR_END = TOUR.length;
const ticked = k => S.trial.done.includes(k);
const tick = k => { if (!S || !S.trial || ticked(k)) return; S.trial.done.push(k); if (k !== 'today' && k !== 'undo') $('toast').hidden = true; api('trial', { what: 'done', part: k }).catch(() => { /* it'll be worked out again */ }); };
const hit = k => { if (S && TOUR[tourAt()] === k) tick(k); };  // only when it's the step you're on
let strolling = false;  // finished, and still looking round
function tourAt() {
  if (!S || !S.trial || strolling) return null;
  const past = Math.max(-1, ...S.trial.done.map(k => TOUR.indexOf(k))), n = TOUR.findIndex((k, i) => i > past && !(STEPS[k][3] && !STEPS[k][3]())); return n < 0 ? TOUR_END : n;
}
const coaching = () => ['say', 'ask', 'write'].includes(TOUR[tourAt()]);
const leave = done => { store.set('tour-left', done ? 'done' : 'left'); location.hash = ''; };
const progress = at => el('div', { class: 'prog', role: 'img', 'aria-label': `Step ${at + 1} of ${TOUR_END}, ${STEPS[TOUR[at]][0]}` }, el('span', {}, STEPS[TOUR[at]][0]), el('i', {}, el('b', { style: `width:${Math.round(at / TOUR_END * 100)}%` })), el('span', {}, `${at + 1} of ${TOUR_END}`));
const skips = () => el('div', { class: 'skips' }, el('button', { class: 'act', type: 'button', onclick: () => { tick(TOUR[tourAt()]); draw(); } }, 'Skip this'), el('button', { class: 'act', type: 'button', onclick: () => finish() }, 'End tour'));

/* Something to pick up and drop into the box. Tapping it, or pressing Enter, does the same. */
function lift(kid, label, give) {
  let from = null, moved = false, gone = false; const box = $('ask');
  const fly = () => { if (gone || busy) return; gone = true; const a = e.getBoundingClientRect(), b = box.getBoundingClientRect(), end = () => { e.style.visibility = 'hidden'; document.body.classList.remove('holding'); give(); };
    if (still.matches || !e.animate) return end();
    const was = e.style.transform || 'none', an = e.animate([{ transform: was, opacity: 1 }, { transform: `translate(${b.left + b.width / 2 - a.left - a.width / 2 + (from ? from.dx : 0)}px,${b.top + b.height / 2 - a.top - a.height / 2 + (from ? from.dy : 0)}px) scale(.08)`, opacity: .2 }], { duration: 420, easing: 'cubic-bezier(.5,0,.8,.6)' }); an.onfinish = end; an.oncancel = end; };
  const over = y => y < $('bar').getBoundingClientRect().bottom + 30, drop = () => { from = null; document.body.classList.remove('holding'); e.classList.remove('up'); e.style.transform = ''; };
  const e = el('button', { class: 'lift', type: 'button', disabled: !!busy, onclick: () => { if (moved) { moved = false; return; } from = null; fly(); },
    onpointerdown: x => { if (x.pointerType !== 'mouse' || x.button) return; from = { x: x.clientX, y: x.clientY, dx: 0, dy: 0 }; moved = false; e.setPointerCapture(x.pointerId); },
    onpointermove: x => { if (!from || gone) return; from.dx = x.clientX - from.x; from.dy = x.clientY - from.y; if (!moved && Math.hypot(from.dx, from.dy) < 6) return; moved = true; document.body.classList.add('holding'); e.classList.add('up'); $('ask').classList.toggle('ready', over(x.clientY)); e.style.transform = `translate(${from.dx}px,${from.dy}px) rotate(-2deg)`; },
    onpointerup: x => { if (!from || !moved) { from = null; return; } $('ask').classList.remove('ready'); over(x.clientY) ? fly() : drop(); },
    onpointercancel: () => { moved = false; drop(); } }, el('span', { class: 'hid' }, `${label}. `), kid);
  return e;
}

// ---- moving in, and moving out
const ROOMS = [['people', 'Leo, Mia, Jo and Grandma Rose', 'Their birthdays, allergies and shoe sizes. And Biscuit, the dog.'], ['week', 'Soccer, ballet, swimming and the vet', 'A full week, with one clash in it.'], ['lists', 'To-dos and shopping', 'One’s already late.'], ['bills', 'Six bills', 'Rent, electricity, the gym and the rest.'], ['letters', 'Five letters', 'From the school, the vet, the landlord, the gym and the pool.'], ['spending', 'Three months of spending', 'Sorted, with a budget.']];
let moving = -1;
async function moveIn() {
  moving = 0; draw();
  try { for (const [part] of ROOMS) { const wait = new Promise(ok => setTimeout(ok, still.matches ? 80 : 750)); await api('trial', { what: 'build', part }); await wait; moving++; await refresh(); } tick('move'); } catch (e) { trouble(e.message); }
  moving = -1; draw(); scrollTo(0, 0);
}
async function finish() {
  if (moving >= 0) return; go('today'); scrollTo(0, 0); document.body.classList.add('leaving'); $('coach').hidden = true;
  await new Promise(ok => setTimeout(ok, still.matches ? 0 : 1100));
  try { await api('erase', {}); } catch { /* it's cleared by itself later */ }
  leave(true);
}
/* Back in your own home: nothing to tidy, because none of it was here. */
async function cameBack() {
  const how = store.get('tour-left'); if (world || !how || !S) return; store.set('tour-left', '');
  await act('tour', async () => { await api('tour', { what: 'over' }); }); toast(how === 'done' ? 'The Parkers have gone, and everything of theirs with them. This one’s yours.' : 'This is your own account.');
}
const took = () => ({ letters: S.proposals.filter(p => p.letter).length, did: S.links.filter(l => l.status === 'done').length });

let cardWas = null;
function drawTour() {
  $('trial').hidden = world !== 'tour'; $('trialEnd').onclick = () => finish(); document.body.dataset.tour = '';
  if (world !== 'tour') return drawOffer();
  const at = tourAt(), step = TOUR[at], box = $('tour'), fine = matchMedia('(hover:hover) and (pointer:fine)').matches;
  if (at != null && at < TOUR_END && (step === 'fix' && !scan && !busy || STEPS[step][2] && !busy && !document.querySelector('dialog[open]') && STEPS[step][2]())) { tick(step); return draw(); }
  document.body.dataset.tour = at == null ? '' : step || 'end';
  if (at == null || !(at === TOUR_END || ['move', 'letter', 'bill', 'money'].includes(step) || step === 'mail' && !sent())) { cardWas = null; return keyed(box, []); }
  if (cardWas !== at) { cardWas = at; setTimeout(() => scrollTo(0, 0)); }
  const how = fine ? 'Drag it into the box at the top, or just click it.' : 'Tap it to give it to me.', head = (h, t) => [at < TOUR_END ? progress(at) : '', el('h2', {}, h), el('p', {}, t)], hold = (kid, label, give) => el('div', { class: 'desk' }, lift(kid, label, give));
  const bank = () => el('figure', { class: 'paper bank' }, el('div', { class: 'from' }, 'This week’s spending'), el('div', { class: 'typed' }, 'GREENLEAF GROCERY\nFILMBOX\nPIZZA PLACE\nPIZZA PLACE\nMORNING STAR COFFEE'));
  const cards = {
    move: () => [head('Meet the Parkers', 'They’re made up, and they’re about to move in, so you can try everything without touching your own account. It takes about five minutes. When you’ve finished, they and everything of theirs are deleted.'),
      el('ol', { class: 'rooms' }, ROOMS.map(([, a, b], i) => el('li', { class: i < moving ? 'in' : i === moving ? 'now' : '' }, el('i', { 'aria-hidden': 'true' }), el('div', {}, el('b', {}, a), el('small', {}, b))))),
      moving < 0 ? el('div', { class: 'go' }, el('button', { class: 'btn main', type: 'button', onclick: moveIn }, 'Move them in'), el('button', { class: 'act', type: 'button', onclick: () => leave(false) }, 'Not now')) : el('p', { role: 'status', class: 'hint' }, `Moving in: ${(ROOMS[moving] || ['', 'nearly done'])[1]}`)],
    letter: () => [head('A letter comes home from school', how), hold(paper(S.you.letter, false), 'Give Marley the letter from school', () => act('give', async () => { await landed(await api('trial', { what: 'letter' })); tick('letter'); })), skips()],
    bill: () => [head('Now one that isn’t quite right', `The electric bill is usually ${cash({ currency: S.money.symbol, amount: 84 })}. ${how}`), hold(paper(S.trial.electric, false), 'Give Marley the electric bill', () => act('give', async () => landed(await api('trial', { what: 'bill' })))), skips()],
    mail: () => [head('Mail can come straight to me', 'I can have my own email address. Forward me things, or have your mail do it for you.'), hold(el('figure', { class: 'paper envelope' }, el('div', { class: 'from' }, 'Riverside Vets'), el('div', {}, 'Biscuit’s booster')), 'Let the vet’s email arrive', () => act('give', async () => { await api('trial', { what: 'mail' }); go('today'); })), skips()],
    money: () => [head('Give me a bank statement', `I sort the spending and look for anything odd. ${how}`), hold(bank(), 'Give Marley this week’s statement', () => act('give', async () => { await api('trial', { what: 'statement' }); tick('money'); go('money'); })), skips()] };
  keyed(box, [['card' + at, [at, busy, moving], () => el('article', { class: 'tour' }, at === TOUR_END ? [head('That’s everything', `You gave me ${words(took().letters, 'letter')}, and between us we got ${words(took().did, 'thing')} done. Now the Parkers move out, and you start with a clean page.`),
    el('div', { class: 'go' }, el('button', { class: 'btn main', type: 'button', disabled: !!busy, onclick: finish }, 'Clear it all and start mine'), el('button', { class: 'btn', type: 'button', onclick: () => { strolling = true; draw(); } }, 'Look round a bit more'))] : cards[step]())]]);
}
// In your own home: the offer of a practice run, until you've had it or said no.
function drawOffer() {
  const t = S.you.tour, box = $('tour'), over = what => act('tour', () => api('tour', { what }));
  keyed(box, world || t.over ? [] : [['offer', [t.samples, busy], () => el('article', { class: 'tour' }, t.samples ? [el('h2', {}, 'You still have the old examples'), el('p', {}, 'They’re from the tour. Shall I take them out?'), el('div', { class: 'go' }, el('button', { class: 'btn main', type: 'button', onclick: () => over('clear') }, 'Remove them'), el('button', { class: 'btn', type: 'button', onclick: () => over('over') }, 'Keep them'))]
    : [el('h2', {}, 'Practice on a made-up family first?'), el('p', {}, 'The Parkers have two kids, a dog and a busy week. Run their home for five minutes and you’ll have used everything I do. Then it’s all deleted, and nothing of yours is touched.'),
      el('div', { class: 'go' }, el('button', { class: 'btn main', type: 'button', onclick: () => { location.hash = 'tour'; } }, 'Start the practice run'), el('button', { class: 'btn', type: 'button', disabled: !!busy, onclick: () => over('over') }, 'Skip it'))])]]);
}

// ---- the pointer: a note beside the thing to press
let lit = null, coachAt = '', typing = 0;
function typeIn(text) {
  clearInterval(typing); typing = 0; const q = $('q'); q.value = ''; let n = 0; if (still.matches) { q.value = text; return drawCoach(); }
  typing = setInterval(() => { q.value = text.slice(0, ++n); if (n >= text.length) { clearInterval(typing); typing = 0; drawCoach(); } }, 16);
}
function drawCoach() {
  const c = $('coach'), at = S ? tourAt() : null, how = at != null && at < TOUR_END && STEPS[TOUR[at]][1], to = !how || document.querySelector('dialog[open]') || busy || moving >= 0 || document.body.classList.contains('leaving') ? null : how();
  if (lit && (!to || lit !== to[0])) { lit.classList.remove('lit'); lit = null; }
  if (!to || !to[0]) { c.hidden = true; return; }
  const [target, head, text, more] = to, typed = $('q').value.trim(), ready = more && target === $('ask') && !typing && typed, sig = `${at}${head}${text}${!!ready}`; lit = target; target.classList.add('lit');
  if (coachAt !== sig || c.hidden) {
    const had = c.contains(document.activeElement); coachAt = sig; c.replaceChildren(progress(at), el('div', { role: 'status' }, el('h2', {}, head), el('p', {}, text)), more || '', ready ? el('button', { class: 'btn main', type: 'button', onclick: () => $('ask').requestSubmit() }, TOUR[at] === 'ask' ? 'Ask it' : 'Tell Marley') : '', skips()); c.hidden = false;
    const seen = () => { if (lit !== target || c.hidden) return; const r = target.getBoundingClientRect(); if ((r.top < 90 || r.bottom > innerHeight - 90) && !$('bar').contains(target) && !$('nav').contains(target) && !$('toast').contains(target)) target.scrollIntoView({ block: 'center' }); place(); };
    seen(); setTimeout(seen, 60);  // changing page scrolls to the top just after this
    if (had) { const b = c.querySelector('.btn'); if (b) b.focus({ preventScroll: true }); }
  }
  place();
}
function place() {
  const c = $('coach'); if (c.hidden || !lit) return;
  const r = lit.getBoundingClientRect(), w = c.offsetWidth, h = c.offsetHeight, gap = 14, phone = innerWidth < 700, below = r.bottom + gap + h < innerHeight - (phone ? 80 : 10), above = r.top - gap - h > 10, side = (!below && !above || !phone && $('nav').contains(lit)) && r.right + gap + w < innerWidth;
  const x = side ? r.right + gap : Math.max(12, Math.min(innerWidth - w - 12, r.left + Math.min(r.width / 2, 60) - 40)), y_ = side ? Math.max(10, Math.min(innerHeight - h - 10, r.top)) : below ? r.bottom + gap : above ? r.top - gap - h : innerHeight - h - (phone ? 90 : 10);
  const y = Math.max(8, Math.min(innerHeight - h - (phone ? 84 : 8), y_));
  c.style.left = `${x}px`; c.style.top = `${y}px`; c.dataset.side = side ? 'right' : below ? 'below' : above ? 'above' : 'over'; c.style.setProperty('--at', `${Math.max(18, Math.min(w - 30, r.left + r.width / 2 - x - 7))}px`);
}
addEventListener('scroll', place, { passive: true }); addEventListener('resize', place);
for (const d of document.querySelectorAll('dialog')) d.addEventListener('close', () => setTimeout(() => { if (d.id === 'write') hit('write'); if (S && !wants()) draw(); }));
