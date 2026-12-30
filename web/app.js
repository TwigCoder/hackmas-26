'use strict';

const TOAST = document.getElementById('toast'),
  $ = (id) => (id === 'toast' ? TOAST : document.getElementById(id));
function el(tag, props, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (k === 'class') e.className = v;
    else if (k === 'style') e.style.cssText = v;
    else if (k.startsWith('on')) e[k] = v;
    else if (v === true) e.setAttribute(k, '');
    else if (v !== false && v != null) e.setAttribute(k, v);
  }
  e.append(...kids.flat(3).filter((k) => k != null && k !== false && k !== ''));
  return e;
}

function keyed(parent, rows) {
  const old = new Map([...parent.children].map((c) => [c.dataset.key, c]));
  let at = parent.firstElementChild;
  for (const [key, sig, make] of rows) {
    const s = JSON.stringify(sig);
    let e = old.get(key);
    if (!e || e._sig !== s) {
      const had = e && e.contains(document.activeElement) && document.activeElement.dataset.f;
      const n = make();
      n.dataset.key = key;
      n._sig = s;
      if (e) {
        if (at === e) at = n;
        e.replaceWith(n);
      }
      e = n;
      if (had) {
        const f = e.querySelector(`[data-f="${CSS.escape(had)}"]`);
        if (f) f.focus();
      }
    }
    old.delete(key);
    if (e === at) at = at.nextElementSibling;
    else parent.insertBefore(e, at);
  }
  old.forEach((e) => e.remove());
}
const NUM = ['no', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten'];
const word = (n) => NUM[n] || String(n);
const count = (n, one, many) => `${n} ${n === 1 ? one : many || one + 's'}`;
const words = (n, one, many) => `${word(n)} ${n === 1 ? one : many || one + 's'}`;
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const mac = /Mac|iP/.test(navigator.platform);
const store = {
  get(k) {
    try {
      return localStorage.getItem(k);
    } catch {
      return null;
    }
  },
  set(k, v) {
    try {
      localStorage.setItem(k, v);
    } catch {}
  },
};

if (location.hash.startsWith('#key=')) {
  store.set('key', location.hash.slice(5));
  history.replaceState(null, '', location.pathname);
}
const worldOf = () => (/^#(pretend|tour)\b/.exec(location.hash) || ['', ''])[1],
  world = worldOf(),
  invited = /^#home=([0-9a-f]{32})$/.exec(location.hash);
addEventListener('hashchange', () => {
  if (/^#(home|key)=/.test(location.hash) || worldOf() !== world) location.reload();
});
let me = store.get('visitor');
if (!me) {
  me = [...crypto.getRandomValues(new Uint8Array(16))]
    .map((b) => b.toString(16).padStart(2, '0'))
    .join('');
  store.set('visitor', me);
}
const heads = () => ({
  'Content-Type': 'application/json',
  'X-Marley-Key': store.get('key') || '',
  'X-Marley-Visitor': me,
  'X-Marley-World': world,
  'X-Marley-Lang': navigator.language || '',
  'X-Marley-Zone': Intl.DateTimeFormat().resolvedOptions().timeZone || '',
});
async function api(path, body) {
  let r;
  try {
    r = await fetch('/api/' + path, {
      method: body ? 'POST' : 'GET',
      body: body && JSON.stringify(body),
      headers: heads(),
    });
  } catch {
    const w = body && wait_(path, body);
    if (w) return w;
    const e = Error(
      offline
        ? 'That needs a connection. Try again when you’re back online.'
        : 'I can’t reach Marley right now. This page will reconnect by itself.'
    );
    e.away = true;
    throw e;
  }
  const d = await r.json().catch(() => ({}));
  if (!r.ok) {
    const e = Error(d.error || 'That didn’t work.');
    e.signin = !!d.signin;
    throw e;
  }
  return d;
}

let S = null,
  W = null,
  seenWorld = null,
  busy = '',
  undoing = null,
  editing = null,
  fresh = new Set();
const picks = new Map(),
  open = new Map(),
  full = new Set();
const seenKey = () => (world ? `did-seen-${world}` : 'did-seen');
addEventListener('pagehide', () => store.set('lastVisit', Date.now() / 1000));

const now = () => new Date(S.now);
const dayOf = (d) => d.toLocaleDateString('en-CA');
function ago(at) {
  const s = Math.max(0, now() / 1000 - at),
    d = new Date(at * 1000),
    t = d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
  if (s < 50) return 'just now';
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (dayOf(d) === dayOf(now())) return t;
  return `${d.toLocaleDateString([], { weekday: 'short', day: 'numeric', month: 'short' })}, ${t}`;
}
const inText = (iso) => {
  const d = dayName(iso);
  return /^(Today|Tomorrow)$/.test(d) ? d.toLowerCase() : d;
};
function dayName(iso) {
  const diff = Math.round(
    (new Date(iso.slice(0, 10) + 'T12:00') - new Date(dayOf(now()) + 'T12:00')) / 864e5
  );
  return diff === 0
    ? 'Today'
    : diff === 1
      ? 'Tomorrow'
      : diff < 0
        ? 'Overdue'
        : new Date(iso.slice(0, 10) + 'T12:00').toLocaleDateString(
            [],
            diff < 7 ? { weekday: 'long' } : { day: 'numeric', month: 'short' }
          );
}

function trouble(text) {
  if (text && $('scan').open) return toast(text);
  $('say').hidden = !text;
  $('say').textContent = text || '';
  if (text) $('say').scrollIntoView({ block: 'nearest' });
}
let toastTimer;
function toast(text, label, fn) {
  clearTimeout(toastTimer);
  const t = $('toast');
  (document.querySelector('dialog[open]') || document.body).append(t);
  t.hidden = true;
  void t.offsetWidth;
  t.replaceChildren(
    el('span', {}, text),
    label
      ? el(
          'button',
          {
            type: 'button',
            onclick: () => {
              t.hidden = true;
              fn();
            },
          },
          label
        )
      : ''
  );
  t.hidden = false;
  const arm = () => {
    toastTimer = setTimeout(
      () => {
        t.hidden = true;
      },
      label ? 9000 : 4500
    );
  };
  t.onmouseenter = t.onfocusin = () => clearTimeout(toastTimer);
  t.onmouseleave = t.onfocusout = arm;
  arm();
}
let look = null;
async function act(name, fn) {
  if (busy) return;
  if (name === 'undo') hit('undo');
  busy = name;
  trouble('');
  draw();
  const slow = thinking(name);
  try {
    await fn();
  } catch (e) {
    trouble(e.message);
  }
  slow();
  busy = '';
  await refresh();
  if (look) {
    const f = look;
    look = null;
    f();
  }
}
const bring = (id) => {
  opened.add(id);
  go('today');
  look = () => {
    const c = document.querySelector(`[data-key="${id}"]`);
    if (!c) return;
    const r = c.getBoundingClientRect();
    if (r.top < 92 || r.bottom > innerHeight) c.scrollIntoView({ block: 'start' });
    const b = c.querySelector('.btn.main');
    if (b) b.focus({ preventScroll: true });
  };
};
const ask = (body, label) =>
  /^undo(?: (?:that|it|this|the last (?:one|thing|change)))?[.!]?$/i.test(body.goal || '')
    ? undoLast()
    : (body.goal && ((found = asking_ = null), (learnt_ = []), (planWrong = ''), hit('say')),
      act(label || 'ask', async () => outcome(await api('propose', body))));
async function outcome(p) {
  heardOf(p);
  if (p.status === 'form') {
    asking_ = p;
    return void (look = () => {
      go('today');
      scrollTo(0, 0);
      const f = $('planBox').querySelector('.qform button,.qform input');
      if (f) f.focus({ preventScroll: true });
    });
  }
  if (p.meet)
    return void (look = () => {
      go('today');
      scrollTo(0, 0);
    });
  if (p.plan) {
    toast(p.said || 'Done.', 'Undo', () => act('plan', () => api('plan/undo', {})));
    return void (look = () => {
      go('today');
      scrollTo(0, 0);
    });
  }
  if (p.status === 'draft') return void (look = () => write(p.draft.kind, p.draft.about, p.draft));
  if (p.status === 'ask') {
    found = await api('ask', { question: p.goal });
    return void (look = () => scrollTo(0, 0));
  }
  if (p.status === 'unsure' && p.busy) {
    trouble(p.said);
    const i = $('ask').querySelector('input,textarea');
    if (i && !i.value) i.value = p.goal;
    return;
  }
  if (p.status === 'unsure') return void (look = () => unsure(p.goal));
  if (p.sure && !S.stopped) {
    const d = await api('commit', { id: p.id, chosen: p.changes.map((c) => c.n), seal: p.seal }),
      ok = d.results.filter((r) => r.status === 'done').map((r) => r.link),
      bad = d.results.find((r) => r.status !== 'done');
    fresh = new Set(ok);
    if (bad) return trouble(bad.error);
    return toast(p.said || 'Done.', 'Undo', () => takeBack(ok));
  }
  if (p.status === 'empty') toast(p.said || 'Nothing needs changing.');
  else if (p.status === 'done') {
    fresh = new Set(p.results.map((r) => r.link));
    toast(p.said || 'Done.', 'Undo', () => takeBack(p.results.map((r) => r.link)));
  } else bring(p.id);
}

const LABEL = {
  event: 'Calendar',
  task: 'To-do',
  item: 'Shopping',
  bill: 'Bill',
  person: 'Birthday',
  note: 'Note',
  spend: 'Spending',
  thread: 'Email',
  draft: 'Draft',
  letter: 'Email',
  email: 'Email',
};
const REPEATS = [
  ['', 'Doesn’t repeat'],
  ['day', 'Every day'],
  ['weekday', 'Every weekday'],
  ['week', 'Every week'],
  ['2 weeks', 'Every 2 weeks'],
  ['month', 'Every month'],
  ['quarter', 'Every 3 months'],
  ['year', 'Every year'],
];
const ALERTS = [
  ['', 'The usual way'],
  ['0', 'On the day, or at the time'],
  ['30', '30 minutes before'],
  ['60', '1 hour before'],
  ['180', '3 hours before'],
  ['1440', 'The day before'],
  ['2880', '2 days before'],
  ['10080', 'A week before'],
  ['none', 'Never'],
];
const FIELDS = {
  event: [
    ['title', 'What'],
    ['date', 'Date', 'date'],
    ['last', 'Last day, if longer', 'date'],
    ['from', 'Starts (blank for all day)', 'time'],
    ['to', 'Ends', 'time'],
    ['every', 'Repeats', 'repeat'],
    ['until', 'Until, if it stops', 'date'],
    ['place', 'Where'],
    ['alert', 'Email me', 'alert'],
    ['notes', 'Notes', 'long'],
  ],
  task: [
    ['title', 'What'],
    ['due', 'Date', 'date'],
    ['time', 'Time', 'time'],
    ['every', 'Repeats', 'repeat'],
    ['alert', 'Email me', 'alert'],
    ['notes', 'Notes', 'long'],
  ],
  bill: [
    ['title', 'What for'],
    ['amount', 'Amount', 'money'],
    ['due', 'Due', 'date'],
    ['every', 'Repeats', 'repeat'],
    ['alert', 'Email me', 'alert'],
  ],
  person: [
    ['name', 'Name'],
    ['birthday', 'Birthday', 'birthday'],
    ['notes', 'Gift ideas', 'long'],
  ],
  note: [
    ['title', 'Title'],
    ['text', 'Note', 'long'],
  ],
  item: [
    ['title', 'What'],
    ['for', 'For'],
  ],
  spend: [
    ['title', 'What on'],
    ['amount', 'Amount', 'money'],
    ['date', 'Date', 'date'],
    ['group', 'Category', 'group'],
  ],
};
const NEW = {
  event: 'Add to calendar',
  task: 'Add a to-do',
  bill: 'Add a bill',
  person: 'Add a birthday',
  note: 'Add a note',
  item: 'Add to shopping list',
  spend: 'Record spending',
};
const cash = (b) =>
  `${b.currency || ''}${Number(b.amount || 0).toLocaleString([], { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const clock = (t) => {
  const [h, m] = t.split(':').map(Number);
  return h === 12 && !m
    ? 'noon'
    : `${h % 12 || 12}${m ? ':' + String(m).padStart(2, '0') : ''}${h < 12 ? 'am' : 'pm'}`;
};
const longDay = (iso) => {
  const d = dayName(iso);
  return /^(Today|Tomorrow|Overdue)$/.test(d)
    ? d
    : new Date(iso.slice(0, 10) + 'T12:00').toLocaleDateString([], {
        weekday: 'short',
        day: 'numeric',
        month: 'short',
        ...(iso.slice(0, 4) !== String(now().getFullYear()) &&
        (new Date(iso.slice(0, 10)) - now()) / 864e5 > 200
          ? { year: 'numeric' }
          : {}),
      });
};
const hour = clock,
  hours = (e) => (e.allday ? '' : `, ${clock(e.start.slice(11))} to ${clock(e.end.slice(11))}`);
const often = (e) =>
  /^(first|second|third|fourth|last) /.test(e || '')
    ? `every ${e.replace(/ (\w)/, (_, c) => ' ' + c.toUpperCase())} of the month`
    : e
      ? (REPEATS.find((r) => r[0] === e) || [0, `Every ${e}`])[1].toLowerCase()
      : '';
const monthDay = (b) =>
  new Date(`2028-${b.slice(-5)}T12:00`).toLocaleDateString([], { day: 'numeric', month: 'long' });
const MONTHS = Array.from({ length: 12 }, (_, i) =>
  new Date(2024, i, 1).toLocaleDateString([], { month: 'long' })
);
const dayPick = (v, name) =>
  el(
    'select',
    { 'aria-label': `${name}, day` },
    el('option', { value: '' }, 'Day'),
    Array.from({ length: 31 }, (_, i) => {
      const d = String(i + 1).padStart(2, '0');
      return el('option', { value: d, selected: v === d }, String(i + 1));
    })
  );
const monthPick = (v, name) =>
  el(
    'select',
    { 'aria-label': `${name}, month` },
    el('option', { value: '' }, 'Month'),
    MONTHS.map((m, i) => {
      const d = String(i + 1).padStart(2, '0');
      return el('option', { value: d, selected: v === d }, m);
    })
  );

function fieldset(kind, v = {}, only) {
  const got =
      kind === 'spend' && !v.date
        ? { ...v, date: dayOf(now()) }
        : kind === 'event'
          ? {
              ...v,
              date: (v.start || '').slice(0, 10),
              last:
                (v.end || '').slice(0, 10) > (v.start || '').slice(0, 10) ? v.end.slice(0, 10) : '',
              from: v.allday ? '' : (v.start || '').slice(11),
              to: v.allday ? '' : (v.end || '').slice(11),
            }
          : v,
    inputs = {};
  const rows = FIELDS[kind].map(([f, label, type]) => {
    const id = `f-${kind}-${f}-${Math.random().toString(36).slice(2, 6)}`;
    let i;
    if (type === 'long') {
      i = el('textarea', { id, rows: '3' });
      i.value = got[f] || '';
    } else if (type === 'repeat') {
      const known = REPEATS.some((r) => r[0] === (got[f] || ''));
      i = el(
        'select',
        { id },
        [...REPEATS, ...(known ? [] : [[got[f], cap(often(got[f]))]])].map(([x, t]) =>
          el('option', { value: x, selected: x === (got[f] || '') }, t)
        )
      );
    } else if (type === 'alert') {
      const v = String(got[f] || ''),
        known = ALERTS.some((r) => r[0] === v);
      i = el(
        'select',
        { id },
        [...ALERTS, ...(known ? [] : [[v, `${v} minutes before`]])].map(([x, t]) =>
          el('option', { value: x, selected: x === v }, t)
        )
      );
    } else if (type === 'group')
      i = el(
        'select',
        { id },
        S.money.groups
          .filter((g) => g !== 'Not spending')
          .map((g) => el('option', { value: g, selected: g === (got[f] || 'Other') }, g))
      );
    else if (type === 'birthday') {
      const [m, d] = (got[f] || '').slice(-5).split('-');
      const a = dayPick(d, label),
        b = monthPick(m, label);
      a.id = id;
      inputs[f] = {
        get value() {
          return a.value && b.value ? `${b.value}-${a.value}` : a.value || b.value ? 'half' : '';
        },
        focus: () => a.focus(),
      };
      return el(
        'div',
        { class: 'f' },
        el('label', { for: id }, label),
        el('div', { class: 'pair' }, S.you.us ? [b, a] : [a, b])
      );
    } else {
      i = el('input', {
        id,
        type: type === 'date' || type === 'time' ? type : 'text',
        inputmode: type === 'money' ? 'decimal' : null,
        autocomplete: 'off',
        maxlength: '200',
      });
      i.value = type === 'money' ? (got[f] ? Number(got[f]).toFixed(2) : '') : got[f] || '';
    }
    inputs[f] = i;
    return el(
      'div',
      { class: 'f' + (type === 'long' || f === 'title' || f === 'name' ? ' wide' : '') },
      el('label', { for: id }, label),
      i
    );
  });
  if (inputs.until) {
    const box = rows[FIELDS[kind].findIndex((f) => f[0] === 'until')],
      set = () => {
        box.hidden = !inputs.every.value;
      };
    inputs.every.addEventListener('change', set);
    set();
  }
  if (inputs.from && inputs.to) {
    const mins = (t) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3));
    let was = inputs.from.value;
    inputs.from.addEventListener('change', () => {
      const a = inputs.from.value,
        b = inputs.to.value;
      if (was && a && b && b > was && !inputs.last.value) {
        const n = Math.min(1439, mins(a) + mins(b) - mins(was));
        inputs.to.value = `${String(Math.floor(n / 60)).padStart(2, '0')}:${String(n % 60).padStart(2, '0')}`;
      }
      was = a;
    });
  }
  const read = () => {
    const out = {},
      val = (f) => inputs[f].value.trim(),
      main = kind === 'person' ? 'name' : 'title',
      bad = (f, t) => {
        inputs[f].focus();
        throw Error(t);
      };
    if (!val(main)) bad(main, 'Give it a name first.');
    for (const [f, , type] of FIELDS[kind]) {
      let x = val(f);
      if (type === 'money') {
        x = Number(x.replace(/[^\d.]/g, ''));
        if (!inputs[f].value.trim() || Number.isNaN(x)) bad(f, 'How much is it?');
      }
      if (type === 'birthday' && x === 'half') bad(f, 'Choose both the day and the month.');
      out[f] = x;
    }
    if (kind === 'spend' && !out.date) out.date = dayOf(now());
    if (kind === 'bill' || kind === 'spend') out.currency = v.currency || S.money.symbol;
    if (kind === 'person' && !out.birthday) bad('birthday', 'Choose the day and the month.');
    if (kind === 'task' && out.time && !out.due) out.due = dayOf(now());
    if (kind === 'event') {
      if (!out.date) bad('date', 'Which day is it?');
      if (out.last && out.last < out.date) bad('last', 'It can’t end before it starts.');
      if (!out.from && out.to) bad('from', 'What time does it start?');
      const all = !out.from,
        from = out.from || '00:00',
        h = Number(from.slice(0, 2)),
        last = out.last || out.date,
        to = all
          ? '23:59'
          : out.to || (h < 23 ? `${String(h + 1).padStart(2, '0')}${from.slice(2)}` : '23:59');
      if (last === out.date && to < from) bad('to', 'It can’t end before it starts.');
      if (!out.every) out.until = '';
      if (out.until && out.until < out.date) bad('until', 'It can’t stop before it starts.');
      out.start = `${out.date} ${from}`;
      out.end = `${last} ${to}`;
      out.allday = all;
      ['date', 'last', 'from', 'to'].forEach((f) => delete out[f]);
    }
    return out;
  };
  return { rows, read };
}
const changed = (kind, before, after) =>
  Object.fromEntries(
    Object.entries(after).filter(
      ([f, x]) =>
        x !== (before[f] ?? (typeof x === 'number' ? 0 : typeof x === 'boolean' ? false : ''))
    )
  );

function unsure(text) {
  const d = $('thing'),
    go = (label, run, main) =>
      el(
        'button',
        {
          class: main ? 'btn main' : 'btn',
          type: 'button',
          onclick: () => {
            d.close();
            run();
          },
        },
        label
      );
  d.replaceChildren(
    el(
      'div',
      {},
      el('h2', { id: 'thingHead' }, 'What should I do with this?'),
      el('p', { class: 'aside' }, text),
      el(
        'div',
        { class: 'go' },
        go('Make it a to-do', () => thing('task', null, { title: text }), true),
        go('Save as a note', () => thing('note', null, { title: text.slice(0, 70), text })),
        go('Add to shopping list', () => thing('item', null, { title: text })),
        go('Search for it', () => find(text)),
        el('button', { class: 'act', type: 'button', onclick: () => d.close() }, 'Cancel')
      )
    )
  );
  d.onclick = (e) => {
    if (e.target === d) d.close();
  };
  d.showModal();
}
function thing(kind, row, start, day) {
  if (kind === 'event' && row) hit('cal');
  const d = $('thing'),
    form = fieldset(kind, row || start || {}),
    wrong = el('p', { class: 'say', role: 'alert', hidden: true }),
    fail = (t) => {
      wrong.textContent = t;
      wrong.hidden = !t;
    };
  const over = el('div', { class: 'overlap', role: 'alert', hidden: true }),
    form_ = () => d.querySelector('form');
  let okay = false;
  const save = async (e) => {
    e.preventDefault();
    fail('');
    try {
      const v = form.read();
      if (
        kind === 'event' &&
        !v.allday &&
        v.start &&
        !okay &&
        (!row || row.start !== v.start || row.end !== v.end)
      ) {
        const c = await api('clash', { start: v.start, end: v.end, ref: row ? row.ref : '' });
        if (c.with.length) {
          over.replaceChildren(
            el(
              'p',
              {},
              `That overlaps ${c.with.map((x) => `${x.title}, ${clock(x.start.slice(11))} to ${clock(x.end.slice(11))}`).join(' and ')}.`
            ),
            el(
              'div',
              { class: 'go' },
              c.free
                ? el(
                    'button',
                    {
                      class: 'btn small',
                      type: 'button',
                      onclick: () => {
                        const t = d.querySelector('input[type=time]');
                        t.value = c.free;
                        t.dispatchEvent(new Event('change', { bubbles: true }));
                        over.hidden = true;
                        d.querySelector('.btn.main').focus();
                      },
                    },
                    `Use ${clock(c.free)}, you’re free then`
                  )
                : el('p', { class: 'hint' }, 'There’s no other free time that day.'),
              el(
                'button',
                {
                  class: 'act',
                  type: 'button',
                  onclick: () => {
                    okay = true;
                    form_().requestSubmit();
                  },
                },
                'Save it anyway'
              )
            )
          );
          over.hidden = false;
          const b = over.querySelector('button');
          if (b) b.focus();
          return;
        }
      }
      let res = null;
      if (row) {
        const c = changed(kind, row, v);
        if (Object.keys(c).length)
          res = await api('do', { op: 'update', target: row.ref, fields: c });
      } else await api('do', { op: 'create', target: `desk:${kind}`, fields: v });
      d.close();
      await refresh();
      toast(`${row ? 'Saved.' : 'Added.'}${also_(res)}`, res && res.also ? 'Undo' : null, () =>
        takeBack(res.links)
      );
    } catch (x) {
      fail(x.message);
    }
  };
  const drop = async () => {
    try {
      const r = await api('do', { op: 'remove', target: row.ref, fields: {} });
      d.close();
      await refresh();
      r.waiting
        ? toast('Deleted.')
        : toast(`Deleted.${also_(r)}`, 'Undo', () =>
            act('undo', () => api('undo', { ids: r.links || [r.link] }))
          );
    } catch (x) {
      fail(x.message);
    }
  };
  d.replaceChildren(
    el(
      'form',
      { onsubmit: save, novalidate: true },
      el(
        'h2',
        { id: 'thingHead' },
        row
          ? `Edit ${{ event: 'event', task: 'to-do', bill: 'bill', person: 'birthday', note: 'note', item: 'item', spend: 'spending' }[kind]}`
          : NEW[kind]
      ),
      el('div', { class: 'fields' }, form.rows),
      row && kind === 'event'
        ? el(
            'div',
            { class: 'go extra' },
            row.place
              ? el(
                  'a',
                  {
                    class: 'btn small',
                    href: `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(row.place + (S.town && !row.place.includes(',') ? `, ${S.town.name}, ${S.town.area}` : ''))}`,
                    target: '_blank',
                    rel: 'noopener noreferrer',
                  },
                  'Directions'
                )
              : '',
            el(
              'button',
              { class: 'btn small', type: 'button', onclick: () => tellOthers(row, day) },
              'Share'
            )
          )
        : '',
      wrong,
      el(
        'div',
        { class: 'go' },
        el('button', { class: 'btn main' }, 'Save'),
        el('button', { class: 'btn', type: 'button', onclick: () => d.close() }, 'Cancel'),
        kind === 'bill' && row
          ? el(
              'button',
              {
                class: 'act',
                type: 'button',
                onclick: () => {
                  d.close();
                  write('cancel', row.title);
                },
              },
              'Write to cancel it'
            )
          : '',
        kind === 'event' && row && row.every && day
          ? el(
              'button',
              {
                class: 'act red',
                type: 'button',
                onclick: async () => {
                  try {
                    const r = await api('do', {
                      op: 'update',
                      target: row.ref,
                      fields: { skip: [...(row.skip || []), day] },
                    });
                    d.close();
                    await refresh();
                    toast(`Skipped ${longDay(day)}.`, 'Undo', () => takeBack(r.links || [r.link]));
                  } catch (x) {
                    fail(x.message);
                  }
                },
              },
              `Skip ${longDay(day)}`
            )
          : '',
        row
          ? el(
              'button',
              { class: 'act red', type: 'button', onclick: drop },
              row.every && kind === 'event' ? 'Delete them all' : 'Delete'
            )
          : ''
      )
    )
  );
  d.firstChild.oninput = () => {
    fail('');
    okay = false;
    over.hidden = true;
  };
  form_().querySelector('.fields').after(over);
  const tied =
    row && kind === 'event' && !row.every
      ? ((S.ties || {})[row.ref] || [])
          .map((ref) =>
            ['task', 'item'].map((k) => S.desk[k].find((x) => x.ref === ref)).find(Boolean)
          )
          .filter((x) => x && !x.done && !x.got)
      : [];
  if (tied.length)
    over.after(
      el(
        'div',
        { class: 'tied' },
        el('h3', {}, 'Goes with this'),
        el('p', {}, tied.map((x) => x.title.split(',')[0]).join(', ')),
        el(
          'p',
          { class: 'hint' },
          'To-dos move when you change the day. If you delete this, these go too.'
        )
      )
    );
  d.onclick = (e) => {
    if (e.target === d) d.close();
  };
  d.showModal();
  const f = d.querySelector('input,textarea');
  if (f && !row) f.focus();
}

const made = (p) => new Set(Object.keys((p.past && p.past.made) || {}).map(Number));
const left = (p) => p.changes.filter((c) => !made(p).has(c.n));
const needs = (all, start) => {
  const out = new Set(),
    todo = [...start];
  while (todo.length) {
    const n = todo.pop();
    if (!out.has(n)) {
      out.add(n);
      todo.push(...all[n].needs);
    }
  }
  return out;
};
const needing = (all, n) => {
  const out = new Set([n]);
  for (const c of all) if (c.needs.some((m) => out.has(m))) out.add(c.n);
  return out;
};
function pick(p) {
  const had = picks.get(p.id);
  if (had && had.count === p.changes.length) return had.set;
  const set = new Set(left(p).map((c) => c.n));
  left(p)
    .filter((c) => c.flags.some((f) => !f.soft))
    .forEach((c) => needing(p.changes, c.n).forEach((n) => set.delete(n)));
  picks.set(p.id, { set, count: p.changes.length });
  return set;
}
const waiting = () =>
  S.proposals
    .filter(
      (p) =>
        ['waiting', 'partly', 'question'].includes(p.status) &&
        (p.status === 'question' || left(p).length)
    )
    .reverse();
const mine = (c) => ['desk', 'calendar'].includes(c.app) && FIELDS[c.kind];
function details(p, c) {
  const f = c.after || c.fields,
    out = [],
    add = (...x) => out.push(el('div', {}, ...x));
  if (c.kind === 'thread') return out;
  if (c.op === 'remove') return out;
  if (mine(c)) {
    if (c.kind === 'event') {
      const same = f.start.slice(0, 10) === f.end.slice(0, 10);
      if (c.op === 'update' && c.before && c.before.start !== f.start)
        out.push(
          el(
            'div',
            {},
            el(
              'del',
              {},
              `${longDay(c.before.start)}${c.before.allday ? '' : `, ${clock(c.before.start.slice(11))}`}`
            )
          )
        );
      add(
        f.every ? `${cap(often(f.every))} from ` : '',
        same
          ? `${f.every ? longDay(f.start).replace(/^(Today|Tomorrow)$/, (x) => x.toLowerCase()) : longDay(f.start)}${hours(f)}`
          : `${longDay(f.start)} to ${longDay(f.end)}`,
        f.until ? `, until ${longDay(f.until)}` : '',
        f.place ? `, ${f.place}` : ''
      );
    } else if (c.kind === 'task') {
      const t = [
          f.due &&
            (longDay(f.due) === 'Overdue'
              ? 'Overdue'
              : f.every
                ? `Starts ${longDay(f.due).replace(/^(Today|Tomorrow)$/, (x) => x.toLowerCase())}`
                : `Due ${longDay(f.due).replace(/^(Today|Tomorrow)$/, (x) => x.toLowerCase())}`),
          f.time && `at ${clock(f.time)}`,
        ]
          .filter(Boolean)
          .join(' '),
        e = often(f.every);
      if (t || e) add([t, e].filter(Boolean).join(', '));
      if (f.notes && !/^For: /.test(f.notes)) add(f.notes);
    } else if (c.kind === 'bill')
      add(
        [
          cash(f),
          often(f.every),
          f.due && `due ${longDay(f.due).replace(/^(Today|Tomorrow)$/, (x) => x.toLowerCase())}`,
        ]
          .filter(Boolean)
          .join(', ')
      );
    else if (c.kind === 'item') {
      if (f.for && f.for !== p.goal) add(`For ${f.for}`);
    } else if (c.kind === 'person') {
      if (f.birthday) add(monthDay(f.birthday));
    } else if (c.kind === 'note' && f.text !== f.title)
      out.push(el('div', { class: 'pre' }, f.text));
    return out;
  }
  for (const [k, v] of Object.entries(c.fields)) {
    const was = c.before && c.before[k];
    if (c.app === 'files') {
      if (k === 'content' && !String(v).startsWith('base64:') && c.op === 'create')
        add(String(v).slice(0, 400));
      continue;
    }
    if (
      c.op === 'create' &&
      (['title', 'path', 'issue', 'priority', 'tool'].includes(k) || v === '' || v == null)
    )
      continue;
    if (Array.isArray(v)) {
      const gone = (was || []).filter((x) => !v.includes(x)),
        more = v.filter((x) => !(was || []).includes(x));
      if (gone.length || more.length)
        add(
          gone.map((x) => [el('del', {}, x), ' ']),
          more.map((x) => [el('ins', {}, x), ' '])
        );
    } else if (c.op === 'create') add(String(typeof v === 'object' ? JSON.stringify(v) : v));
    else
      add(
        was !== '' && was != null ? [el('del', {}, String(was)), ' '] : '',
        el('ins', {}, String(v))
      );
  }
  return out;
}
const nameOf = (c) => {
  const f = c.after || c.before || {};
  return (
    (c.before && (c.before.title || c.before.name)) ||
    f.title ||
    f.name ||
    f.path ||
    f.tool ||
    c.text
  );
};
const reason = (c) => {
  const q = /^It says: ([\s\S]+)$/.exec(c.why || '');
  if (!q) return /^(You |So I can)/.test(c.why || '') ? '' : c.why || '';
  const m = /^(.*?)((?:\. | (?=I took |No time |I worked out )).*)?$/s.exec(q[1]) || [0, q[1], ''];
  return [`“${m[1].trim()}”`, m[2] ? m[2].replace(/^\. /, ' ') : ''];
};
function editor(p, c) {
  const wrong = el('p', { class: 'flag', role: 'alert', hidden: true }),
    done = () => {
      editing = null;
      draw();
    };
  let read, rows;
  if (mine(c)) {
    const f = fieldset(c.kind, c.after || c.fields);
    rows = f.rows;
    read = () => changed(c.kind, c.after || c.fields, f.read());
  } else {
    const boxes = Object.entries(c.fields)
      .filter(
        ([f, v]) =>
          typeof v === 'string' &&
          !['path', 'issue', 'tool', 'state', 'channel', 'team'].includes(f)
      )
      .map(([f, v]) => {
        const i =
          f === 'title'
            ? el('input', { type: 'text', 'aria-label': cap(f) })
            : el('textarea', { 'aria-label': cap(f) });
        i.value = v;
        return [f, i];
      });
    rows = boxes.map(([f, i]) => el('div', { class: 'f wide' }, el('label', {}, cap(f)), i));
    read = () =>
      Object.fromEntries(
        boxes.filter(([f, i]) => i.value !== c.fields[f]).map(([f, i]) => [f, i.value])
      );
  }
  const form = el(
    'form',
    {
      class: 'edit',
      novalidate: true,
      onsubmit: async (e) => {
        e.preventDefault();
        try {
          const fields = read();
          delete fields.currency;
          if (!Object.keys(fields).length) return done();
          await api('edit', { id: p.id, n: c.n, fields });
          editing = null;
          await refresh();
        } catch (x) {
          wrong.textContent = x.message;
          wrong.hidden = false;
        }
      },
    },
    el('div', { class: 'fields' }, rows),
    wrong,
    el(
      'div',
      { class: 'go' },
      el('button', { class: 'btn small main' }, 'Save'),
      el('button', { class: 'btn small', type: 'button', onclick: done }, 'Cancel')
    )
  );
  setTimeout(() => {
    const f = form.querySelector('input,textarea');
    if (f) f.focus();
  });
  return form;
}
const canEdit = (c) =>
  c.op !== 'remove' &&
  c.app !== 'files' &&
  c.kind !== 'thread' &&
  (mine(c) || Object.values(c.fields).some((v) => typeof v === 'string'));
function change(p, c, set, prev) {
  const id = `${p.id}-${c.n}`,
    r = (p.results || []).find((x) => x.n === c.n),
    stop = c.flags.some((f) => f.stop),
    on = set.has(c.n),
    isEdit = editing === id,
    d = details(p, c),
    long = d.reduce((n, x) => n + x.textContent.length, 0) > 130;
  return el(
    'div',
    { class: 'row' + (on ? '' : ' off') },
    el('input', {
      type: 'checkbox',
      id,
      'data-f': 'tick',
      checked: on,
      disabled: stop || !!busy,
      onchange: (e) => {
        const before = new Set(set);
        if (e.target.checked)
          needs(p.changes, [c.n]).forEach((n) => {
            if (!made(p).has(n)) set.add(n);
          });
        else needing(p.changes, c.n).forEach((n) => set.delete(n));
        const also = Math.abs(set.size - before.size) - 1;
        if (also > 0)
          toast(
            e.target.checked
              ? `That needs ${words(also, 'other thing')}, so I checked ${also === 1 ? 'it' : 'them'} too.`
              : `I unchecked ${words(also, 'thing')} that went with it.`
          );
        draw();
      },
    }),
    el(
      'span',
      { class: 'app' },
      c.kind === 'item' && (p.given || p.recipe === 'post') ? 'To bring' : LABEL[c.kind] || c.title
    ),
    el(
      'div',
      { class: 'body' + (full.has(id) ? ' full' : '') },
      el(
        'label',
        { for: id },
        c.op === 'remove'
          ? 'Delete '
          : c.kind === 'thread'
            ? c.fields.inbox === false
              ? 'Archive '
              : 'File '
            : c.op === 'update'
              ? c.fields.paid
                ? 'Mark as paid: '
                : c.fields.done || c.fields.got
                  ? 'Tick off '
                  : 'Change '
              : '',
        el('b', {}, nameOf(c))
      ),
      isEdit ? editor(p, c) : d.length ? el('div', { class: 'diff' }, d) : '',
      c.why && !isEdit && (prev || {}).why !== c.why && reason(c)
        ? el('div', { class: 'why' }, reason(c))
        : '',
      c.unsure ? el('div', { class: 'flag' }, c.unsure) : '',
      c.flags.filter((f) => f.kind !== 'many').map((f) => el('div', { class: 'flag' }, f.text)),
      r && r.status !== 'done' ? el('div', { class: 'flag' }, r.error) : ''
    ),
    el(
      'div',
      { class: 'side' },
      long && !isEdit
        ? el(
            'button',
            {
              class: 'act',
              type: 'button',
              onclick: () => {
                full.has(id) ? full.delete(id) : full.add(id);
                draw();
              },
            },
            full.has(id) ? 'Less' : 'More'
          )
        : '',
      canEdit(c) && !isEdit
        ? el(
            'button',
            {
              class: 'act',
              type: 'button',
              'aria-label': `Edit ${nameOf(c)}`,
              onclick: () => {
                editing = id;
                draw();
              },
            },
            'Edit'
          )
        : ''
    )
  );
}
function lanes(r) {
  if (!r || !r.timelines.length) return '';
  return el(
    'div',
    { class: 'race' },
    r.timelines.map((t) =>
      el(
        'div',
        { class: 'lane ' + (t.n === r.winner ? 'won' : t.status === 'worked' ? '' : 'lost') },
        el(
          'h3',
          {},
          t.n === r.winner
            ? 'Works, and changes least'
            : { worked: 'Works, but changes more', failed: 'Doesn’t work', refused: 'Refused' }[
                t.status
              ]
        ),
        el('code', {}, t.command),
        el('p', {}, t.note || '')
      )
    )
  );
}
const approve = (p, chosen, verb) =>
  act('commit', async () => {
    const d = await api('commit', { id: p.id, chosen: chosen.map((c) => c.n), seal: p.seal }),
      ok = d.results.filter((r) => r.status === 'done' && r.by === 'you'),
      bad = d.results.filter((r) => r.status !== 'done');
    fresh = new Set(ok.map((r) => r.link));
    open.set(p.id, true);
    picks.delete(p.id);
    if (scan && scan.id === p.id) shutScan(false);
    look = () => scrollTo(0, 0);
    if (bad.length)
      trouble(
        `${cap(words(bad.length, 'thing'))} didn’t work. The ${bad.length === 1 ? 'reason is' : 'reasons are'} below.`
      );
    else
      toast(verb === 'Add' ? `Added ${words(ok.length, 'thing')}.` : 'Done.', 'Undo', () =>
        takeBack(ok.map((r) => r.link))
      );
  });
function card(p) {
  if (p.status === 'question') {
    const send = (a) =>
        act('answer', async () => outcome(await api('answer', { id: p.id, answer: a }))),
      own = el('input', {
        type: 'text',
        'aria-label': 'Your answer',
        placeholder: 'Or type an answer',
      });
    return el(
      'article',
      { class: 'card' },
      el('div', { class: 'ring open' }),
      el(
        'div',
        { class: 'top' },
        el('h2', {}, p.question.text),
        el('p', {}, `About: ${p.goal.split('\n')[0]}`)
      ),
      el(
        'form',
        {
          class: 'feet answer',
          onsubmit: (e) => {
            e.preventDefault();
            if (own.value.trim()) send(own.value.trim());
          },
        },
        p.question.options.map((o) =>
          el('button', { class: 'btn', type: 'button', onclick: () => send(o) }, o)
        ),
        own,
        el('button', { class: 'btn' }, 'Send')
      )
    );
  }
  const order = ['event', 'bill', 'task', 'item'],
    set = pick(p),
    rest = p.given
      ? left(p)
          .slice()
          .sort((a, b) => order.indexOf(a.kind) - order.indexOf(b.kind) || a.n - b.n)
      : left(p),
    chosen = rest.filter((c) => set.has(c.n)),
    n = chosen.length,
    did = made(p).size,
    out = rest.length - n,
    all = n === rest.length;
  const flagged = rest.some((c) => c.flags.some((f) => !f.soft)),
    many = rest.some((c) => c.flags.some((f) => f.kind === 'many')),
    verb = chosen.every((c) => c.op === 'create') ? 'Add' : 'Approve';
  const text = did
    ? `I’ve done ${word(did)} of these. ${rest.length === 1 ? 'This one needs' : 'These need'} a look.`
    : p.said || '';
  const go = () => approve(p, chosen, verb);
  const recipe =
    p.recipe &&
    ['post', 'day'].includes(p.recipe) &&
    !S.routines.some((r) => r.recipe === p.recipe);
  return el(
    'article',
    { class: 'card' },
    el('div', { class: 'ring open' }),
    el(
      'div',
      { class: 'top' },
      el('h2', {}, p.goal),
      text ? el('p', {}, text) : '',
      many
        ? el('p', {}, `There are ${p.changes.length} here, so look down the list before you agree.`)
        : ''
    ),
    lanes(p.race),
    el(
      'div',
      { class: 'rows' },
      rest.map((c, i) => change(p, c, set, rest[i - 1]))
    ),
    p.back
      ? el(
          'div',
          { class: 'back2' },
          el('p', { class: 'hint' }, 'A reply you could send'),
          el('p', {}, p.back),
          el(
            'button',
            { class: 'act', type: 'button', onclick: () => copyIt(p.back, 'Copied.')() },
            'Copy it'
          )
        )
      : '',
    el(
      'div',
      { class: 'feet' },
      el(
        'button',
        {
          class: 'btn main',
          'data-f': 'go',
          type: 'button',
          disabled: !n || !!busy || S.stopped,
          onclick: go,
        },
        busy === 'commit'
          ? 'Working'
          : !n
            ? 'Nothing ticked'
            : n === 1
              ? rest.length === 1
                ? `${verb} it`
                : `${verb} 1`
              : all
                ? `${verb} all ${n}`
                : `${verb} ${n}`
      ),
      el(
        'button',
        {
          class: 'btn',
          'data-f': 'no',
          type: 'button',
          disabled: !!busy,
          onclick: () =>
            act('dismiss', async () => {
              await api('dismiss', { id: p.id });
              toast('Dismissed.');
            }),
        },
        'Dismiss'
      ),
      el(
        'button',
        {
          class: 'act',
          type: 'button',
          onclick: () => {
            opened.delete(p.id);
            draw();
          },
        },
        'Later'
      ),
      out && flagged ? el('p', {}, 'I left some unticked for you to decide.') : '',
      recipe
        ? el(
            'button',
            {
              class: 'act end',
              type: 'button',
              onclick: () =>
                act('routine', async () => {
                  await api('routines', { name: p.goal, recipe: p.recipe, when: { at: '08:00' } });
                  toast('I’ll get this ready for you every morning at 8am.');
                }),
            },
            'Do this every morning'
          )
        : ''
    )
  );
}

const cutStates = ['undone', 'rewound', 'failed'];
const canUndo = (l) => l.status === 'done' && l.undo !== 'permanent';
function runs() {
  const out = [];
  for (const l of S.links) {
    const g =
      out.find((r) => r.id === l.run && l.run !== 'you') ||
      (l.run === 'you' && out[out.length - 1] && out[out.length - 1].id === 'you'
        ? out[out.length - 1]
        : null);
    g ? g.links.push(l) : out.push({ id: l.run, links: [l] });
  }
  return out.sort((a, b) => b.links[b.links.length - 1].seq - a.links[a.links.length - 1].seq);
}
const did = (l) =>
  l.op === 'create'
    ? ''
    : l.op === 'remove'
      ? 'Deleted '
      : l.kind === 'thread'
        ? 'Archived '
        : { done: 'Ticked off ', got: 'Bought ', paid: 'Paid ', moved: 'Ticked off ' }[l.how] ||
          'Changed ';
function linkRow(l, falls, i) {
  const app = (S.apps.find((a) => a.name === l.app) || { title: l.app }).title,
    gone = cutStates.includes(l.status),
    permanent = l.undo === 'permanent' && l.status === 'done';
  const kept = l.kept && Object.keys(l.kept).length ? 'Kept the change someone else made' : '',
    what = [did(l), l.what],
    text = l.url
      ? el('a', { href: l.url, target: '_blank', rel: 'noreferrer', style: 'color:inherit' }, what)
      : what;
  return el(
    'div',
    {
      class:
        'link' +
        (gone ? ' gone' : '') +
        (falls ? ' falls' : '') +
        (fresh.has(l.id) ? ' fresh' : ''),
      style: `--i:${i}`,
    },
    el('div', { class: 'ring' + (falls ? ' fall' : gone ? ' cut' : permanent ? ' fixed' : '') }),
    el('span', { class: 'app' }, LABEL[l.kind] || app),
    el(
      'div',
      { class: 'body' },
      el('b', { style: gone ? '' : 'font-weight:400' }, text),
      kept ? el('div', { class: 'good' }, kept) : '',
      l.reason && l.status === 'undone' ? el('div', { class: 'why' }, l.reason) : '',
      l.error ? el('div', { class: 'flag' }, l.error) : ''
    ),
    el(
      'div',
      { class: 'side' },
      canUndo(l)
        ? el(
            'button',
            {
              class: 'act',
              'data-f': l.id,
              type: 'button',
              disabled: !!busy,
              'aria-label': `Undo ${l.what}`,
              onclick: () => plan([l.id]),
            },
            'Undo'
          )
        : el(
            'span',
            { class: 'state' },
            permanent
              ? 'Can’t be undone'
              : {
                  undone: 'Undone',
                  rewound: 'Undone',
                  failed: 'Failed',
                  unsure: 'Not sure',
                  undoing: 'Undoing',
                  intended: 'Started',
                }[l.status]
          )
    )
  );
}
function runBlock(g, first) {
  const all = g.links,
    isOpen = open.has(g.id + all[0].id)
      ? open.get(g.id + all[0].id)
      : open.get(g.id) ||
        first ||
        all.length === 1 ||
        (undoing && undoing.plan.links.some((x) => all.some((l) => l.id === x.id)));
  const falls = new Set(undoing ? undoing.plan.links.map((l) => l.id) : []),
    live = all.filter(canUndo),
    last = all[all.length - 1],
    undone = all.filter((l) => l.status === 'undone').length;
  const later = S.links.filter((l) => l.seq >= all[0].seq && canUndo(l)),
    who =
      g.id === 'you' || told0(all[0])
        ? ''
        : all.every((l) => l.by === 'marley')
          ? 'Automatic, '
          : (S.proposals.find((p) => p.id === g.id) || {}).sure
            ? 'You asked for this '
            : 'You approved this ';
  return el(
    'div',
    { class: 'run' },
    el(
      'div',
      { class: 'runhead' },
      el('h3', {}, all[0].goal || 'Untitled'),
      el('span', { class: 'who' }, cap(`${who}${ago(last.at)}`)),
      el(
        'div',
        { class: 'acts' },
        live.length > 1
          ? el(
              'button',
              {
                class: 'act',
                'data-f': 'all',
                type: 'button',
                disabled: !!busy,
                onclick: () => plan(live.map((l) => l.id)),
              },
              'Undo all'
            )
          : '',
        later.length > live.length && live.length && S.links.length > 5
          ? el(
              'button',
              {
                class: 'act',
                'data-f': 'back',
                type: 'button',
                disabled: !!busy,
                onclick: () =>
                  plan(
                    later.map((l) => l.id),
                    'Undo this and everything after it?'
                  ),
              },
              'Undo back to here'
            )
          : ''
      )
    ),
    isOpen
      ? all.map((l, i) => [
          linkRow(l, falls.has(l.id), i),
          undoing && undoing.at === l.id ? undoing.box : '',
        ])
      : el(
          'button',
          {
            class: 'fold',
            type: 'button',
            'aria-expanded': 'false',
            onclick: () => {
              open.set(g.id + all[0].id, true);
              draw();
            },
          },
          el('div', { class: 'ring' }),
          `${cap(words(all.length, 'change'))}${undone ? `, ${word(undone)} undone` : ''}. `,
          el('span', { class: 'act' }, 'Show')
        )
  );
}
let olds = false;
function drawChain() {
  const g = runs(),
    many = olds ? 200 : 8;
  keyed($('chain'), [
    ...g
      .slice(0, many)
      .map((r, i) => [
        r.id + r.links[0].id,
        [
          r.links,
          i === 0,
          open.get(r.id),
          open.get(r.id + r.links[0].id),
          undoing && undoing.plan,
          busy,
          ago(r.links[r.links.length - 1].at),
          r.links.some((l) => fresh.has(l.id)),
          S.links.filter(canUndo).length > r.links.length,
        ],
        () => runBlock(r, i === 0),
      ]),
    ...(g.length > many
      ? [
          [
            'older',
            g.length,
            () =>
              el(
                'button',
                {
                  class: 'act',
                  type: 'button',
                  onclick: () => {
                    olds = true;
                    draw();
                  },
                },
                'Show older'
              ),
          ],
        ]
      : []),
  ]);
}
async function plan(ids, heading) {
  try {
    const p = await api('undo/plan', { ids });
    if (!p.links.length) return toast('That’s already undone.');
    const more = p.links.filter((l) => !l.asked).length,
      n = p.links.length - p.permanent.length,
      why = el('input', {
        type: 'text',
        id: 'why',
        autocomplete: 'off',
        placeholder: 'I’ll remember it for next time',
      });
    const go = (force) =>
      act('undo', async () => {
        if (why.value.trim() && ids.length === 1 && !force) {
          const d = await api('amend', { id: ids[0], why: why.value });
          undoing = null;
          return toast(d.said);
        }
        const d = (await api('undo', { ids, reason: why.value.trim(), force })).results,
          stuck = d.filter((x) => x.status === 'conflict'),
          bad = d.filter((x) => x.status === 'failed'),
          slipped = d.find((x) => x.slipped);
        undoing = null;
        fresh = new Set();
        if (bad.length)
          trouble(`${cap(words(bad.length, 'change'))} couldn’t be undone: ${bad[0].note}`);
        else if (stuck.length) {
          const w = S.links.find((l) => l.id === stuck[0].id);
          trouble('');
          toast(
            `Someone else has changed “${w ? w.what : 'this'}” since, so I left it alone.`,
            'Undo it anyway',
            () =>
              act('undo', async () => {
                await api('undo', { ids: stuck.map((x) => x.id), force: true });
                toast('Undone.');
              })
          );
        } else toast(slipped ? 'Undone. I’ll ask before doing that again.' : 'Undone.');
      });
    const box = el(
      'form',
      {
        class: 'confirm',
        onsubmit: (e) => {
          e.preventDefault();
          go(false);
        },
      },
      el('h3', {}, heading || (n === 1 && !more ? 'Undo this?' : `Undo ${words(n, 'change')}?`)),
      more
        ? el(
            'p',
            { class: 'why' },
            `${cap(words(more, 'other change'))} ${more === 1 ? 'relies' : 'rely'} on this, so ${more === 1 ? 'it goes' : 'they go'} too.`
          )
        : '',
      p.permanent.length
        ? el(
            'p',
            { class: 'flag' },
            `${cap(words(p.permanent.length, 'message'))} already sent can’t be taken back.`
          )
        : '',
      el('label', { for: 'why' }, 'Reason (optional)'),
      why,
      el(
        'div',
        { class: 'btns' },
        el('button', { class: 'btn main', disabled: !n }, 'Undo'),
        el(
          'button',
          {
            class: 'btn',
            type: 'button',
            onclick: () => {
              undoing = null;
              draw();
            },
          },
          'Cancel'
        )
      )
    );
    const at = ids[ids.length - 1],
      shown = S.links.some((l) => l.id === at);
    $('toast').hidden = true;
    undoing = { plan: p, at: shown ? at : p.links[0].id, box };
    const g = runs().find((r) => r.links.some((l) => l.id === undoing.at));
    if (g) open.set(g.id + g.links[0].id, true);
    draw();
    why.focus({ preventScroll: true });
    box.scrollIntoView({ block: 'nearest' });
  } catch (e) {
    trouble(e.message);
  }
}
const undoLast = () => {
  const g = runs().find((r) => r.links.some(canUndo));
  if (!g) return toast('There’s nothing to undo.');
  const l = g.id === 'you' ? g.links.filter(canUndo).slice(-1) : g.links.filter(canUndo);
  takeBack(
    l.map((x) => x.id),
    l.length === 1 ? `“${l[0].what}” undone.` : `${cap(words(l.length, 'change'))} undone.`
  );
};
const takeBack = (ids, said) =>
  act('undo', async () => {
    const d = (await api('undo', { ids })).results,
      bad = d.find((x) => x.status !== 'undone');
    bad
      ? toast(
          bad.status === 'conflict'
            ? 'Someone else has changed that since, so I left it alone.'
            : 'That couldn’t be undone.'
        )
      : toast(said || 'Undone.');
  });

const events = () => [...S.desk.event, ...((W && W.calendar) || [])];
const tickBox = (row, label, fields, text) =>
  el('button', {
    class: 'box',
    type: 'button',
    disabled: !!busy,
    'aria-label': label,
    onclick: (e) =>
      act('tick', async () => {
        const r = await api('do', { op: 'update', target: row.ref, fields });
        r.waiting
          ? toast(text)
          : toast(r.next ? `Done. Next one ${inText(r.next)}.` : text, 'Undo', () =>
              act('undo', () => api('undo', { ids: r.links || [r.link] }))
            );
      }),
  });
const opens = (kind, row, ...kids) =>
  el(
    'button',
    { class: 'open', type: 'button', title: 'Edit', onclick: () => thing(kind, row) },
    ...kids
  );

const longPast = (iso) =>
  new Date(iso + 'T12:00').toLocaleDateString([], { day: 'numeric', month: 'short' });
function drawPlugs() {
  $('plugs').hidden = S.home;
  keyed(
    $('connections'),
    S.connections.map((c) => [
      c.name,
      c,
      () =>
        el(
          'li',
          {},
          el('span', {}, c.name, el('small', {}, c.gives)),
          el(
            'span',
            { class: c.on ? 'good' : 'none' },
            c.on
              ? c.note || 'On'
              : c.setup
                ? el(
                    'a',
                    {
                      class: 'act',
                      href: c.setup,
                      target: '_blank',
                      rel: 'noreferrer',
                      'aria-label': `Set up ${c.name}`,
                    },
                    'Set up'
                  )
                : 'Off'
          )
        ),
    ])
  );
  $('jobsBox').hidden = !S.routines.length;
  keyed(
    $('jobs'),
    S.routines.map((r) => [
      r.id,
      r,
      () =>
        el(
          'li',
          {},
          el(
            'span',
            {},
            r.name,
            el(
              'small',
              {},
              r.trouble
                ? el('span', { class: 'flag' }, r.trouble)
                : r.next
                  ? `Every day at ${clock(r.next.slice(11, 16))}`
                  : ''
            )
          ),
          el(
            'button',
            {
              class: 'act',
              type: 'button',
              'aria-label': `Stop ${r.name}`,
              onclick: () => act('routine', () => api('routines/drop', { id: r.id })),
            },
            'Stop'
          )
        ),
    ])
  );
  const bell =
    'Notification' in window &&
    Notification.permission === 'default' &&
    S.desk.task.some((x) => !x.done && x.time);
  keyed(
    $('bell'),
    bell
      ? [
          [
            'b',
            0,
            () =>
              el(
                'button',
                {
                  class: 'act',
                  type: 'button',
                  onclick: async () => {
                    await Notification.requestPermission();
                    draw();
                  },
                },
                'Notify me when something’s due'
              ),
          ],
        ]
      : []
  );
}
function drawTrust() {
  const seen = new Set([
      'item',
      'task',
      'event',
      'bill',
      'person',
      'note',
      'thread',
      'draft',
      'email',
    ]),
    rows = [];
  for (const t of S.trust
    .filter(
      (t) =>
        (t.app !== 'files' &&
          seen.has(t.kind || t.key.split('/')[1]) &&
          t.key.endsWith('/create')) ||
        t.key === 'mail/thread/update' ||
        t.kept ||
        t.mode === 'do'
    )
    .filter((t) => t.app !== 'files' || t.kept))
    rows.push([
      t.key,
      [t, busy],
      () =>
        el(
          'div',
          { class: 'may' },
          el('span', {}, t.label),
          t.undo === 'clean'
            ? el(
                'div',
                { class: 'seg', role: 'group', 'aria-label': t.label },
                [
                  ['ask', 'Ask me'],
                  ['do', 'Automatic'],
                ].map(([m, l]) =>
                  el(
                    'button',
                    {
                      type: 'button',
                      'data-f': m,
                      'aria-pressed': String(t.mode === m),
                      disabled: !!busy,
                      onclick: () => act('trust', () => api('trust', { key: t.key, mode: m })),
                    },
                    l
                  )
                )
              )
            : el('small', {}, 'Always asks')
        ),
    ]);
  keyed($('trustRows'), rows);
}
function drawLessons() {
  const lesson = (t, s, go) =>
      el(
        'li',
        {},
        el('span', {}, t, s ? el('small', {}, s) : ''),
        el(
          'button',
          {
            class: 'act',
            type: 'button',
            'aria-label': `Remove ${t}`,
            onclick: () => act('forget', go),
          },
          'Remove'
        )
      ),
    gist = (t) => t.replace(/^[A-Z][^:“]{0,60}: /, '');
  keyed($('lessons'), [
    ...S.lessons
      .slice()
      .reverse()
      .map((r) => [
        r.id,
        r,
        () => lesson(r.say, `You said: “${r.why}”`, () => api('lessons/drop', { id: r.id })),
      ]),
    ...S.rules.map((r) => [
      r.id,
      r,
      () =>
        lesson(r.match, 'You asked me to leave this alone', () => api('rules/drop', { id: r.id })),
    ]),
    ...S.regrets
      .slice()
      .reverse()
      .slice(0, 6)
      .map((r) => [
        r.id,
        r,
        () =>
          lesson(
            gist(r.text),
            r.reason ? `You undid it: ${r.reason}` : 'You undid it, so I’ll check first',
            () => api('regrets/drop', { id: r.id })
          ),
      ]),
  ]);
}
function drawFoot() {
  const c = S.pinecone;
  $('foot').textContent = world
    ? ''
    : !c.connected
      ? 'Saved on this computer only.'
      : c.trouble
        ? 'The backup isn’t working right now. I’ll keep trying.'
        : c.online && c.copied >= S.head[0]
          ? 'Everything is saved and backed up.'
          : 'Saved. Backing up now.';
}
function drawApps() {
  if (!W) return;
  const names = {
      calendar: 'Calendar',
      mail: 'Inbox',
      letterbox: 'Marley’s inbox',
      github: 'GitHub',
      linear: 'Linear',
      discord: 'Discord',
    },
    next = new Map(),
    rows = [];
  $('meddle').hidden = !S.practice;
  $('apps').hidden = !Object.keys(W).some((a) => names[a] && W[a].length);
  for (const [app, list] of Object.entries(W)) {
    if (!names[app]) continue;
    const items = list.map((r) => {
      const sig = JSON.stringify(r),
        isNew = seenWorld && seenWorld.get(r.ref) !== sig;
      next.set(r.ref, sig);
      const extra =
        app === 'github'
          ? [r.labels.join(', '), r.comments ? count(r.comments, 'comment') : '']
              .filter(Boolean)
              .join('; ')
          : app === 'linear'
            ? r.state
            : r.kind === 'event'
              ? `${longDay(r.start)}, ${clock(r.start.slice(11))}${r.place ? `, ${r.place}` : ''}`
              : r.from
                ? r.from.replace(/<.*?>/, '')
                : r.channel
                  ? `#${r.channel}`
                  : '';
      return el(
        'li',
        { class: isNew ? 'new' : '' },
        r.title || r.text,
        extra ? el('small', {}, extra) : ''
      );
    });
    rows.push([
      app,
      list,
      () =>
        el(
          'div',
          {},
          el('h3', {}, names[app]),
          el('ul', {}, items.length ? items : el('li', { class: 'none' }, 'Empty'))
        ),
    ]);
  }
  keyed($('now'), rows);
  seenWorld = next;
}

