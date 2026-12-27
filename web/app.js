'use strict';
const $ = id => document.getElementById(id);
function el(tag, props, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (k === 'class') e.className = v; else if (k === 'style') e.style.cssText = v; else if (k.startsWith('on')) e[k] = v;
    else if (v === true) e.setAttribute(k, ''); else if (v !== false && v != null) e.setAttribute(k, v);
  }
  e.append(...kids.flat(3).filter(k => k != null && k !== false && k !== ''));
  return e;
}
/* Update a list in place: a row is rebuilt only when what it shows has changed, so
   focus, typing and animations survive the refresh that runs in the background. */
function keyed(parent, rows) {
  const old = new Map([...parent.children].map(c => [c.dataset.key, c]));
  let at = parent.firstElementChild;
  for (const [key, sig, make] of rows) {
    const s = JSON.stringify(sig);
    let e = old.get(key);
    if (!e || e._sig !== s) {
      const had = e && e.contains(document.activeElement) && document.activeElement.dataset.f;
      const n = make(); n.dataset.key = key; n._sig = s;
      if (e) { if (at === e) at = n; e.replaceWith(n); }
      e = n;
      if (had) { const f = e.querySelector(`[data-f="${CSS.escape(had)}"]`); if (f) f.focus(); }
    }
    old.delete(key);
    if (e === at) at = at.nextElementSibling; else parent.insertBefore(e, at);
  }
  old.forEach(e => e.remove());
}
const NUM = ['no', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten'];
const word = n => NUM[n] || String(n);
const count = (n, one, many) => `${n} ${n === 1 ? one : many || one + 's'}`;
const words = (n, one, many) => `${word(n)} ${n === 1 ? one : many || one + 's'}`;
const cap = s => s.charAt(0).toUpperCase() + s.slice(1);
const mac = /Mac|iP/.test(navigator.platform);
const store = { get(k) { try { return localStorage.getItem(k); } catch { return null; } }, set(k, v) { try { localStorage.setItem(k, v); } catch { /* private mode */ } } };

if (location.hash.startsWith('#key=')) { store.set('key', location.hash.slice(5)); history.replaceState(null, '', location.pathname); }
const world = location.hash === '#pretend' ? 'pretend' : '', invited = /^#home=([0-9a-f]{32})$/.exec(location.hash);
addEventListener('hashchange', () => location.reload());
let me = store.get('visitor');
if (!me) { me = [...crypto.getRandomValues(new Uint8Array(16))].map(b => b.toString(16).padStart(2, '0')).join(''); store.set('visitor', me); }
async function api(path, body) {
  const r = await fetch('/api/' + path, { method: body ? 'POST' : 'GET', body: body && JSON.stringify(body), headers: { 'Content-Type': 'application/json', 'X-Marley-Key': store.get('key') || '', 'X-Marley-Visitor': me, 'X-Marley-World': world, 'X-Marley-Lang': navigator.language || '', 'X-Marley-Zone': Intl.DateTimeFormat().resolvedOptions().timeZone || '' } })
    .catch(() => { throw Error('Marley isn’t answering. He may be restarting; this page will catch up by itself.'); });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw Error(d.error || 'That didn’t work.');
  return d;
}

let S = null, W = null, seenWorld = null, busy = '', undoing = null, editing = null, fresh = new Set(), allTrust = false;
const picks = new Map(), open = new Map(), full = new Set();
const since = Number(store.get('lastVisit') || 0);
addEventListener('pagehide', () => store.set('lastVisit', Date.now() / 1000));

const now = () => new Date(S.now);
const dayOf = d => d.toLocaleDateString('en-CA');
function ago(at) {
  const s = Math.max(0, now() / 1000 - at), d = new Date(at * 1000), t = d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
  if (s < 50) return 'just now';
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (dayOf(d) === dayOf(now())) return t;
  return `${d.toLocaleDateString([], { weekday: 'short', day: 'numeric', month: 'short' })}, ${t}`;
}
const inText = iso => { const d = dayName(iso); return /^(Today|Tomorrow)$/.test(d) ? d.toLowerCase() : d; };
function dayName(iso) {
  const diff = Math.round((new Date(iso.slice(0, 10) + 'T12:00') - new Date(dayOf(now()) + 'T12:00')) / 864e5);
  return diff === 0 ? 'Today' : diff === 1 ? 'Tomorrow' : diff < 0 ? 'Overdue' : new Date(iso.slice(0, 10) + 'T12:00').toLocaleDateString([], diff < 7 ? { weekday: 'long' } : { day: 'numeric', month: 'short' });
}

// ---- doing things
function trouble(text) { $('say').hidden = !text; $('say').textContent = text || ''; if (text) $('say').scrollIntoView({ block: 'nearest' }); }
let toastTimer;
function toast(text, label, fn) {
  clearTimeout(toastTimer);
  const t = $('toast'); t.hidden = true; void t.offsetWidth;
  t.replaceChildren(el('span', {}, text), label ? el('button', { type: 'button', onclick: () => { t.hidden = true; fn(); } }, label) : '');
  t.hidden = false;
  const arm = () => { toastTimer = setTimeout(() => { t.hidden = true; }, label ? 9000 : 4500); };
  t.onmouseenter = t.onfocusin = () => clearTimeout(toastTimer); t.onmouseleave = t.onfocusout = arm; arm();
}
let look = null;  // what to bring into view once the answer has been drawn
async function act(name, fn) {
  if (busy) return;
  busy = name; trouble(''); draw();
  try { await fn(); } catch (e) { trouble(e.message); }
  busy = ''; await refresh();
  if (look) { const f = look; look = null; f(); }
}
const bring = id => { look = () => { const c = document.querySelector(`[data-key="${id}"]`); if (!c) return; const r = c.getBoundingClientRect(); if (r.top < 92 || r.bottom > innerHeight) c.scrollIntoView({ block: 'start' }); const b = c.querySelector('.btn.main'); if (b) b.focus({ preventScroll: true }); }; };
const ask = (body, label) => act(label || 'ask', async () => {
  const p = await api('propose', body);
  if (p.status === 'empty') toast(p.said || 'Nothing needs changing.');
  else if (p.status === 'done') { fresh = new Set(p.results.map(r => r.link)); toast(`Done. ${cap(words(p.results.length, 'change'))}, no need to ask.`, 'Undo', () => plan(p.results.map(r => r.link))); }
  else bring(p.id);
});

// ---- proposals
const made = p => new Set(Object.keys(p.past && p.past.made || {}).map(Number));
const left = p => p.changes.filter(c => !made(p).has(c.n));
const needs = (all, start) => { const out = new Set(), todo = [...start]; while (todo.length) { const n = todo.pop(); if (!out.has(n)) { out.add(n); todo.push(...all[n].needs); } } return out; };
const needing = (all, n) => { const out = new Set([n]); for (const c of all) if (c.needs.some(m => out.has(m))) out.add(c.n); return out; };
function pick(p) {
  // Anything flagged starts unticked, and so does whatever rests on it.
  const had = picks.get(p.id);
  if (had && had.count === p.changes.length) return had.set;
  const set = new Set(left(p).map(c => c.n));
  left(p).filter(c => c.flags.some(f => !f.soft)).forEach(c => needing(p.changes, c.n).forEach(n => set.delete(n)));
  picks.set(p.id, { set, count: p.changes.length });
  return set;
}
const waiting = () => S.proposals.filter(p => ['waiting', 'partly', 'question'].includes(p.status) && (p.status === 'question' || left(p).length)).reverse();
const VERB = { create: 'New', update: 'Change', remove: 'Delete' }, KIND = { item: 'shopping item', thread: 'email', person: 'birthday' };
const cash = b => `${b.currency || ''}${Number(b.amount || 0).toLocaleString([], { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
function named(p, text) { for (const c of p.changes) if (c.ref.includes('~')) text = text.split(c.ref).join(`“${c.fields.title || c.fields.path || 'the new one'}”`); return text; }
function diff(p, c) {
  const out = [];
  if (c.op === 'remove') return out;
  for (const [f, v] of Object.entries(c.fields)) {
    const was = c.before && c.before[f];
    if (c.app === 'files') { if (f === 'content' && !String(v).startsWith('base64:') && c.op === 'create') out.push(el('div', {}, String(v).slice(0, 400))); continue; }
    if (c.kind === 'thread') continue;
    if (c.kind === 'bill') { if (f === 'amount') out.push(el('div', {}, `${cash(c.fields)}${c.fields.every ? ` every ${c.fields.every}` : ''}${c.fields.due ? `, next due ${inText(c.fields.due)}` : ''}`)); continue; }
    if (c.kind === 'item') { if (f === 'for' && v) out.push(el('div', {}, `For ${v}`)); continue; }
    if (c.kind === 'person') { if (f === 'birthday') out.push(el('div', {}, new Date(`${v.length === 5 ? '2028-' + v : v}T12:00`).toLocaleDateString([], { day: 'numeric', month: 'long', ...(v.length === 5 ? {} : { year: 'numeric' }) }))); continue; }
    if (c.op === 'create' && (['title', 'path', 'issue', 'priority', 'with', 'tool'].includes(f) || v === '' || v == null)) continue;
    if (Array.isArray(v)) {
      const gone = (was || []).filter(x => !v.includes(x)), add = v.filter(x => !(was || []).includes(x));
      if (gone.length || add.length) out.push(el('div', {}, gone.map(x => [el('del', {}, x), ' ']), add.map(x => [el('ins', {}, x), ' '])));
    } else if (c.kind === 'event') { if (f === 'start') out.push(el('div', {}, `${dayName(v)}, ${v.slice(11)} to ${c.fields.end.slice(11)}`)); }
    else if (f === 'due') out.push(el('div', {}, `Due ${inText(v)}`));
    else if (f === 'channel') out.push(el('div', {}, `To #${v}`));
    else if (c.op === 'create') out.push(el('div', {}, named(p, String(typeof v === 'object' ? JSON.stringify(v) : v))));
    else out.push(el('div', {}, was !== '' && was != null ? [el('del', {}, String(was)), ' '] : '', el('ins', {}, named(p, String(v)))));
  }
  return out;
}
const headline = (p, c) => {
  const f = c.after || c.before || {}, what = (c.before && c.before.title) || f.title || f.name || f.path || f.tool || (c.kind === 'comment' ? 'on “' + title(p, f.issue) + '”' : '');
  if (c.kind === 'thread') return [c.fields.inbox === false ? 'Archive ' : 'File ', el('b', {}, what)];
  return [`${VERB[c.op]} ${KIND[c.kind] || c.kind}`, what && ' ', what && el('b', {}, what)];
};
function title(p, ref) { const c = p.changes.find(x => x.ref === ref); if (c) return (c.before || c.after || {}).title || ref; const g = W && W.github && W.github.find(i => i.ref === ref); return g ? g.title : ref; }
const canEdit = c => c.op !== 'remove' && c.app !== 'files' && Object.entries(c.fields).some(([f, v]) => typeof v === 'string' && !['path', 'issue', 'tool', 'state', 'start', 'end', 'due', 'channel', 'team'].includes(f));
function editor(p, c) {
  const inputs = Object.entries(c.fields).filter(([f, v]) => typeof v === 'string' && !['path', 'issue', 'tool', 'state', 'start', 'end', 'due', 'channel', 'team'].includes(f)).map(([f, v]) => {
    const id = `e-${f}`, i = f === 'title' ? el('input', { id, type: 'text', 'data-name': f }) : el('textarea', { id, 'data-name': f }); i.value = v;
    return [el('label', { for: id }, cap(f)), i];
  });
  const form = el('form', { class: 'edit', onsubmit: e => { e.preventDefault(); const fields = {}; form.querySelectorAll('[data-name]').forEach(i => { if (i.value !== c.fields[i.dataset.name]) fields[i.dataset.name] = i.value; });
    if (!Object.keys(fields).length) { editing = null; return draw(); }
    act('edit', async () => { await api('edit', { id: p.id, n: c.n, fields }); editing = null; }); } },
  inputs, el('div', { style: 'display:flex;gap:12px' }, el('button', { class: 'btn small main' }, 'Save'), el('button', { class: 'btn small', type: 'button', onclick: () => { editing = null; draw(); } }, 'Cancel')));
  setTimeout(() => { const f = form.querySelector('input,textarea'); if (f) f.focus(); });
  return form;
}
function change(p, c, set) {
  const id = `${p.id}-${c.n}`, r = (p.results || []).find(x => x.n === c.n), stop = c.flags.some(f => f.stop), on = set.has(c.n), isEdit = editing === id, d = diff(p, c), long = d.reduce((n, x) => n + x.textContent.length, 0) > 130;
  return el('div', { class: 'row' + (on ? '' : ' off') },
    el('input', { type: 'checkbox', id, 'data-f': 'tick', checked: on, disabled: stop || !!busy, onchange: e => {
      const before = new Set(set);
      if (e.target.checked) needs(p.changes, [c.n]).forEach(n => { if (!made(p).has(n)) set.add(n); }); else needing(p.changes, c.n).forEach(n => set.delete(n));
      const also = Math.abs(set.size - before.size) - 1; if (also > 0) toast(e.target.checked ? `Also ticked ${words(also, 'change')} it depends on.` : `Also unticked ${words(also, 'change')} that depended on it.`);
      draw();
    } }),
    el('span', { class: 'app' }, c.title),
    el('div', { class: 'body' + (full.has(id) ? ' full' : '') }, el('label', { for: id, style: 'cursor:pointer' }, headline(p, c)), c.edited ? el('span', { class: 'good' }, ' Edited') : '',
      isEdit ? editor(p, c) : d.length ? el('div', { class: 'diff' }, d) : '', c.why && !isEdit && (p.changes[p.changes.indexOf(c) - 1] || {}).why !== c.why && !/^You (asked|told)/.test(c.why) ? el('div', { class: 'why' }, c.why) : '',
      c.flags.filter(f => f.kind !== 'many').map(f => el('div', { class: 'flag' }, f.text)), r && r.status !== 'done' ? el('div', { class: 'flag' }, r.error) : ''),
    el('div', { style: 'display:flex;gap:14px' }, long && !isEdit ? el('button', { class: 'act', type: 'button', onclick: () => { full.has(id) ? full.delete(id) : full.add(id); draw(); } }, full.has(id) ? 'Less' : 'More') : '',
      canEdit(c) && !isEdit ? el('button', { class: 'act', type: 'button', 'aria-label': `Edit wording: ${c.text}`, onclick: () => { editing = id; draw(); } }, 'Edit') : ''));
}
function lanes(r) {
  if (!r || !r.timelines.length) return '';
  return el('div', { class: 'race' }, r.timelines.map(t => el('div', { class: 'lane ' + (t.n === r.winner ? 'won' : t.status === 'worked' ? '' : 'lost') },
    el('h3', {}, t.n === r.winner ? 'Works, and changes least' : { worked: 'Works, but changes more', failed: 'Doesn’t work', refused: 'Refused' }[t.status]), el('code', {}, t.command), el('p', {}, t.note || ''))));
}
function card(p) {
  if (p.status === 'question') {
    const send = a => act('answer', () => api('answer', { id: p.id, answer: a }));
    const own = el('input', { type: 'text', 'aria-label': 'Your own answer', placeholder: 'Or say something else' });
    return el('article', { class: 'card' }, el('div', { class: 'ring open' }), el('div', { class: 'top' }, el('h2', {}, p.question.text), el('p', {}, `About: ${p.goal.split('\n')[0]}`)),
      el('form', { class: 'feet answer', onsubmit: e => { e.preventDefault(); if (own.value.trim()) send(own.value.trim()); } }, p.question.options.map(o => el('button', { class: 'btn', type: 'button', onclick: () => send(o) }, o)), own));
  }
  const set = pick(p), rest = left(p), n = [...set].filter(x => rest.some(c => c.n === x)).length, did = made(p).size, out = rest.length - n;
  const flagged = rest.filter(c => c.flags.some(f => !f.soft)).length, many = rest.some(c => c.flags.some(f => f.kind === 'many'));
  const text = did ? `Marley did ${word(did)} of these himself. The rest ${rest.length === 1 ? 'needs' : 'need'} you.` : p.said || `${cap(words(p.changes.length, 'change'))} across ${words(new Set(p.changes.map(c => c.app)).size, 'app')}. Nothing has happened yet.`;
  const go = () => act('commit', async () => {
    const d = await api('commit', { id: p.id, chosen: [...set].filter(x => rest.some(c => c.n === x)), seal: p.seal }), ok = d.results.filter(r => r.status === 'done' && r.by === 'you'), bad = d.results.filter(r => r.status !== 'done');
    fresh = new Set(ok.map(r => r.link)); open.set(p.id, true); picks.delete(p.id); look = () => $('done').scrollIntoView({ block: 'start' });
    if (bad.length) trouble(`${cap(words(ok.length, 'change'))} made. ${cap(words(bad.length, 'other'))} didn’t happen; the reasons are below.`);
    else toast(`${cap(words(ok.length, 'change'))} made.`, 'Undo', () => plan(ok.map(r => r.link)));
  });
  const recipe = p.recipe && !S.routines.some(r => r.recipe === p.recipe);
  return el('article', { class: 'card' }, el('div', { class: 'ring open' }), el('div', { class: 'top' }, el('h2', {}, p.goal), el('p', {}, text), many ? el('p', { class: 'flag' }, `That’s ${p.changes.length} changes at once, so have a look down the list first.`) : ''), lanes(p.race),
    el('div', { class: 'rows' }, rest.map(c => change(p, c, set))),
    el('div', { class: 'feet' }, el('button', { class: 'btn main', 'data-f': 'go', type: 'button', disabled: !n || !!busy || S.stopped, onclick: go }, busy === 'commit' ? 'Working' : n === rest.length && n > 1 ? `Do all ${n}` : n ? `Do ${n === 1 ? 'it' : `these ${n}`}` : 'Tick what you want'),
      el('button', { class: 'btn', 'data-f': 'no', type: 'button', disabled: !!busy, onclick: () => act('dismiss', async () => { await api('dismiss', { id: p.id }); toast(did ? 'The rest was dropped.' : 'Dropped. Nothing happened.'); }) }, 'Not now'),
      out ? el('p', {}, flagged ? `${cap(word(out))} left out for you to decide.` : `${cap(word(out))} left out.`) : '',
      recipe ? el('button', { class: 'act end', type: 'button', onclick: () => act('routine', async () => { await api('routines', { name: p.goal, recipe: p.recipe, when: { at: '08:00' } }); toast('Marley will rehearse this every morning at 8.'); }) }, 'Do this every morning') : ''));
}
function drawNeeds() {
  const rows = waiting().map(p => [p.id, [p, [...pick(p)], editing && editing.startsWith(p.id) ? editing : '', [...full].filter(f => f.startsWith(p.id)), busy, S.stopped, S.routines.length], () => card(p)]);
  for (const l of S.links.filter(l => l.status === 'unsure')) rows.push([l.id, l, () => el('article', { class: 'card' }, el('div', { class: 'ring open' }), el('div', { class: 'top' }, el('h2', {}, 'This may or may not have been sent'), el('p', {}, `${l.text}. Marley was interrupted while sending it and won’t risk sending it twice. Check ${l.app} to be sure.`)))]);
  for (const t of S.trust.filter(t => t.offer)) rows.push(['offer-' + t.key, [t.key, busy], () => el('article', { class: 'card' }, el('div', { class: 'ring open' }),
    el('div', { class: 'top' }, el('h2', {}, `Shall I just ${t.label.toLowerCase()} in ${t.title}?`), el('p', {}, 'You’ve agreed five times running and never taken one back. You can still undo any of them.')),
    el('div', { class: 'feet' }, el('button', { class: 'btn main', type: 'button', disabled: !!busy, onclick: () => act('trust', async () => { await api('trust', { key: t.key, mode: 'do' }); toast('He won’t ask about those any more.'); }) }, 'Yes, go ahead'), el('button', { class: 'btn', type: 'button', disabled: !!busy, onclick: () => act('trust', () => api('trust', { key: t.key, mode: 'later' })) }, 'Keep asking me')))]);
  keyed($('needs'), rows);
}

