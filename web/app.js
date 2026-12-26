'use strict';
const $ = id => document.getElementById(id);
function el(tag, props, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (k === 'class') e.className = v; else if (k.startsWith('on')) e[k] = v; else if (v === true) e.setAttribute(k, ''); else if (v !== false && v != null) e.setAttribute(k, v);
  }
  e.append(...kids.flat().filter(k => k != null && k !== false));
  return e;
}
const count = (n, one, many) => `${n} ${n === 1 ? one : many || one + 's'}`;
const keep = { get(k) { try { return sessionStorage.getItem(k) || localStorage.getItem(k); } catch { return null; } }, set(k, v, long) { try { (long ? localStorage : sessionStorage).setItem(k, v); } catch { /* private mode */ } } };

if (location.hash.startsWith('#key=')) { keep.set('key', location.hash.slice(5), true); history.replaceState(null, '', location.pathname); }
const mem = {};
function visitor() {
  mem.v = mem.v || keep.get('visitor') || [...crypto.getRandomValues(new Uint8Array(16))].map(b => b.toString(16).padStart(2, '0')).join('');
  keep.set('visitor', mem.v);
  return mem.v;
}
async function api(path, body) {
  const r = await fetch('/api/' + path, { method: body ? 'POST' : 'GET', body: body && JSON.stringify(body),
    headers: { 'Content-Type': 'application/json', 'X-Marley-Key': keep.get('key') || '', 'X-Marley-Visitor': visitor() } })
    .catch(() => { throw Error('Marley isn’t answering. He may be restarting.'); });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw Error(d.error || 'That didn’t work.');
  return d;
}
let S = null, W = null, current = null, chosen = new Set(), asking = null, busy = false, seen = null, tried = false;

function say(text, bad) { $('say').textContent = text || ''; $('say').className = 'say' + (bad ? ' bad' : ''); }
async function act(text, fn) {
  if (busy) return;
  busy = true; say(text); draw();
  try { await fn(); } catch (e) { say(e.message, true); }
  busy = false; await refresh(true);
}

// ---- rehearsal
function needs(changes, start) {
  const out = new Set(), todo = [...start];
  while (todo.length) { const n = todo.pop(); if (!out.has(n)) { out.add(n); todo.push(...changes[n].needs); } }
  return out;
}
function needing(changes, n) {
  const out = new Set([n]);
  for (const c of changes) if (c.needs.some(m => out.has(m))) out.add(c.n);
  return out;
}
function show(p) {
  current = p;
  // Anything flagged starts unticked, and so does whatever depends on it.
  chosen = new Set(p.changes.map(c => c.n));
  p.changes.filter(c => c.flags.length).forEach(c => needing(p.changes, c.n).forEach(n => chosen.delete(n)));
  draw();
}
async function rehearse(body, label) {
  await act(`Rehearsing: ${label}`, async () => {
    const p = await api('propose', body);
    show(p);
    say(p.changes.length ? 'Nothing has happened yet. This is only a rehearsal.' : 'Nothing to change.');
  });
  $('proposal').scrollIntoView({ block: 'nearest' });
}
const short = v => { let s = typeof v === 'string' ? v : JSON.stringify(v);
  if (current) for (const c of current.changes) if (c.ref.includes('~')) s = s.split(c.ref).join(`“${c.fields.title || c.fields.path || 'the new one'}”`); return s.length > 180 ? s.slice(0, 180) + '…' : s; };