function draw() {
  if (!S || signing) return;
  if (wants()) return void drawStart();
  drawNav();
  drawNeeds();
  drawOut();
  drawChain();
  drawToday();
  drawCalendar();
  drawLists();
  drawMoney();
  drawPlugs();
  drawTrust();
  drawLessons();
  drawFoot();
  drawApps();
  drawStart();
  drawPapers();
  drawAside();
  drawPlan();
  drawBrief();
  drawDid();
  drawScan();
  drawAi();
  drawMail();
  drawFirst();
  drawTown();
  drawInstall();
  drawCoach();
  document.body.classList.toggle('stopped', !!S.stopped);
  $('stop').textContent = S.stopped ? 'Resume' : 'Pause';
  $('stop').setAttribute('aria-label', S.stopped ? 'Resume Marley' : 'Pause Marley');
  $('paused').hidden = !S.stopped;
}
let turn = 0;
async function refresh() {
  const mine = ++turn;
  try {
    const [s, w] = await Promise.all([api('state'), api('world')]);
    if (mine !== turn) return;
    S = s;
    W = w;
    if (offline || queued.length) {
      if (queued.length) {
        queued.forEach((q) => apply(S, q));
        draw();
        return sendQueue();
      }
      setOffline(false);
    }
    if (lost) {
      lost = false;
      trouble('');
    }
    draw();
    keepState();
  } catch (e) {
    if (mine === turn && signing) return;
    if (mine === turn && e.signin) {
      S = null;
      return openSign('in', e.message);
    }
    if (mine === turn) {
      if (e.away && (S ? !wants() && !world : openKept())) {
        setOffline(true);
        return draw();
      }
      lost = true;
      if (S && !wants()) trouble(e.message);
      else if (!S) {
        $('first').replaceChildren(
          el(
            'main',
            { class: 'first' },
            el('div', { class: 'mark' }, 'Marley'),
            el('p', { class: 'big', role: 'alert' }, e.message)
          )
        );
        setTimeout(refresh, 3000);
      }
    }
  }
}
let lost = false;

