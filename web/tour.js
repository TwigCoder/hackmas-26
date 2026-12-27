'use strict';
/* The tour. You do each thing for real, with a pointer to where. A step is done when you've done it. */

const TOUR = ['letter', 'fix', 'cal', 'say', 'money', 'pay', 'ask'], TOUR_END = TOUR.length;
const ticked = k => store.get(`tour-${k}`) === String(S.you.tour.from);
const tick = k => { if (S && tourAt() != null && !ticked(k)) $('toast').hidden = true, store.set(`tour-${k}`, String(S.you.tour.from)); };
const mineFrom = () => { const runs = new Set(S.proposals.filter(p => p.given && p.at >= S.you.tour.from).map(p => p.id)); return S.links.filter(l => runs.has(l.run) && l.status === 'done'); };
const trip = () => { const l = mineFrom().find(l => l.kind === 'event'); return l && rowOf(l); };
function tourAt() {
  const t = S.you.tour; if (!t || t.over || S.practice) return null;
  if (!ticked('letter') && !S.proposals.some(p => p.letter && p.given && p.at >= t.from && p.changes.length && p.status !== 'dismissed')) return 0;
  const n = TOUR.findIndex((k, i) => i && !ticked(k) && !(k === 'cal' && !trip()) && !(k === 'pay' && !S.money.files.length)); return n < 0 ? TOUR_END : n;
}
const coaching = () => ['say', 'ask'].includes(TOUR[tourAt()]);
const endTour = what => act('tour', async () => { S = await api('tour', { what }); found = null; if (view !== 'today') go('today'); look = () => scrollTo(0, 0); if (what === 'clear') toast('Examples removed.'); });
const dots = at => el('div', { class: 'dots7', role: 'img', 'aria-label': `Step ${at + 1} of ${TOUR_END}` }, TOUR.map((_, i) => el('i', { class: i < at ? 'done' : i === at ? 'on' : '' })));
const skips = () => el('div', { class: 'skips' }, el('button', { class: 'act', type: 'button', onclick: () => { tick(TOUR[tourAt()]); draw(); } }, 'Skip this'), el('button', { class: 'act', type: 'button', onclick: () => endTour('over') }, 'End tour'));