function diff(c) {
  if (c.op === 'remove') return null;
  const rows = [];
  for (const [f, v] of Object.entries(c.fields)) {
    if (c.app === 'files' && f !== 'content') continue;
    const old = c.before && c.before[f];
    if (c.op === 'create' && (['title', 'path', 'mode', 'channel', 'issue'].includes(f) || v === '' || v == null)) continue;
    if (Array.isArray(v)) {
      const add = v.filter(x => !(old || []).includes(x)), gone = (old || []).filter(x => !v.includes(x));
      if (add.length || gone.length) rows.push(el('div', {}, `${f} `, ...gone.map(x => el('del', {}, x + ' ')), ...add.map(x => el('ins', {}, x + ' '))));
    } else if (typeof v === 'string' && v.startsWith('base64:')) rows.push(el('div', {}, 'binary contents replaced'));
    else rows.push(el('div', {}, `${f} `, old != null && old !== '' ? el('del', {}, short(old)) : null, old != null && old !== '' ? ' ' : null, el('ins', {}, short(v))));
  }
  return rows.length ? el('div', { class: 'diff mono' }, rows) : null;
}
function race(r) {
  if (!r || !r.timelines.length) return null;
  return el('div', { class: 'race' }, r.timelines.map(t => el('div', { class: t.status + (t.n === r.winner ? ' won' : '') },
    el('b', {}, t.n === r.winner ? 'Chosen' : { worked: 'Works, changes more', failed: 'Failed', refused: 'Refused' }[t.status]),
    el('code', {}, t.command), el('div', { class: 'why' }, t.note || ''))));
}
function drawProposal() {
  const box = $('proposal'), p = current;
  if (!p) { box.replaceChildren(el('div', { class: 'head' }, el('h2', {}, 'Rehearsal')), el('p', { class: 'empty' }, S && S.practice ? 'Start with “Hand off before the holiday”. It touches four apps at once, and none of it is real until you say so.' : 'Ask for something, or pick a ready-made one. You’ll see every change here first.')); return; }
  const open = p.status === 'waiting', result = {};
  (p.results || []).forEach(r => { result[r.n] = r; });
  const over = p.status === 'done' || p.status === 'dismissed';
  const list = (over ? [] : p.changes).map(c => {
    const id = 'c' + c.n, r = result[c.n];
    const flags = c.flags.map(f => el('div', { class: 'flag' }, f.text));
    if (r && r.status !== 'done') flags.push(el('div', { class: 'flag' }, { conflict: 'Not done. ', skipped: 'Skipped. ', failed: 'Failed. ' }[r.status] + r.error));
    return el('li', {}, el('input', { type: 'checkbox', id, checked: r ? r.status === 'done' : chosen.has(c.n), disabled: !open || c.flags.some(f => f.stop), onchange: e => {
      if (e.target.checked) needs(p.changes, [c.n]).forEach(n => chosen.add(n)); else needing(p.changes, c.n).forEach(n => chosen.delete(n));
      drawProposal(); $(id).focus();
    } }), el('label', { for: id }, c.text, c.why ? el('div', { class: 'why' }, c.why) : null), diff(c), ...flags);
  });
  const status = { done: 'Done. Each change is now a link in the chain below.', partly: 'Some of it happened. What didn’t is marked.', dismissed: 'Dismissed. Nothing happened.', empty: 'Nothing needed changing.', working: 'Working on it.' }[p.status];
  box.replaceChildren(el('div', { class: 'head' }, el('h2', {}, p.goal), p.said ? el('p', {}, p.said) : null, el('p', { class: 'faint' }, status || `${count(p.changes.length, 'change')} proposed. Nothing is real yet.`)),
    (!over && race(p.race)) || '', el('ul', { class: 'changes' }, list), open ? el('div', { class: 'foot' },
      el('button', { class: 'btn main', disabled: busy || !chosen.size, onclick: () => act('Making it real', async () => {
        const d = await api('commit', { id: p.id, chosen: [...chosen] }); current = d;
        say(d.status === 'done' ? `${count(d.results.length, 'change')} made.` : 'Some changes didn’t happen. They’re marked.', d.status !== 'done'); }) }, `Make ${count(chosen.size, 'change')} real`),
      el('button', { class: 'btn', disabled: busy, onclick: () => act('', async () => { await api('dismiss', { id: p.id }); current = null; say('Dismissed. Nothing happened.'); }) }, 'Dismiss')) : '');
}