function read(file) {
  return new Promise((ok, no) => {
    const r = new FileReader();
    r.onload = () => ok(r.result.slice(r.result.indexOf(',') + 1));
    r.onerror = () => no(Error('That file couldn’t be opened.'));
    r.readAsDataURL(file);
  });
}
async function shrink(file) {
  if (!/^image\//.test(file.type) || (file.size < 1.5e6 && /jpeg|png|webp/.test(file.type)))
    return [await read(file), file.type];
  try {
    const b = await createImageBitmap(file),
      k = Math.min(1, 2200 / Math.max(b.width, b.height)),
      c = el('canvas', { width: Math.round(b.width * k), height: Math.round(b.height * k) });
    c.getContext('2d').drawImage(b, 0, 0, c.width, c.height);
    return [c.toDataURL('image/jpeg', 0.85).split(',')[1], 'image/jpeg'];
  } catch {
    return [await read(file), file.type];
  }
}
const landed = async (p, how = {}) => {
  heardOf(p);
  if (p.receipt) {
    go('money');
    return toast(p.said);
  }
  if (!p.id && p.status === 'unsure') return trouble(p.said);
  if (p.meet) {
    if (scan) shutScan(false);
    return void (look = () => {
      go('today');
      scrollTo(0, 0);
    });
  }
  if (p.letter) {
    if (p.changes.length) go('today');
    return review(p, how.photo, how.sure);
  }
  if (p.money) {
    go('money');
    return p.changes.length
      ? toast(p.said, 'Check them', () => {
          bring(p.id);
          draw();
          const f = look;
          look = null;
          if (f) f();
        })
      : toast(p.said);
  }
  if (p.status === 'empty') return toast(p.said || 'There was nothing to add from that.');
  if (p.status === 'done') {
    fresh = new Set(p.results.map((r) => r.link));
    return toast(p.said || 'Done.', 'Undo', () => takeBack(p.results.map((r) => r.link)));
  }
  bring(p.id);
};
async function giveFiles(files) {
  if (bucketOpen()) return addTo(files);
  const list = [...files].slice(0, 6),
    eyes = (f) => Reader.can(f) && !(S.model && S.sees),
    look = list.find(eyes);
  if (look && !S.readers)
    return trouble(
      'Reading photos and PDFs isn’t set up on this server. Copy the words in instead.'
    );
  if (look) return check(look, list.length > 1 ? 'I’ll take these one at a time.' : '');
  act('give', async () => {
    for (const f of list) {
      toast(`Reading ${f.name}`);
      if (f.size > 2e7) throw Error(`${f.name} is too big. Try a photo of just the page you need.`);
      const [data, kind] = await shrink(f);
      await landed(await api('give', { name: f.name, data, kind }));
    }
    $('toast').hidden = $('toast').textContent.startsWith('Reading');
  });
}
const giveText = (text, name, how) =>
  act('give', async () => landed(await api('give', { name: name || 'Pasted', text }), how));
$('give').onclick = () => $('file').click();
wireHand();
$('toPhone').onclick = () =>
  act('phone', async () => {
    const r = await api('calendar', {});
    if (!r.count) return toast('There’s nothing coming up to add.');
    save(new Blob([r.text], { type: 'text/calendar' }), 'marley.ics');
    toast(
      `Saved a calendar file with ${words(r.count, 'thing')} in it. Open it to add ${r.count === 1 ? 'it' : 'them'} to your calendar, with reminders.`
    );
  });
$('file').onchange = () => {
  if ($('file').files.length) giveFiles($('file').files);
  $('file').value = '';
};
let depth = 0;
const carries = (e) => e.dataTransfer && [...e.dataTransfer.types].includes('Files');
addEventListener('dragenter', (e) => {
  if (carries(e)) {
    depth++;
    $('drop').hidden = false;
  }
});
addEventListener('dragleave', (e) => {
  if (carries(e) && --depth <= 0) {
    depth = 0;
    $('drop').hidden = true;
  }
});
addEventListener('dragover', (e) => {
  if (carries(e)) e.preventDefault();
});
addEventListener('drop', (e) => {
  if (carries(e)) {
    e.preventDefault();
    depth = 0;
    $('drop').hidden = true;
    giveFiles(e.dataTransfer.files);
  }
});
addEventListener('paste', (e) => {
  const el = document.activeElement,
    box = /INPUT|TEXTAREA/.test(el.tagName) && el.type !== 'checkbox',
    files = [...e.clipboardData.files],
    text = e.clipboardData.getData('text');
  if (files.length) {
    e.preventDefault();
    return giveFiles(files);
  }

  if ((!box || el.id === 'q') && (text.length > 160 || text.trim().includes('\n'))) {
    e.preventDefault();
    $('q').blur();
    giveText(text);
  }
});

const told = new Set();
function remind() {
  if (!S || !('Notification' in window) || Notification.permission !== 'granted') return;
  const t = dayOf(now()),
    clock = now().toTimeString().slice(0, 5);
  const soon = new Date(+now() + 30 * 6e4),
    upto = `${dayOf(soon)} ${soon.toTimeString().slice(0, 5)}`,
    at = `${t} ${clock}`;
  for (const [day, xs] of Object.entries(between(t, dayOf(soon))))
    for (const { row: e, at: from } of xs.filter((x) => x.kind === 'event' && x.at))
      if (`${day} ${from}` > at && `${day} ${from}` <= upto && !told.has(e.ref + day)) {
        told.add(e.ref + day);
        new Notification(e.title, {
          body: `Starts at ${hour(from)}${e.place ? `, ${e.place}` : ''}`,
          tag: e.ref,
        });
      }
  for (const x of S.desk.task) {
    if (
      !x.done &&
      x.time &&
      x.due === t &&
      x.time <= clock &&
      x.time >= `${String(Math.max(0, now().getHours() - 1)).padStart(2, '0')}:00` &&
      !told.has(x.ref + t)
    ) {
      told.add(x.ref + t);
      new Notification(x.title, { body: 'A reminder from Marley', tag: x.ref });
    }
  }
}
setInterval(remind, 20000);

let options = [],
  at = 0;
function build() {
  const q = $('q').value.trim(),
    low = q.toLowerCase(),
    hit = (t) => low.split(/\s+/).every((w) => t.toLowerCase().includes(w)),
    out = [],
    add = (group, label, note, run) => out.push({ group, label, note, run });
  if (q && asking(q)) add('', q, 'Look it up', () => find(q));
  if (q) add('', q, asking(q) ? 'Ask me to do it' : 'Press Return', () => ask({ goal: q }));
  const jobs = [
    ...S.recipes.map((r) => [r.name, r.say, () => ask({ recipe: r.id })]),
    ['Read a letter, photo or statement', 'Find dates, bills and things to do', () => hand()],
    [
      'Write a letter for me',
      'Cancel something, ask for a refund, report a problem',
      () => write(),
    ],
    ['Add to calendar', '', () => thing('event')],
    ['Add a to-do', '', () => thing('task')],
    ['Add a bill', '', () => thing('bill')],
    ['Record spending', '', () => thing('spend')],
    ['Add a birthday', '', () => thing('person')],
    ['Add a note', '', () => thing('note')],
  ];
  if (!q)
    TRY().forEach((t) =>
      add('Try saying', t, '', () => {
        $('q').value = t;
        build();
        show(true);
        $('q').focus();
        return true;
      })
    );
  jobs.filter((j) => !q || hit(`${j[0]} ${j[1]}`)).forEach((j) => add('Or choose', ...j));
  [['Undo the last thing', `${mac ? '⌘' : 'Ctrl '}Z`, undoLast]]
    .filter((a) => !q || hit(a[0]))
    .forEach((a) => add('Or choose', ...a));
  if (!q) return out;
  for (const k of ['event', 'task', 'item', 'bill', 'person', 'note'])
    S.desk[k]
      .filter((r) => !r.done && !r.got && !r.paid && hit(`${r.title || r.name} ${r.text || ''}`))
      .slice(0, 4)
      .forEach((r) => add('Found', r.title || r.name, LABEL[k], () => thing(k, r)));
  S.papers
    .filter((p) => hit(p.title))
    .slice(0, 4)
    .forEach((p) => add('Found', p.title, 'Letter', () => openPaper(p.id)));
  if (W)
    for (const [app, list] of Object.entries(W))
      if (Array.isArray(list) && app !== 'desk')
        list
          .filter((r) => hit(`${r.title || ''} ${r.text || ''}`))
          .slice(0, 4)
          .forEach((r) =>
            add('Found', r.title || r.text, (S.apps.find((a) => a.name === app) || {}).title, () =>
              r.start
                ? ((picked = r.start.slice(0, 10)), (showing = picked.slice(0, 7)), go('calendar'))
                : go('settings', () => $('apps').scrollIntoView())
            )
          );
  return out;
}
const TRY = () => [
  'Take the trash out every Tuesday',
  'Buy eggs, bread and paper towels',
  `Dentist on ${S.you.us ? 'March 9' : '9 March'} at 3pm`,
  `My passport expires on ${S.you.us ? 'May 3, 2029' : '3 May 2029'}`,
  `Spent ${S.you.us ? '$' : '£'}40 on groceries`,
  'Cancel my gym membership',
  'What’s on this week?',
];
function show(on) {
  if (on && coaching()) on = false;
  const m = $('menu');
  m.hidden = !on;
  $('q').setAttribute('aria-expanded', String(on));
  if (!on || !S) {
    $('q').removeAttribute('aria-activedescendant');
    return;
  }
  options = build();
  at = Math.min(at, options.length - 1);
  if (at < 0) at = 0;
  let group = '';
  const kids = [];
  options.forEach((o, i) => {
    if (o.group !== group) {
      group = o.group;
      kids.push(el('div', { class: 'group', role: 'presentation' }, group));
    }
    kids.push(
      el(
        'div',
        {
          class: 'opt',
          role: 'option',
          id: 'o' + i,
          'aria-selected': String(i === at),
          onpointerdown: (e) => {
            e.preventDefault();
            choose(i);
          },
          onpointermove: () => {
            if (at !== i) {
              at = i;
              mark();
            }
          },
        },
        el('span', {}, o.label),
        o.note ? el('small', {}, o.note) : ''
      )
    );
  });
  m.replaceChildren(...kids);
  mark();
}
function mark() {
  document
    .querySelectorAll('.opt')
    .forEach((o, i) => o.setAttribute('aria-selected', String(i === at)));
  const o = $('o' + at);
  if (o) {
    $('q').setAttribute('aria-activedescendant', o.id);
    o.scrollIntoView({ block: 'nearest' });
  }
}
function choose(i) {
  const o = options[i];
  if (!o) return;
  if (o.run() === true) return;
  $('q').value = '';
  $('q').blur();
  show(false);
}
const toggle = () =>
  act('stop', async () => {
    const was = S.stopped;
    await api(was ? 'go' : 'stop', {});
    toast(
      was ? 'Marley is running again.' : 'Paused. Nothing new will happen until you press Resume.'
    );
  });
$('q').onfocus = () => {
  at = 0;
  show(true);
};
$('q').onblur = () => show(false);
$('q').oninput = () => {
  at = 0;
  show(true);
  drawCoach();
};
$('q').onkeydown = (e) => {
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault();
    if ($('menu').hidden) return show(true);
    at = (at + (e.key === 'ArrowDown' ? 1 : -1) + options.length) % options.length;
    mark();
  } else if (e.key === 'Escape') {
    e.preventDefault();
    if ($('q').value) {
      $('q').value = '';
      show(true);
    } else $('q').blur();
  }
};
$('ask').onsubmit = (e) => {
  e.preventDefault();
  const t = $('q').value.trim();
  if (!S) return;
  if (!$('menu').hidden) return choose(at);
  if (t) {
    $('q').value = '';
    $('q').blur();
    asking(t) ? find(t) : ask({ goal: t });
  }
};
$('stop').onclick = $('resume').onclick = toggle;
$('ruleForm').onsubmit = (e) => {
  e.preventDefault();
  const t = $('rule').value.trim();
  if (t)
    act('rule', async () => {
      await api('rules', { match: t, say: `leave “${t}” alone`, stop: true });
      $('rule').value = '';
    });
};
$('meddle').onclick = () =>
  act('meddle', async () => {
    const r = await api('meddle', {});
    toast(
      `Your partner just added a place to “${r.title}”. Try undoing it, and I’ll check with you first.`
    );
  });