/* Something to pick up and drop into the box. Tapping it, or pressing Enter, does the same. */
function lift(kid, label, give) {
  let from = null, moved = false, gone = false; const box = $('ask');
  const fly = () => { if (gone || busy) return; gone = true; const a = e.getBoundingClientRect(), b = box.getBoundingClientRect(), end = () => { e.style.visibility = 'hidden'; document.body.classList.remove('holding'); give(); };
    if (still.matches || !e.animate) return end();
    const was = e.style.transform || 'none', an = e.animate([{ transform: was, opacity: 1 }, { transform: `translate(${b.left + b.width / 2 - a.left - a.width / 2 + (from ? from.dx : 0)}px,${b.top + b.height / 2 - a.top - a.height / 2 + (from ? from.dy : 0)}px) scale(.08)`, opacity: .2 }], { duration: 420, easing: 'cubic-bezier(.5,0,.8,.6)' }); an.onfinish = end; an.oncancel = end; };
  const over = y => y < $('bar').getBoundingClientRect().bottom + 30;
  const e = el('button', { class: 'lift', type: 'button', disabled: !!busy, onclick: () => { if (moved) { moved = false; return; } from = null; fly(); },
    onpointerdown: x => { if (x.pointerType !== 'mouse' || x.button) return; from = { x: x.clientX, y: x.clientY, dx: 0, dy: 0 }; moved = false; e.setPointerCapture(x.pointerId); },
    onpointermove: x => { if (!from || gone) return; from.dx = x.clientX - from.x; from.dy = x.clientY - from.y; if (!moved && Math.hypot(from.dx, from.dy) < 6) return; moved = true; document.body.classList.add('holding'); e.classList.add('up'); $('ask').classList.toggle('ready', over(x.clientY)); e.style.transform = `translate(${from.dx}px,${from.dy}px) rotate(-2deg)`; },
    onpointerup: x => { if (!from || !moved) return; $('ask').classList.remove('ready'); if (over(x.clientY)) return fly(); document.body.classList.remove('holding'); e.classList.remove('up'); e.style.transform = ''; from = null; },
    onpointercancel: () => { from = null; moved = false; document.body.classList.remove('holding'); e.classList.remove('up'); e.style.transform = ''; } }, el('span', { class: 'hid' }, `${label}. `), kid);
  return e;
}
let cardWas = null;
function drawTour() {
  const at = tourAt(), step = TOUR[at], box = $('tour'), fine = matchMedia('(hover:hover) and (pointer:fine)').matches; document.body.dataset.tour = at == null ? '' : step || 'end';
  if (step === 'fix' && !scan && !busy) { tick('fix'); return draw(); }
  if (at == null || !['letter', 'money'].includes(step) && at !== TOUR_END) { cardWas = null; return keyed(box, []); }
  if (cardWas !== at) { cardWas = at; setTimeout(() => scrollTo(0, 0)); }
  const how = fine ? 'Drag it into the box at the top, or just click it.' : 'Tap it to give it to me.', head = (h, t) => el('div', { class: 'title' }, el('div', {}, el('h2', {}, h), el('p', {}, t)), at < TOUR_END ? dots(at) : '');
  const bank = () => el('figure', { class: 'paper bank' }, el('div', { class: 'from' }, 'Example bank statement'), el('div', { class: 'typed' }, 'GREENLEAF GROCERY\nBRIGHTSIDE ELECTRIC\nPIZZA PLACE\nFILMBOX STREAMING\nand 60 more'));
  keyed(box, [['card' + at, [at, busy], () => el('article', { class: 'tour' }, step === 'letter' ? [head('Here’s a letter from school', how), el('div', { class: 'desk' }, lift(paper(S.you.letter, false), 'Give Marley the letter from school', () => act('give', async () => landed(await api('practise', {}))))), el('p', { class: 'own' }, 'Got a real one handy? ', el('button', { class: 'act', type: 'button', onclick: () => hand() }, 'Use that instead')), skips()]
    : step === 'money' ? [head('Now a bank statement', `This one’s made up. ${how}`), el('div', { class: 'desk' }, lift(bank(), 'Give Marley the example bank statement', () => act('give', async () => { S = await api('tour', { what: 'statement' }); tick('money'); go('money'); }))), skips()]
      : [head('You’re set', 'Now try it with your own mail. Shall I remove the examples, so you start fresh?'), el('div', { class: 'go' }, el('button', { class: 'btn main', type: 'button', disabled: !!busy, onclick: () => endTour('clear') }, 'Remove them'), el('button', { class: 'btn', type: 'button', disabled: !!busy, onclick: () => endTour('over') }, 'Keep them'))])]]);
}