// ---- the chain
const ring = (status, falls) => el('div', { class: 'ring' + (falls ? ' fall' : ['undone', 'rewound', 'failed'].includes(status) ? ' cut' : status === 'permanent' ? ' fixed' : ''), 'aria-hidden': 'true' });
function drawChain() {
  const links = S ? S.links : [], falls = new Set(asking ? asking.plan.links.map(l => l.id) : []), rows = [];
  $('chainNote').textContent = links.length ? 'Undo one link and only what depends on it comes with it. Edits other people made since are kept.' : 'Nothing yet. Everything Marley does will be a link here.';
  let run = null;
  const order = [];
  for (const l of links) { if (l.run !== run) { order.push([]); run = l.run; } order[order.length - 1].push(l); }
  for (const group of order.reverse()) {
    const left = group.filter(l => l.status === 'done' && l.undo !== 'permanent');
    rows.push(el('li', { class: 'run' }, group[0].goal || 'Untitled', left.length > 1 ? el('button', { class: 'link faint', style: 'margin-left:14px', disabled: busy, onclick: () => plan(left.map(l => l.id)) }, `Undo all ${left.length}`) : null));
    for (const l of group) {
      const permanent = l.undo === 'permanent' && l.status === 'done';
      const kept = l.kept && Object.keys(l.kept).length ? `Kept someone else’s ${Object.keys(l.kept).join(', ')}` : '';
      const word = { undone: 'Undone', rewound: 'Went back with the machine', failed: 'Failed', unsure: 'May have been sent', undoing: 'Undoing', intended: 'Started' }[l.status];
      rows.push(el('li', { class: l.status + (falls.has(l.id) ? ' falls' : '') }, ring(permanent ? 'permanent' : l.status, falls.has(l.id)),
        el('div', { class: 'what' }, el('span', { class: 'txt' }, l.text), kept ? el('div', { class: 'why' }, kept) : null, l.error ? el('div', { class: 'why' }, l.error) : null),
        el('div', { class: 'act' }, l.status === 'done' && !permanent ? el('button', { class: 'link', disabled: busy, 'aria-label': 'Undo: ' + l.text, onclick: () => plan([l.id]) }, 'Undo') : el('span', { class: 'faint' }, permanent ? 'Can’t be undone' : word))));
      if (asking && asking.at === l.id) rows.push(el('li', { style: 'display:block;padding:0' }, asking.box));
    }
  }
  $('chain').replaceChildren(...rows);
}
async function plan(ids) {
  try {
    const p = await api('undo/plan', { ids }), more = p.links.filter(l => !l.asked).length;
    const why = el('input', { type: 'text', id: 'why', placeholder: 'He’ll remember this next time' });
    const go = force => act('Taking it back', async () => {
      const r = (await api('undo', { ids, reason: why.value, force })).results, stuck = r.filter(x => x.status === 'conflict'), bad = r.filter(x => x.status === 'failed');
      asking = null;
      const n = r.filter(x => x.status === 'undone').length, kept = r.some(x => x.kept && Object.keys(x.kept).length);
      say(bad.length ? bad[0].note : stuck.length ? `${n ? count(n, 'change') + ' undone. ' : ''}Someone has edited ${stuck.length === 1 ? 'one of these' : 'some of these'} since, so it was left alone.` : `${count(n, 'change')} undone.${kept ? ' Other people’s edits were kept.' : ''}`, bad.length || stuck.length);
    });
    asking = { at: ids[ids.length - 1], plan: p, box: el('div', { class: 'ask' },
      el('h3', {}, more ? `This takes ${count(more, 'other change')} with it, because ${more === 1 ? 'it depends' : 'they depend'} on it.` : ids.length > 1 ? `Undo these ${ids.length} changes?` : 'Nothing else depends on this one.'),
      p.permanent.length ? el('p', { class: 'flag' }, `${count(p.permanent.length, 'message')} already sent will stay sent.`) : null,
      el('label', { for: 'why' }, 'Why? (optional)'), why,
      el('div', { class: 'row' }, el('button', { class: 'btn main', onclick: () => go(false) }, `Undo ${count(p.links.length - p.permanent.length, 'change')}`),
        el('button', { class: 'btn', onclick: () => { asking = null; drawChain(); } }, 'Leave it'))) };
    drawChain(); why.focus();
  } catch (e) { say(e.message, true); }
}