// ---- the chain
const cutStates = ['undone', 'rewound', 'failed'];
const canUndo = l => l.status === 'done' && l.undo !== 'permanent';
function runs() {
  const out = [];
  for (const l of S.links) { const g = out.find(r => r.id === l.run && l.run !== 'you') || (l.run === 'you' && out[out.length - 1] && out[out.length - 1].id === 'you' ? out[out.length - 1] : null); g ? g.links.push(l) : out.push({ id: l.run, links: [l] }); }
  return out.sort((a, b) => b.links[b.links.length - 1].seq - a.links[a.links.length - 1].seq);
}
function linkRow(l, falls, i) {
  const m = /^(Create|Change|Remove|Edit|Delete) (?:the )?(\S+) ?(.*)$/s.exec(l.text), app = (S.apps.find(a => a.name === l.app) || { title: l.app }).title;
  const what = l.text.replace(app + ' ', '').replace(/^Create /, 'New '), gone = cutStates.includes(l.status), permanent = l.undo === 'permanent' && l.status === 'done';
  const kept = l.kept && Object.keys(l.kept).length ? `Kept someone else’s change to the ${Object.keys(l.kept).join(' and ')}` : '';
  const text = l.url ? el('a', { href: l.url, target: '_blank', rel: 'noreferrer', style: 'color:inherit' }, what) : what;
  return el('div', { class: 'link' + (gone ? ' gone' : '') + (falls ? ' falls' : '') + (fresh.has(l.id) ? ' fresh' : ''), style: `--i:${i}` }, el('div', { class: 'ring' + (falls ? ' fall' : gone ? ' cut' : permanent ? ' fixed' : '') }),
    el('span', { class: 'app' }, app), el('div', { class: 'body' }, el('b', { style: gone ? '' : 'font-weight:400' }, m ? text : l.text), kept ? el('div', { class: 'good' }, kept) : '', l.reason && l.status === 'undone' && S.regrets.some(r => r.link === l.id) ? el('div', { style: 'color:var(--soft)' }, `Because: ${l.reason}`) : '', l.error ? el('div', { class: 'flag' }, l.error) : ''),
    el('div', { class: 'side' }, canUndo(l) ? el('button', { class: 'act', 'data-f': l.id, type: 'button', disabled: !!busy, 'aria-label': 'Undo: ' + l.text, onclick: () => plan([l.id]) }, 'Undo') : el('span', { class: 'state' }, permanent ? 'Permanent' : { undone: 'Undone', rewound: 'Rewound', failed: 'Failed', unsure: 'Unsure', undoing: 'Undoing', intended: 'Started' }[l.status])));
}
function runBlock(g, first) {
  const all = g.links, isOpen = open.has(g.id + all[0].id) ? open.get(g.id + all[0].id) : open.get(g.id) || first || all.length === 1 || (undoing && undoing.plan.links.some(x => all.some(l => l.id === x.id)));
  const falls = new Set(undoing ? undoing.plan.links.map(l => l.id) : []), liveOnes = all.filter(canUndo), last = all[all.length - 1];
  const later = S.links.filter(l => l.seq >= all[0].seq && canUndo(l)), who = g.id === 'you' ? 'You' : all.every(l => l.by === 'marley') ? 'Marley, on his own' : all.some(l => l.by === 'marley') ? 'You and Marley' : 'You agreed';
  const undone = all.filter(l => l.status === 'undone').length;
  return el('div', { class: 'run' }, el('div', { class: 'runhead' }, el('h3', {}, all[0].goal || 'Untitled'), el('span', { class: 'who' }, `${who}, ${ago(last.at)}`),
    el('div', { class: 'acts' }, liveOnes.length > 1 ? el('button', { class: 'act', 'data-f': 'all', type: 'button', disabled: !!busy, onclick: () => plan(liveOnes.map(l => l.id)) }, 'Undo all') : '',
      later.length > liveOnes.length && liveOnes.length ? el('button', { class: 'act', 'data-f': 'back', type: 'button', disabled: !!busy, onclick: () => plan(later.map(l => l.id), `Put everything back to before “${all[0].goal}”?`) }, 'Go back to before this') : '')),
  isOpen ? all.map((l, i) => [linkRow(l, falls.has(l.id), i), undoing && undoing.at === l.id ? undoing.box : '']) : el('button', { class: 'fold', type: 'button', 'aria-expanded': 'false', onclick: () => { open.set(g.id + all[0].id, true); draw(); } }, el('div', { class: 'ring' }), `${cap(words(all.length, 'change'))}${undone ? `, ${word(undone)} undone` : ''}. `, el('span', { class: 'act' }, 'Show them')));
}
function drawChain() {
  const g = runs();
  $('doneNote').textContent = g.length ? 'Undo any of it. Only what depends on it comes with it.' : '';
  if (!g.length) return keyed($('chain'), [['none', 0, () => el('p', { class: 'none' }, 'Nothing yet. Each thing he does becomes a link here that you can undo.')]]);
  keyed($('chain'), g.slice(0, 40).map((r, i) => [r.id + r.links[0].id, [r.links, i === 0, open.get(r.id), open.get(r.id + r.links[0].id), undoing && undoing.plan, busy, ago(r.links[r.links.length - 1].at), r.links.some(l => fresh.has(l.id)), S.links.filter(canUndo).length > r.links.length], () => runBlock(r, i === 0)]));
}
async function plan(ids, heading) {
  try {
    const p = await api('undo/plan', { ids }); if (!p.links.length) return toast('That’s already undone.');
    const more = p.links.filter(l => !l.asked).length, n = p.links.length - p.permanent.length, why = el('input', { type: 'text', id: 'why', autocomplete: 'off', placeholder: 'He’ll bring it up next time' });
    const go = force => act('undo', async () => {
      const d = (await api('undo', { ids, reason: why.value.trim(), force })).results, ok = d.filter(x => x.status === 'undone'), stuck = d.filter(x => x.status === 'conflict'), bad = d.filter(x => x.status === 'failed'), kept = ok.some(x => x.kept && Object.keys(x.kept).length), slipped = d.find(x => x.slipped);
      undoing = null; fresh = new Set();
      if (bad.length) trouble(`${cap(words(bad.length, 'change'))} couldn’t be undone: ${bad[0].note}`);
      else if (stuck.length) { trouble(''); toast(`${ok.length ? cap(words(ok.length, 'change')) + ' undone. ' : ''}Someone else has changed “${stuck[0].text.replace(/^.*?: /, '')}” since, so it was left alone.`, 'Undo it anyway', () => act('undo', async () => { await api('undo', { ids: stuck.map(x => x.id), force: true }); toast('Undone.'); })); }
      else toast(`${cap(words(ok.length, 'change'))} undone.${kept ? ' Other people’s edits are still there.' : ''}${slipped ? ' He’ll ask about those from now on.' : ''}`);
    });
    const box = el('form', { class: 'confirm', onsubmit: e => { e.preventDefault(); go(false); } }, el('h3', {}, heading || (more ? `${cap(words(more, 'other change'))} ${more === 1 ? 'depends' : 'depend'} on this, and will go too.` : ids.length > 1 ? `Undo these ${ids.length}?` : 'Nothing else depends on this.')),
      heading ? el('p', { style: 'margin-top:4px;color:var(--soft)' }, `That undoes ${words(n, 'change')}. Edits other people have made stay.`) : '',
      p.permanent.length ? el('p', { class: 'flag' }, `${cap(words(p.permanent.length, 'message'))} already sent will stay sent.`) : '', el('label', { for: 'why' }, 'Why? You can skip this.'), why,
      el('div', { class: 'btns' }, el('button', { class: 'btn main', disabled: !n }, `Undo ${n === 1 ? 'it' : `all ${n}`}`), el('button', { class: 'btn', type: 'button', onclick: () => { undoing = null; draw(); } }, 'Leave it')));
    const at = ids[ids.length - 1], shown = S.links.some(l => l.id === at);
    $('toast').hidden = true;
    undoing = { at: shown ? at : S.links[S.links.length - 1].id, plan: p, box };
    const g = runs().find(r => r.links.some(l => l.id === undoing.at)); if (g) open.set(g.id + g.links[0].id, true);
    draw(); why.focus({ preventScroll: true }); box.scrollIntoView({ block: 'nearest' });
  } catch (e) { trouble(e.message); }
}
const undoLast = () => { const g = runs().find(r => r.links.some(canUndo)); g ? plan(g.links.filter(canUndo).map(l => l.id)) : toast('There’s nothing to undo.'); };