addEventListener('keydown', (e) => {
  const typing =
      /INPUT|TEXTAREA/.test(document.activeElement.tagName) &&
      document.activeElement.type !== 'checkbox',
    cmd = mac ? e.metaKey : e.ctrlKey;
  if (cmd && e.key.toLowerCase() === 'k') {
    e.preventDefault();
    $('q').focus();
    $('q').select();
  } else if (cmd && e.key === 'Enter' && !typing) {
    const b = $(scan ? 'scanFeet' : 'needs').querySelector(
      scan ? '.btn.main:not(:disabled)' : '.card .btn.main:not(:disabled)'
    );
    if (b) {
      e.preventDefault();
      b.click();
    }
  } else if (cmd && !e.shiftKey && e.key.toLowerCase() === 'z' && !typing) {
    e.preventDefault();
    undoLast();
  } else if (e.key === 'Escape' && (undoing || editing)) {
    e.preventDefault();
    undoing = editing = null;
    draw();
  }
});
const holder = ($('q').placeholder = matchMedia('(max-width:620px)').matches
  ? 'Ask me to do something'
  : 'Ask me to do something, or drop in a letter, photo or file');
for (const b of document.querySelectorAll('[data-add]')) b.onclick = () => thing(b.dataset.add);
$('share').onclick = async () => {
  const text = S.desk.item
    .filter((i) => !i.got)
    .map((i) => `• ${i.title}${i.for ? `, for ${i.for}` : ''}`)
    .join('\n');
  try {
    if (navigator.share && matchMedia('(pointer:coarse)').matches)
      await navigator.share({ title: 'Shopping list', text });
    else {
      await navigator.clipboard.writeText(text);
      toast('Shopping list copied.');
    }
  } catch {}
};
$('leave').onclick = (e) => {
  e.preventDefault();
  location.hash = '';
};