// ---- everything else
function drawNow() {
  if (!W) return;
  const names = { github: 'GitHub', linear: 'Linear', discord: 'Discord', desk: 'Desk' }, next = new Map();
  $('nowNote').textContent = S.practice ? 'Pretend apps, just for you. Marley talks to them with the same code he uses for the real ones.' : 'What’s on Marley’s own desk.';
  $('meddle').hidden = !S.practice;
  $('now').replaceChildren(...Object.entries(W).map(([app, rows]) => el('div', {}, el('h3', {}, names[app] || app), el('ul', {}, rows.length ? rows.map(r => {
    const text = r.title || r.text || '', extra = app === 'github' ? r.labels.join(', ') + (r.comments ? `${r.labels.length ? '; ' : ''}${count(r.comments, 'comment')}` : '') : app === 'linear' ? r.state : r.kind === 'event' ? `${r.start.slice(-5)} to ${r.end.slice(-5)}` : r.kind === 'task' ? (r.due ? `Due ${r.due}` : 'Task') : r.kind === 'note' ? 'Note' : '';
    const sig = JSON.stringify(r); next.set(r.ref, sig);
    return el('li', { class: seen && seen.get(r.ref) !== sig ? 'new' : '' }, text, extra ? el('small', {}, extra) : null);
  }) : el('li', { class: 'faint' }, 'Empty')))));
  seen = next;
}
function drawDesk() {
  $('askBox').hidden = S.practice; $('modelNote').textContent = S.model ? `${S.model} plans it. It can only propose.` : 'No model is connected, so only the ready-made ones work.';
  const extra = S.example ? [el('li', {}, el('button', { class: 'pick', disabled: busy, onclick: () => rehearse({ check: 'example' }, 'fixing a broken command') }, 'Fix a broken command', el('small', {}, 'Try three repairs at once, each on its own copy of the files')))] : [];
  $('recipes').replaceChildren(...S.recipes.map(r => el('li', {}, el('button', { class: 'pick', disabled: busy, onclick: () => rehearse({ recipe: r.id }, r.name.toLowerCase()) }, r.name, el('small', {}, r.say || '')))), ...extra);
  $('routines').replaceChildren(...S.routines.map(r => el('li', { class: 'item' }, el('span', {}, r.name, el('small', {}, r.when.at ? `Every day at ${r.when.at}` : r.when.minutes ? `Every ${r.when.minutes} minutes` : `When a new ${r.when.new.kind} appears`, r.trouble ? `. ${r.trouble}` : '')),
    el('button', { class: 'link', 'aria-label': 'Remove ' + r.name, onclick: () => act('', () => api('routines/drop', { id: r.id })) }, 'Remove'))));
  $('routineBox').hidden = S.practice;
  if (!$('rRecipe').options.length) $('rRecipe').append(...S.recipes.map(r => el('option', { value: r.id }, r.name)));
  const lessons = [...S.rules.map(r => ({ t: `Never: ${r.match}`, s: 'Your rule', go: () => api('rules/drop', { id: r.id }) })),
    ...S.regrets.slice().reverse().slice(0, 6).map(r => ({ t: r.text, s: r.reason ? `You undid this: ${r.reason}` : 'You undid this', go: () => api('regrets/drop', { id: r.id }) }))];
  $('lessons').replaceChildren(...(lessons.length ? lessons.map(l => el('li', { class: 'item' }, el('span', {}, l.t, el('small', {}, l.s)), el('button', { class: 'link', 'aria-label': 'Forget: ' + l.t, onclick: () => act('', l.go) }, 'Forget'))) : [el('li', { class: 'item' }, el('small', {}, 'Nothing yet. He learns from what you undo.'))]));
  $('apps').textContent = S.apps.map(a => a.title).join(', ');
  const c = S.pinecone;
  $('copy').textContent = !c.connected ? 'Pinecone isn’t connected. Everything works, but the chain lives only on this machine.' : c.trouble ? `Pinecone: ${c.trouble}` : c.online ? (c.copied >= S.head[0] ? 'The whole chain is copied to Pinecone.' : `Copying the chain to Pinecone: ${c.copied} of ${S.head[0]} events.`) : 'Connecting to Pinecone.';
}
function draw() { if (!S) return; drawDesk(); drawProposal(); if (!asking || !document.activeElement || document.activeElement.id !== 'why') drawChain(); }
async function refresh(all) {
  try {
    S = await api('state');
    if (all || !W || S.practice) W = await api('world');
    if (!current && !tried) { tried = true; const p = S.proposals.find(x => x.status === 'waiting'); if (p) show(p); }
    draw(); drawNow();
  } catch (e) { say(e.message, true); }
}
$('askForm').onsubmit = e => { e.preventDefault(); const g = $('goal').value.trim(); if (g) rehearse({ goal: g }, g); };
$('routineForm').onsubmit = e => { e.preventDefault(); const r = S.recipes.find(x => x.id === $('rRecipe').value); act('', async () => { await api('routines', { name: r.name, recipe: r.id, when: { at: $('rAt').value }, alone: $('rAlone').checked }); say('Added.'); }); };
$('ruleForm').onsubmit = e => { e.preventDefault(); const t = $('rule').value.trim(); if (t) act('', async () => { await api('rules', { match: t, say: `never touch “${t}”`, stop: true }); $('rule').value = ''; say('Rule added.'); }); };
$('meddle').onclick = () => act('', async () => { const r = await api('meddle', {}); say(`Holly just edited “${r.title}”. Now undo Marley’s change to it: hers will stay.`); });
refresh(true);
setInterval(() => { if (!busy && !asking && !document.hidden) refresh(false); }, 4000);