const events = () => [...S.desk.event, ...(W && W.calendar || [])];

// ---- the margin
function drawDay() {
  const t = dayOf(now()), rows = [];
  for (const e of events()) if (e.end >= `${t} ${now().toTimeString().slice(0, 5)}`) rows.push({ k: e.ref, when: e.start, sig: e, make: () => el('li', {}, el('span', {}, e.title, el('small', {}, `${dayName(e.start)}, ${e.start.slice(11)} to ${e.end.slice(11)}`))) });
  for (const x of S.desk.task) if (!x.done) rows.push({ k: x.ref, when: x.due ? `${x.due} 23:59` : '9999', sig: [x, busy], make: () => el('li', { class: 'tick' }, el('button', { class: 'box', type: 'button', disabled: !!busy, 'aria-label': `Done: ${x.title}`, onclick: () => act('tick', async () => { const r = await api('do', { op: 'update', target: x.ref, fields: { done: true } }); toast('Ticked off.', 'Undo', () => act('undo', () => api('undo', { ids: [r.link] }))); }) }), el('span', {}, x.title, el('small', {}, x.due ? (dayName(x.due) === 'Overdue' ? el('span', { class: 'flag' }, 'Overdue') : `Due ${inText(x.due)}${/^At \d/.test(x.notes) ? ` a${x.notes.slice(1)}` : ''}`) : 'Whenever'))) });
  for (const p of S.desk.person || []) {
    const [m, d] = (p.birthday || '').split('-').slice(-2).map(Number); if (!d) continue;
    let y = now().getFullYear(); const on = () => `${y}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`; if (on() < t) y++;
    const born = p.birthday.length > 7 && +p.birthday.slice(0, 4);
    if ((new Date(on()) - new Date(t)) / 864e5 <= 30) rows.push({ k: p.ref, when: on(), sig: p, make: () => el('li', {}, el('span', {}, `${p.name}’s birthday${born ? `, ${y - born}` : ''}`, el('small', {}, dayName(on())))) });
  }
  for (const r of S.routines) rows.push({ k: r.id, when: r.next ? r.next.replace('T', ' ') : '9998', sig: r, make: () => el('li', {}, el('span', {}, r.name, el('small', {}, r.trouble ? el('span', { class: 'flag' }, r.trouble) : r.next ? `Marley, ${inText(r.next)} at ${r.next.slice(11, 16)}` : `Marley, when there’s a new ${r.when.new.kind}`)), el('button', { class: 'act', type: 'button', 'aria-label': `Remove ${r.name}`, onclick: () => act('routine', () => api('routines/drop', { id: r.id })) }, 'Remove')) });
  rows.sort((a, b) => a.when < b.when ? -1 : 1);
  if ('Notification' in window && Notification.permission === 'default' && S.desk.task.some(x => !x.done && /^At \d/.test(x.notes || ''))) rows.unshift({ k: 'bell', when: '', sig: 1, make: () => el('li', {}, el('span', {}, 'Want a nudge at the right time?', el('small', {}, 'Works while this page is open')), el('button', { class: 'act', type: 'button', onclick: async () => { await Notification.requestPermission(); draw(); } }, 'Turn on')) });
  $('toPhone').hidden = !rows.some(r => r.when < '9998' && r.when !== '' && !S.routines.some(x => x.id === r.k)) || S.practice;
  keyed($('coming'), rows.length ? rows.slice(0, 9).map(r => [r.k, [r.sig, t], r.make]) : [['none', 0, () => el('li', { class: 'none' }, 'Nothing yet. Try “remind me to…” at the top.')]]);
}
function drawShop() {
  const items = S.desk.item.filter(i => !i.got), bills = S.desk.bill.filter(b => !b.paid).sort((a, b) => (a.due || '9') < (b.due || '9') ? -1 : 1), month = { week: 4.35, month: 1, quarter: 1 / 3, year: 1 / 12 };
  const tick = (ref, label, fields, text) => el('button', { class: 'box', type: 'button', disabled: !!busy, 'aria-label': label, onclick: () => act('tick', async () => { const r = await api('do', { op: 'update', target: ref, fields }); toast(text, 'Undo', () => act('undo', () => api('undo', { ids: [r.link] }))); }) });
  keyed($('items'), items.length ? items.map(i => [i.ref, [i, busy], () => el('li', { class: 'tick' }, tick(i.ref, `Got: ${i.title}`, { got: true }, `Got ${i.title.toLowerCase()}.`), el('span', {}, i.title, i.for ? el('small', {}, i.for) : ''))]) : [['none', 0, () => el('li', { class: 'none' }, 'Nothing on the list. Say “buy milk” at the top.')]]);
  const rows = bills.map(b => [b.ref, [b, busy, dayOf(now())], () => el('li', { class: 'tick' }, tick(b.ref, `Paid: ${b.title}`, { paid: true }, `Marked ${b.title} as paid.`), el('span', {}, b.title, el('small', {}, b.due ? (dayName(b.due) === 'Overdue' ? el('span', { class: 'flag' }, 'Overdue') : `Due ${inText(b.due)}`) : 'No date', b.every ? `, every ${b.every}` : '')), el('span', {}, cash(b)))]);
  const regular = bills.filter(b => b.every), sum = regular.reduce((n, b) => n + b.amount * month[b.every], 0);
  if (regular.length > 1) rows.push(['sum', sum, () => el('li', {}, el('span', {}, 'Regular payments'), el('span', {}, `about ${cash({ currency: regular[0].currency, amount: Math.round(sum) }).replace(/\.00$/, '')} a month`))]);
  keyed($('bills'), rows.length ? rows : [['none', 0, () => el('li', { class: 'none' }, 'None noted. Give him a bank statement and he’ll find the regular ones.')]]);
  $('plugs').hidden = S.home;
  keyed($('connections'), S.connections.map(c => [c.name, c, () => el('li', {}, el('span', {}, c.name, el('small', {}, c.on ? c.gives : `Would let him: ${c.gives.charAt(0).toLowerCase() + c.gives.slice(1)}`)), el('span', { class: c.on ? 'good' : 'none', style: 'padding:0' }, c.on ? c.note || 'On' : c.setup ? el('a', { class: 'act', href: c.setup, target: '_blank', rel: 'noreferrer', 'aria-label': `Set up ${c.name}` }, 'Set up') : 'Not yet'))]));
}
function drawTrust() {
  const known = S.trust.filter(t => t.app !== 'files' || t.kept || t.undone), used = known.filter(t => allTrust || t.mode === 'do' || t.kept || t.undone), rows = []; let app = '';
  for (const t of used) {
    if (t.app !== app) { app = t.app; rows.push(['h-' + app, t.title, () => el('div', { class: 'may' }, el('h3', {}, t.title))]); }
    rows.push([t.key, [t, busy], () => el('div', { class: 'may' }, el('span', {}, t.label, el('small', {}, t.kept || t.undone ? `${t.kept} kept${t.undone ? `, ${t.undone} undone` : ''}` : 'Not used yet')),
      t.undo === 'clean' ? el('div', { class: 'seg', role: 'group', 'aria-label': t.label + ' in ' + t.title }, [['ask', 'Ask'], ['do', 'Do it']].map(([m, l]) => el('button', { type: 'button', 'data-f': m, 'aria-pressed': String(t.mode === m), disabled: !!busy, onclick: () => act('trust', () => api('trust', { key: t.key, mode: m })) }, l))) : el('small', {}, 'Always asks'))]);
  }
  rows.push(['more', [allTrust, known.length], () => el('button', { class: 'act', style: 'margin-top:8px', type: 'button', onclick: () => { allTrust = !allTrust; draw(); } }, allTrust ? 'Show only what he’s used' : `Show all ${known.length}`)]);
  keyed($('trustRows'), rows);
}
function drawLessons() {
  const rows = [...S.rules.map(r => [r.id, r, () => lesson(`Never: ${r.match}`, 'Your rule', () => api('rules/drop', { id: r.id }))]),
    ...S.regrets.slice().reverse().slice(0, 5).map(r => [r.id, r, () => lesson(r.text.replace(/^Create /, 'New ').replace(/^Change /, 'Edit '), r.reason ? `You undid it: ${r.reason}` : 'You undid it', () => api('regrets/drop', { id: r.id }))])];
  keyed($('lessons'), rows.length ? rows : [['none', 0, () => el('li', { class: 'none' }, 'Nothing yet. He learns from what you undo.')]]);
}
const lesson = (t, s, go) => el('li', {}, el('span', {}, t, el('small', {}, s)), el('button', { class: 'act', type: 'button', 'aria-label': 'Forget: ' + t, onclick: () => act('forget', go) }, 'Forget'));
function drawFoot() {
  const c = S.pinecone;
  keyed($('foot'), [['a', [c, S.head, S.model, S.practice, S.apps.length], () => el('div', {}, S.practice ? 'These are pretend emails and events, made just for you. The code reading them is the real thing. ' : '',
    !c.connected ? 'This history lives only on his computer for now.' : c.trouble ? `Pinecone: ${c.trouble}` : c.online ? (c.copied >= S.head[0] ? S.home ? 'Your home is backed up. If this computer is lost, your private link brings it back.' : 'His history is backed up to Pinecone, so he keeps it even if his whole machine is rolled back.' : 'Backing up his history to Pinecone.') : 'Connecting to Pinecone.')],
    ['b', S.head[0], () => el('button', { class: 'act', type: 'button', onclick: () => act('verify', async () => { const r = await api('verify', {}); toast(`Checked ${r.events} entries. None has been altered.`); }) }, 'Check the history hasn’t been altered')]]);
}
const app0 = (a, r) => a !== 'desk' || r.kind === 'note';
function drawApps() {
  if (!W) return;
  const names = { calendar: 'Calendar', mail: 'Inbox', letterbox: 'Letterbox', github: 'GitHub', linear: 'Linear', discord: 'Discord', desk: 'Notes' }, next = new Map(), rows = [];
  $('meddle').hidden = !S.practice; $('appsHead').textContent = S.apps.some(a => a.name !== 'desk' && a.name !== 'files') ? 'Your apps right now' : 'Your notes'; $('apps').hidden = !Object.keys(W).some(a => names[a] && W[a].some(r => app0(a, r)));
  for (const [app, list] of Object.entries(W)) {
    if (!names[app]) continue;
    const items = list.filter(r => app !== 'desk' || r.kind === 'note').map(r => {
      const sig = JSON.stringify(r), isNew = seenWorld && seenWorld.get(r.ref) !== sig; next.set(r.ref, sig);
      const extra = app === 'github' ? [r.labels.join(', '), r.comments ? count(r.comments, 'comment') : ''].filter(Boolean).join('; ') : app === 'linear' ? r.state : r.kind === 'event' ? `${dayName(r.start)}, ${r.start.slice(11)}${r.place ? `. ${r.place}` : ''}` : app === 'mail' || app === 'letterbox' ? r.from.replace(/<.*?>/, '') : r.kind === 'note' ? (r.text || '').split('\n')[0].slice(0, 60) : `#${r.channel}`;
      return el('li', { class: isNew ? 'new' : '' }, r.title || r.text, extra ? el('small', {}, extra) : '');
    });
    rows.push([app, list, () => el('div', {}, Object.keys(W).filter(a => names[a]).length > 1 ? el('h3', {}, names[app]) : '', el('ul', {}, items.length ? items : el('li', { class: 'none' }, 'Empty')))]);
  }
  keyed($('now'), rows); seenWorld = next;
}