// ---- the pointer: a note beside the thing to press
let lit = null, coachAt = '', typing = 0;
function typeIn(text) {
  clearInterval(typing); typing = 0; const q = $('q'); q.value = ''; let n = 0; if (still.matches) { q.value = text; return drawCoach(); }
  typing = setInterval(() => { q.value = text.slice(0, ++n); if (n >= text.length) { clearInterval(typing); typing = 0; drawCoach(); } }, 16);
}
function pointTo() {
  const step = TOUR[tourAt()], nav = v => document.querySelector(`#nav a:nth-child(${VIEWS.findIndex(x => x[0] === v) + 1})`), chips = list => el('div', { class: 'tries' }, list.map(t => el('button', { class: 'btn small', type: 'button', onclick: () => typeIn(t) }, t)));
  if (step === 'cal') {
    const e = trip(), day = e.start.slice(0, 10);
    if (view !== 'calendar') return [nav('calendar'), 'See where it went', `“${e.title}” is on your calendar now. Open it.`];
    if (picked !== day) return showing !== day.slice(0, 7) ? [$(day > showing ? 'calNext' : 'calBack'), 'It’s in another month', 'Go to the month the trip is in.'] : [document.querySelector(`[data-day="${day}"]`).closest('.cell'), 'There it is', `Press ${fullDay(day)}.`];
    return [[...$('dayList').querySelectorAll('.open')].find(b => b.textContent.startsWith(e.title)), 'Open it', 'You can change anything I add.'];
  }
  if (step === 'say') return [$('ask'), 'Tell me things, however you like', S.ai.on ? 'Say several at once. Pick one, or type your own.' : 'Pick one, or type your own.', chips(S.you.tries)];
  if (step === 'pay') return view !== 'money' ? [nav('money'), 'See where it goes', 'Open Money.'] : [$('spend').querySelector('.bar-row'), 'This is where most of it goes', 'Press it to see each payment.'];
  if (step === 'ask') return [$('ask'), 'Ask about anything you’ve given me', 'I keep every letter, so you don’t have to.', chips([S.you.question, 'What does the zoo trip cost?'])];
}
function drawCoach() {
  const c = $('coach'), at = S ? tourAt() : null, open_ = document.querySelector('dialog[open]'), to = at == null || wants() || open_ || busy ? null : pointTo();
  if (lit && (!to || lit !== to[0])) { lit.classList.remove('lit'); lit = null; }
  if (!to || !to[0]) { c.hidden = true; return; }
  const [target, head, text, more] = to, ready = coaching() && !typing && $('q').value.trim(), sig = `${at}${head}${text}${!!ready}`; lit = target; target.classList.add('lit');
  if (coachAt !== sig || c.hidden) { const had = c.contains(document.activeElement); coachAt = sig; c.replaceChildren(el('div', { role: 'status' }, el('h2', {}, head), el('p', {}, text)), more || '', ready ? el('button', { class: 'btn main', type: 'button', onclick: () => $('ask').requestSubmit() }, TOUR[at] === 'ask' ? 'Ask it' : 'Tell Marley') : '', el('div', { class: 'coachfoot' }, dots(at), skips())); c.hidden = false; const r = target.getBoundingClientRect(); if (r.top < 90 || r.bottom > innerHeight - 90) if (!$('bar').contains(target) && !$('nav').contains(target)) target.scrollIntoView({ block: 'center' }); if (had) { const b = c.querySelector('.btn'); if (b) b.focus({ preventScroll: true }); } }
  place();
}
function place() {
  const c = $('coach'); if (c.hidden || !lit) return;
  const r = lit.getBoundingClientRect(), w = c.offsetWidth, h = c.offsetHeight, gap = 14, phone = innerWidth < 700, below = r.bottom + gap + h < innerHeight - (phone ? 80 : 10), above = r.top - gap - h > 10, side = (!below && !above || !phone && $('nav').contains(lit)) && r.right + gap + w < innerWidth;
  const x = side ? r.right + gap : Math.max(12, Math.min(innerWidth - w - 12, r.left + Math.min(r.width / 2, 60) - 40)), y = side ? Math.max(10, Math.min(innerHeight - h - 10, r.top)) : below ? r.bottom + gap : above ? r.top - gap - h : innerHeight - h - (phone ? 90 : 10);
  c.style.left = `${x}px`; c.style.top = `${y}px`; c.dataset.side = side ? 'right' : below ? 'below' : above ? 'above' : 'over'; c.style.setProperty('--at', `${Math.max(18, Math.min(w - 30, r.left + r.width / 2 - x - 7))}px`);
}
addEventListener('scroll', place, { passive: true }); addEventListener('resize', place);
for (const d of document.querySelectorAll('dialog')) d.addEventListener('close', () => setTimeout(() => { if (S && !wants()) draw(); }));