// ---- the brief
function drawBrief() {
  const h = now().getHours(), hello = h < 5 ? 'Still up?' : h < 12 ? 'Good morning.' : h < 18 ? 'Good afternoon.' : 'Good evening.', parts = [(S.you.name ? hello.replace(/[.?]$/, `, ${S.you.name}$&`) : hello) + ' '], go = (text, id) => el('button', { type: 'button', onclick: () => { const t = $(id); t.scrollIntoView(); } }, text);
  const n = $('needs').children.length, t = dayOf(now()), clock = `${t} ${now().toTimeString().slice(0, 5)}`;
  if (S.stopped) parts.push('Marley is stopped, and nothing will happen until you start him again.');
  else {
    const alone = S.links.filter(l => l.by === 'marley' && l.status === 'done' && l.at > Math.max(since, now() / 1000 - 86400)).length;
    if (alone) parts.push('Marley has ', go(`done ${words(alone, 'thing')} on his own`, 'done'), n ? ', and ' : '. ');
    if (n) parts.push(go(`${alone ? word(n) : cap(word(n))} ${n === 1 ? 'thing needs' : 'things need'} you`, 'needs'), '. '); else parts.push(anew && !S.links.some(l => !told0(l)) ? 'This is your home. ' : alone ? 'Nothing needs you. ' : 'Nothing needs you right now. ');
    const e = events().filter(x => x.start >= clock).sort((a, b) => a.start < b.start ? -1 : 1)[0], due = S.desk.task.filter(x => !x.done && x.due && x.due <= t).length;
    if (e) parts.push(go(e.title, 'day'), ` is ${dayName(e.start) === 'Today' ? 'at' : dayName(e.start).toLowerCase() === 'tomorrow' ? 'tomorrow at' : `on ${dayName(e.start)} at`} ${e.start.slice(11)}`, due ? `, with ${words(due, 'task')} due today.` : '.');
    else if (due) parts.push(go(`${cap(words(due, 'task'))} ${due === 1 ? 'is' : 'are'} due today`, 'day'), '.');
  }
  const sig = parts.map(p => p.textContent || p).join('');
  if ($('line')._sig !== sig) { $('line')._sig = sig; $('line').replaceChildren(...parts); }
  $('practice').hidden = !S.practice;
  document.title = (n && !S.stopped ? `(${n}) ` : '') + 'Marley';
}
function draw() {
  if (!S) return;
  if (wants()) return void drawStart();
  drawNeeds(); drawChain(); drawDay(); drawShop(); drawTrust(); drawLessons(); drawFoot(); drawApps(); drawStart(); drawPapers(); drawBrief();
  document.body.classList.toggle('stopped', !!S.stopped);
  $('stop').textContent = S.stopped ? 'Start' : 'Stop'; $('stop').setAttribute('aria-label', S.stopped ? 'Start Marley again' : 'Stop Marley from doing anything');
  $('q').placeholder = S.model ? 'Ask for something, or find anything' : 'Remind me to…, buy milk, or ask “when is the dentist?”';
}
let turn = 0;
async function refresh() {
  const mine = ++turn;
  try { const [s, w] = await Promise.all([api('state'), api('world')]); if (mine !== turn) return; S = s; W = w; if (lost) { lost = false; trouble(''); } draw(); }
  catch (e) { if (mine === turn) { lost = true; if (S && !wants()) trouble(e.message); else if (!S) { $('first').replaceChildren(el('main', { class: 'first' }, el('div', { class: 'mark' }, 'Marley'), el('p', { class: 'big', role: 'alert' }, e.message))); setTimeout(refresh, 3000); } } }
}
let lost = false;

// ---- giving him things
function read(file) { return new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result.slice(r.result.indexOf(',') + 1)); r.onerror = () => no(Error('That file couldn’t be opened.')); r.readAsDataURL(file); }); }
async function shrink(file) {
  // Phone photos are far bigger than reading a letter needs.
  if (!/^image\//.test(file.type) || file.size < 1.5e6) return [await read(file), file.type];
  try {
    const b = await createImageBitmap(file), k = Math.min(1, 2200 / Math.max(b.width, b.height)), c = el('canvas', { width: Math.round(b.width * k), height: Math.round(b.height * k) });
    c.getContext('2d').drawImage(b, 0, 0, c.width, c.height);
    return [c.toDataURL('image/jpeg', .85).split(',')[1], 'image/jpeg'];
  } catch { return [await read(file), file.type]; }
}
const landed = p => { if (p.status === 'empty') return trouble(p.said || 'There was nothing for you to do in that.'); if (p.status === 'done') { fresh = new Set(p.results.map(r => r.link)); return toast(p.said || 'Done.', 'Undo', () => plan(p.results.map(r => r.link))); } bring(p.id); };
async function giveFiles(files) {
  const list = [...files].slice(0, 6), eyes = f => Reader.can(f) && !(S.model && S.sees), look = list.find(eyes);
  if (look && !S.readers) return trouble('I can’t read photos or PDFs yet. Paste the words in instead, and I’ll read those.');
  if (look) return check(look, list.length > 1 ? 'I’ll take these one at a time.' : '');
  act('give', async () => { for (const f of list) { toast(`Reading ${f.name}`); if (f.size > 2e7) throw Error(`${f.name} is too big. Try a photo of just the page you need.`); const [data, kind] = await shrink(f); landed(await api('give', { name: f.name, data, kind })); } $('toast').hidden = $('toast').textContent.startsWith('Reading'); });
}
const giveText = (text, name) => act('give', async () => landed(await api('give', { name: name || 'Pasted', text })));
$('give').onclick = () => hand();
wireHand();
$('toPhone').onclick = () => act('phone', async () => { const r = await api('calendar', {}); if (!r.count) return toast('There’s nothing coming up to add.'); save(new Blob([r.text], { type: 'text/calendar' }), 'marley.ics'); toast(`${cap(words(r.count, 'thing'))} saved as a calendar file. Open it on your phone or computer to add ${r.count === 1 ? 'it' : 'them'}, with reminders.`); });
$('file').onchange = () => { if ($('file').files.length) giveFiles($('file').files); $('file').value = ''; };
let depth = 0;
const carries = e => e.dataTransfer && [...e.dataTransfer.types].includes('Files');
addEventListener('dragenter', e => { if (carries(e)) { depth++; $('drop').hidden = false; } });
addEventListener('dragleave', e => { if (carries(e) && --depth <= 0) { depth = 0; $('drop').hidden = true; } });
addEventListener('dragover', e => { if (carries(e)) e.preventDefault(); });
addEventListener('drop', e => { if (carries(e)) { e.preventDefault(); depth = 0; $('drop').hidden = true; giveFiles(e.dataTransfer.files); } });
addEventListener('paste', e => {
  const el = document.activeElement, box = /INPUT|TEXTAREA/.test(el.tagName) && el.type !== 'checkbox', files = [...e.clipboardData.files], text = e.clipboardData.getData('text');
  if (files.length) { e.preventDefault(); return giveFiles(files); }
  // A whole letter pasted into the box, or onto the page, is something to read.
  if ((!box || el.id === 'q') && (text.length > 160 || text.trim().includes('\n'))) { e.preventDefault(); $('q').blur(); giveText(text); }
});

// ---- reminders, while this page is open
const told = new Set();
function remind() {
  if (!S || !('Notification' in window) || Notification.permission !== 'granted') return;
  const t = dayOf(now()), clock = now().toTimeString().slice(0, 5);
  for (const x of S.desk.task) { const m = /^At (\d\d:\d\d)/.exec(x.notes || ''); if (!x.done && m && x.due === t && m[1] <= clock && m[1] >= `${String(Math.max(0, now().getHours() - 1)).padStart(2, '0')}:00` && !told.has(x.ref)) { told.add(x.ref); new Notification(x.title, { body: 'You asked Marley to remind you.', tag: x.ref }); } }
}
setInterval(remind, 20000);

// ---- one input for everything
let options = [], at = 0;
function build() {
  const q = $('q').value.trim(), low = q.toLowerCase(), hit = t => low.split(/\s+/).every(w => t.toLowerCase().includes(w)), out = [], add = (group, label, note, run) => out.push({ group, label, note, run });
  if (q && asking(q)) add('', `Look it up: ${q}`, 'In your papers, dates and lists', () => find(q));
  if (q) add('', `Ask Marley: ${q}`, '', () => ask({ goal: q }));
  const jobs = [...S.recipes.map(r => [r.name, r.say, () => ask({ recipe: r.id })]), ...(S.example ? [] : [])];
  jobs.filter(j => !q || hit(`${j[0]} ${j[1]}`)).forEach(j => add('Ready to go', ...j));
  const acts = [['Undo the last thing', `${mac ? '⌘' : 'Ctrl '}Z`, undoLast], [S.stopped ? 'Start Marley' : 'Stop Marley', 'Lasts until you change it', toggle]];
  const today = S.links.filter(l => canUndo(l) && dayOf(new Date(l.at * 1000)) === dayOf(now()));
  if (today.length) acts.push(['Put everything back to this morning', `Undoes ${words(today.length, 'change')}`, () => plan(today.map(l => l.id), 'Put everything back to this morning?')]);
  acts.filter(a => !q || hit(a[0])).forEach(a => add('Marley', ...a));
  if (!q) { ['Remind me to ring Mum tomorrow at 6pm', 'Buy eggs, bread and bin bags', 'Dentist on 9 March at 3pm', 'Leo’s birthday is 4 May 2018', 'Note: we’re vegetarian', ...(S.papers.length ? ['What do I need to bring?'] : [])].forEach(t => add('You could say', t, '', () => { $('q').value = t; build(); show(true); $('q').focus(); return true; })); return out; }
  S.links.slice().reverse().filter(l => hit(l.text)).slice(0, 5).forEach(l => add('He did', l.text, l.status === 'done' ? ago(l.at) : 'Undone', () => { const g = runs().find(r => r.links.includes(l)); open.set(g.id + g.links[0].id, true); draw(); const b = document.querySelector(`[data-f="${l.id}"]`); (b || $('done')).scrollIntoView({ block: 'center' }); if (b) b.focus({ preventScroll: true }); }));
  if (W) for (const [app, list] of Object.entries(W)) if (Array.isArray(list)) list.filter(r => hit(`${r.title || ''} ${r.text || ''} ${(r.labels || []).join(' ')}`)).slice(0, 5).forEach(r => add('In your apps', r.title || r.text, (S.apps.find(a => a.name === app) || {}).title + (app === 'github' ? ` #${r.ref.split('/').pop()}` : ''), () => { $(app === 'desk' ? 'day' : 'apps').scrollIntoView(); }));
  return out;
}
function show(on) {
  const m = $('menu'); m.hidden = !on; $('q').setAttribute('aria-expanded', String(on));
  if (!on || !S) { $('q').removeAttribute('aria-activedescendant'); return; }
  options = build(); at = Math.min(at, options.length - 1); if (at < 0) at = 0;
  let group = ''; const kids = [];
  options.forEach((o, i) => { if (o.group !== group) { group = o.group; kids.push(el('div', { class: 'group', role: 'presentation' }, group)); }
    kids.push(el('div', { class: 'opt', role: 'option', id: 'o' + i, 'aria-selected': String(i === at), onpointerdown: e => { e.preventDefault(); choose(i); }, onpointermove: () => { if (at !== i) { at = i; mark(); } } }, el('span', {}, o.label), o.note ? el('small', {}, o.note) : '')); });
  m.replaceChildren(...kids); mark();
}
function mark() { document.querySelectorAll('.opt').forEach((o, i) => o.setAttribute('aria-selected', String(i === at))); const o = $('o' + at); if (o) { $('q').setAttribute('aria-activedescendant', o.id); o.scrollIntoView({ block: 'nearest' }); } }
function choose(i) { const o = options[i]; if (!o) return; if (o.run() === true) return; $('q').value = ''; $('q').blur(); show(false); }
const toggle = () => act('stop', async () => { const was = S.stopped; await api(was ? 'go' : 'stop', {}); toast(was ? 'Marley is running again.' : 'Stopped. Anything half-done was finished first; nothing new will start.'); });
$('q').onfocus = () => { at = 0; show(true); };
$('q').onblur = () => show(false);
$('q').oninput = () => { at = 0; show(true); };
$('q').onkeydown = e => {
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); if ($('menu').hidden) return show(true); at = (at + (e.key === 'ArrowDown' ? 1 : -1) + options.length) % options.length; mark(); }
  else if (e.key === 'Escape') { e.preventDefault(); if ($('q').value) { $('q').value = ''; show(true); } else $('q').blur(); }
};
$('ask').onsubmit = e => { e.preventDefault(); if (S && !$('menu').hidden) choose(at); };
$('stop').onclick = toggle;
$('ruleForm').onsubmit = e => { e.preventDefault(); const t = $('rule').value.trim(); if (t) act('rule', async () => { await api('rules', { match: t, say: `never touch “${t}”`, stop: true }); $('rule').value = ''; }); };
$('meddle').onclick = () => act('meddle', async () => { const r = await api('meddle', {}); toast(`Your partner just added a meeting place to “${r.title}”. Marley won’t undo that one without checking with you.`); });
addEventListener('keydown', e => {
  const typing = /INPUT|TEXTAREA/.test(document.activeElement.tagName) && document.activeElement.type !== 'checkbox', cmd = mac ? e.metaKey : e.ctrlKey;
  if (cmd && e.key.toLowerCase() === 'k') { e.preventDefault(); $('q').focus(); $('q').select(); }
  else if (cmd && e.key === 'Enter' && !typing) { const b = $('needs').querySelector('.btn.main:not(:disabled)'); if (b) { e.preventDefault(); b.click(); } }
  else if (cmd && !e.shiftKey && e.key.toLowerCase() === 'z' && !typing) { e.preventDefault(); undoLast(); }
  else if (e.key === 'Escape' && (undoing || editing)) { undoing = editing = null; draw(); }
});
$('hint').textContent = mac ? '⌘K' : 'Ctrl K';
$('leave').onclick = e => { e.preventDefault(); location.hash = ''; };
if (invited && invited[1] !== me) arrival(invited[1]); else { if (invited) history.replaceState(null, '', location.pathname); refresh(); }
if (!(invited && invited[1] !== me))
setInterval(() => { if (!busy && !undoing && !editing && !document.hidden) refresh(); }, 4000);
document.addEventListener('visibilitychange', () => { if (!document.hidden && !busy && S) refresh(); });
