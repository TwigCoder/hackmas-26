'use strict';

const opened = new Set();
const askCount = () =>
  S.reminders.length + S.ahead.length + (S.trust.some((t) => t.offer) ? 1 : 0) + waiting().length;
const btn_ = (t, run, main, about) =>
  el(
    'button',
    {
      class: `btn small${main ? ' main' : ''}`,
      type: 'button',
      disabled: !!busy,
      'aria-label': about ? `${t}: ${about}` : null,
      onclick: run,
    },
    t
  );
const need = (kind, title, note, side) =>
  el(
    'li',
    { class: `need k-${kind}` },
    icon(kind),
    el('div', {}, title, note ? el('small', {}, note) : ''),
    el('div', { class: 'side' }, side)
  );
const gotIt = (keys, later) =>
  act('told', async () => {
    await api('reminded', { keys, later });
    if (later) toast('I’ll remind you again tomorrow.');
  });
function reminderRow(r) {
  const x = S.desk[r.kind].find((x) => x.ref === r.ref),
    b = (t, run, main) => btn_(t, run, main, r.text),
    soon = r.stage === 'soon';
  const tick_ =
    x && ['bill', 'task'].includes(r.kind) && !soon
      ? b(
          r.kind === 'bill' ? 'Paid' : 'Done',
          () =>
            act('tick', async () => {
              const d = await api('do', {
                op: 'update',
                target: x.ref,
                fields: r.kind === 'bill' ? { paid: true } : { done: true },
              });
              toast(d.next ? `Done. Next one ${inText(d.next)}.` : 'Done.', 'Undo', () =>
                takeBack(d.links || [d.link])
              );
            }),
          true
        )
      : '';
  const move =
    r.kind === 'task' && x && !x.every && !soon
      ? b('Tomorrow', () =>
          act('tick', async () => {
            const d = await api('do', {
              op: 'update',
              target: x.ref,
              fields: { due: plus(dayOf(now()), 1) },
            });
            toast(`Moved “${x.title}” to tomorrow.`, 'Undo', () => takeBack([d.link]));
          })
        )
      : r.stage === 'late' && r.kind !== 'person'
        ? b('Tomorrow', () => gotIt([r.key], true))
        : '';
  return need(
    r.kind,
    x
      ? el('button', { class: 'open', type: 'button', onclick: () => thing(r.kind, x) }, r.text)
      : el('span', {}, r.text),
    r.note,
    [tick_, move, b('Got it', () => gotIt([r.key]))]
  );
}

const AHEAD = {
  weather: 'rain',
  clash: 'warn',
  ready: 'pack',
  diet: 'warn',
  gift: 'gift',
  price: 'price',
  twice: 'warn',
  budget: 'money',
  town: 'cloud',
};
const also_ = (r) => (r && r.also ? ` ${cap(r.also)}` : '');
function aheadRow(a) {
  const over = () => api('ahead/seen', { key: a.key }),
    run = (d) => {
      if (d.add)
        return act('ahead', async () => {
          const r = await api('do', { op: 'create', target: `desk:${d.add}`, fields: d.fields });
          await over();
          toast(
            d.add === 'task'
              ? `Added “${d.fields.title}” to your to-dos.`
              : `Added “${d.fields.title}” to your list.`,
            'Undo',
            () => takeBack([r.link])
          );
        });
      if (d.got)
        return act('ahead', async () => {
          const all = [];
          for (const ref of d.got)
            all.push((await api('do', { op: 'update', target: ref, fields: { got: true } })).link);
          toast('Ticked off.', 'Undo', () => takeBack(all));
        });
      if (d.set)
        return act('ahead', async () => {
          const r = await api('do', { op: 'update', target: d.set, fields: d.fields });
          toast(
            d.fields.start
              ? `Moved to ${longDay(d.fields.start.slice(0, 10))}.${also_(r)}`
              : 'Updated.',
            'Undo',
            () => takeBack(r.links || [r.link])
          );
        });
      if (d.write) return write('other', d.write);
      if (d.refund) return write('refund', d.refund);
      if (d.cancel) return write('cancel', d.cancel);
      if (d.go) return go(d.go);
      if (d.town)
        return go('settings', () => {
          const i = $('townSet').querySelector('input');
          if (i) {
            i.scrollIntoView({ block: 'center' });
            i.focus({ preventScroll: true });
          }
        });
      if (d.open) {
        const x = S.desk.event.find((e) => e.ref === d.open);
        x ? thing('event', x, null, a.day) : go('calendar', () => pickDay(a.day));
      }
    };
  const list = a.do.filter((d) => !d.write || S.ai.on),
    icon_ =
      a.kind === 'weather' && /storm/.test(a.text)
        ? 'storm'
        : a.kind === 'weather' && !/rain/.test(a.text)
          ? /snow|ice|freezing|like -|like [0-3]?\d°F|like -?\d°C/.test(a.text)
            ? 'snow'
            : /wind/.test(a.text)
              ? 'fog'
              : 'clear'
          : AHEAD[a.kind];
  return need(icon_, el('span', {}, a.text), a.note, [
    ...list.map((d, i) => btn_(d.label, () => run(d), !i && a.kind !== 'clash', a.text)),
    btn_('Got it', () => act('ahead', over), false, a.text),
  ]);
}
function askRow(p) {
  if (opened.has(p.id) || p.status === 'question') return el('li', { class: 'wide' }, card(p));
  const rest = left(p),
    names = rest.slice(0, 3).map(nameOf),
    n = rest.length,
    sure = rest.every((c) => c.op === 'create' && !c.unsure && !c.flags.some((f) => !f.soft)),
    why = rest.find((c) => c.unsure),
    all = n === 1 ? 'Add it' : `Add all ${n}`;
  const note =
      why && n === 1 ? why.unsure : `${names.join(', ')}${n > 3 ? ` and ${n - 3} more` : ''}`,
    look_ = (main) =>
      btn_(
        'Look',
        () => {
          opened.add(p.id);
          draw();
          const h = $('needList').querySelector(`[data-key="${CSS.escape(p.id)}"] h2`);
          if (h) {
            h.tabIndex = -1;
            h.focus({ preventScroll: true });
            h.scrollIntoView({ block: 'nearest' });
          }
        },
        main,
        p.goal
      );
  return need(
    p.letter ? 'letters' : 'lists',
    el('b', {}, p.goal.split('\n')[0]),
    note,
    sure
      ? [
          btn_(busy === 'commit' ? 'Adding' : all, () => approve(p, rest, 'Add'), true, p.goal),
          look_(),
        ]
      : look_(true)
  );
}
function drawNeeds() {
  const list = S.reminders,
    rows = list.slice(0, 8).map((r) => ['r' + r.key, [r, busy], () => reminderRow(r)]);
  for (const a of S.ahead) rows.push(['a' + a.key, [a, busy, S.ai.on], () => aheadRow(a)]);
  for (const p of waiting())
    if (!scan || p.id !== scan.id)
      rows.push([
        p.id,
        [
          p,
          opened.has(p.id),
          [...pick(p)],
          editing && editing.startsWith(p.id) ? editing : '',
          [...full].filter((f) => f.startsWith(p.id)),
          busy,
          S.stopped,
          S.routines.length,
        ],
        () => askRow(p),
      ]);
  for (const l of S.links.filter((l) => l.status === 'unsure'))
    rows.push([
      l.id,
      l,
      () =>
        need(
          'letters',
          el('b', {}, 'This may or may not have been sent'),
          `“${l.what}” was interrupted while it was being sent. I won’t risk sending it twice, so please check.`,
          ''
        ),
    ]);
  for (const t of S.trust.filter((t) => t.offer).slice(0, 1))
    rows.push([
      'offer-' + t.key,
      [t.key, busy],
      () =>
        need(
          'settings',
          el(
            'b',
            {},
            `Should I ${t.label.charAt(0).toLowerCase() + t.label.slice(1)} without asking?`
          ),
          'You’ve said yes five times in a row. You’d still see everything, and could still undo it.',
          [
            btn_(
              'Yes, go ahead',
              () =>
                act('trust', async () => {
                  await api('trust', { key: t.key, mode: 'do' });
                  toast(
                    'I’ll do those automatically from now on. You can change this in Settings.'
                  );
                }),
              true
            ),
            btn_('Keep asking', () =>
              act('trust', () => api('trust', { key: t.key, mode: 'later' }))
            ),
          ]
        ),
    ]);
  if (list.length > 8)
    rows.push([
      'more',
      list.length,
      () =>
        el(
          'li',
          { class: 'none' },
          `And ${words(list.length - 8, 'more reminder')} once you’ve been through these.`
        ),
    ]);
  $('needs').hidden = !rows.length;
  keyed($('needList'), rows);
  keyed(
    $('needAll'),
    list.length > 2
      ? [
          [
            'a',
            [list, busy],
            () =>
              el(
                'button',
                {
                  class: 'act',
                  type: 'button',
                  disabled: !!busy,
                  onclick: () => gotIt(list.map((r) => r.key)),
                },
                'Clear the reminders'
              ),
          ],
        ]
      : []
  );
}

const alone = () =>
  S.links.filter(
    (l) =>
      l.by === 'marley' &&
      l.at > Math.max(Number(store.get(seenKey()) || 0), now() / 1000 - 86400) &&
      (l.status === 'done' || (showDid && cutStates.includes(l.status)))
  );
let showDid = false;
const PLACE = {
  event: 'your calendar',
  task: 'your to-dos',
  bill: 'your bills',
  item: 'your shopping list',
  person: 'your birthdays',
  note: 'your notes',
  spend: 'your spending',
};
const didWhat = (l) =>
  l.kind === 'thread'
    ? `${l.text.replace(/^Archive the email/, 'Moved the email')} out of the inbox and into the archive`
    : l.op === 'create' && PLACE[l.kind]
      ? `Added “${l.what}” to ${PLACE[l.kind]}`
      : l.op === 'create'
        ? l.text
        : `${did(l)}“${l.what}”`;
const didWhy = (l) =>
  /^It says: /.test(l.why) ? `The letter says: “${l.why.slice(9).replace(/\.$/, '')}”` : l.why;
function summed(list) {
  if (list.length === 1) return didWhat(list[0]);
  const from = [
      ...new Set(
        list
          .filter((l) => l.op === 'create')
          .map((l) => (S.proposals.find((p) => p.id === l.run) || {}).letter && l.goal)
          .filter(Boolean)
      ),
    ],
    n = words(list.length, 'thing');
  return list.every((l) => l.op === 'create') && from.length && from.length < 3
    ? `Added ${n} from ${from.map((f) => `“${f}”`).join(' and ')}`
    : `Took care of ${n}`;
}

let amending = null;
const LIKELY = {
  item: 'We already have one',
  task: 'I’ve already done this',
  event: 'We can’t go to this',
  bill: 'I’ve already paid this',
};
function amend(l) {
  const why = el('textarea', {
      rows: '2',
      id: 'amendWhy',
      maxlength: '400',
      placeholder:
        l.kind === 'thread'
          ? 'I like hearing from this shop'
          : l.kind === 'item'
            ? 'We already have one'
            : 'We pay this one automatically',
    }),
    wrong = el('p', { class: 'flag', role: 'alert', hidden: true }),
    yes = el('button', { class: 'btn main' }, 'Fix it and remember');
  const box = el(
    'form',
    {
      class: 'amend',
      onsubmit: async (e) => {
        e.preventDefault();
        if (why.value.trim().length < 3) {
          wrong.textContent = 'Tell me why first, so I know for next time.';
          wrong.hidden = false;
          return why.focus();
        }
        yes.disabled = true;
        yes.textContent = 'Working on it';
        try {
          const d = await api('amend', { id: l.id, why: why.value });
          amending = null;
          await refresh();
          if (scan) return;
          toast(d.said, d.lesson ? 'See what I’ve learned' : '', () =>
            go('settings', () => $('learnedBox').scrollIntoView({ block: 'center' }))
          );
        } catch (x) {
          wrong.textContent = x.message;
          wrong.hidden = false;
          yes.disabled = false;
          yes.textContent = 'Fix it and remember';
        }
      },
    },
    el('label', { for: 'amendWhy' }, 'Why was this wrong?'),
    why,
    tourAt() != null && LIKELY[l.kind]
      ? el(
          'button',
          {
            class: 'btn small',
            type: 'button',
            onclick: () => {
              why.value = LIKELY[l.kind];
              yes.focus();
            },
          },
          `“${LIKELY[l.kind]}”`
        )
      : '',
    el('p', { class: 'hint' }, 'I’ll undo it or correct it, and remember your reason next time.'),
    wrong,
    el(
      'div',
      { class: 'go' },
      yes,
      el(
        'button',
        {
          class: 'btn',
          type: 'button',
          onclick: () => {
            amending = null;
            takeBack([l.id], `“${l.what}” undone.`);
          },
        },
        'Undo without remembering'
      ),
      el(
        'button',
        {
          class: 'act',
          type: 'button',
          onclick: () => {
            amending = null;
            draw();
          },
        },
        'Cancel'
      )
    )
  );
  amending = { id: l.id, box };
  draw();
  why.focus({ preventScroll: true });
  box.scrollIntoView({ block: 'nearest' });
}
const amendBtn = (l) =>
  el(
    'button',
    {
      class: 'act',
      type: 'button',
      disabled: !!busy,
      'aria-label': `Amend ${l.what}`,
      'aria-expanded': String(!!amending && amending.id === l.id),
      onclick: () => amend(l),
    },
    'Amend'
  );
const learnt = (l) =>
  S.lessons
    .filter((x) => x.link === l.id)
    .map((x) => el('div', { class: 'good' }, `I’ll remember: ${x.say}`));
const rowOf = (l) =>
  FIELDS[l.kind] && S.desk[l.kind] && S.desk[l.kind].find((x) => x.ref === l.ref);
function drawDid() {
  const list = alone(),
    done = list.filter((l) => l.status === 'done');
  if (!done.length && !showDid) return keyed($('did'), []);
  const row = (l) => {
    const mine = rowOf(l),
      name = didWhat(l),
      more = mine ? details({}, { kind: l.kind, op: 'create', app: 'desk', fields: mine }) : [];
    return el(
      'li',
      {},
      el('span', { class: 'app' }, LABEL[l.kind] || l.app),
      el(
        'div',
        {},
        mine && l.status === 'done'
          ? el(
              'button',
              { class: 'open', type: 'button', onclick: () => thing(l.kind, mine) },
              name
            )
          : el('b', {}, name),
        more.length ? el('div', { class: 'more' }, more) : '',
        l.why ? el('small', {}, didWhy(l)) : '',
        learnt(l)
      ),
      l.status === 'done'
        ? canUndo(l)
          ? amendBtn(l)
          : el('span', {})
        : el('span', { class: 'state' }, 'Undone'),
      amending && amending.id === l.id && !scan ? amending.box : ''
    );
  };
  const flip = () => {
    showDid = !showDid;
    draw();
    if (showDid) {
      const h = $('did').querySelector('h2');
      if (h) h.focus({ preventScroll: true });
    }
  };
  keyed(
    $('did'),
    !showDid
      ? [
          [
            'line',
            [done, busy],
            () =>
              el(
                'div',
                { class: 'handled' },
                icon('task'),
                el('p', {}, `${summed(done)}.`),
                el(
                  'button',
                  { class: 'act', type: 'button', 'aria-expanded': 'false', onclick: flip },
                  done.length === 1 ? 'Look' : 'See what'
                )
              ),
          ],
        ]
      : [
          [
            'did',
            [list, busy, S.desk, S.lessons, amending && amending.id, !!scan],
            () =>
              el(
                'article',
                { class: 'card' },
                el(
                  'div',
                  { class: 'top' },
                  el('h2', { tabindex: '-1' }, 'Handled for you'),
                  el('p', {}, 'If something’s wrong, press Amend and tell me why.')
                ),
                el('ul', { class: 'didlist' }, list.map(row)),
                el(
                  'div',
                  { class: 'feet' },
                  el(
                    'button',
                    {
                      class: 'btn',
                      type: 'button',
                      onclick: () => {
                        store.set(seenKey(), String(Math.max(...list.map((l) => l.at))));
                        showDid = false;
                        draw();
                      },
                    },
                    'Got it'
                  ),
                  el('button', { class: 'act', type: 'button', onclick: flip }, 'Show less')
                )
              ),
          ],
        ]
  );
}

function drawBrief() {
  const h = now().getHours(),
    who = S.you.name ? `, ${S.you.name}` : '',
    parts = [
      `${h >= 5 && h < 12 ? 'Good morning' : h >= 12 && h < 18 ? 'Good afternoon' : 'Good evening'}${who}. `,
    ],
    to = (text, run) => el('button', { type: 'button', onclick: run }, text),
    n = askCount(),
    touring = tourAt(),
    t = dayOf(now()),
    clock_ = now().toTimeString().slice(0, 5);
  if (S.stopped) parts.push('Marley is paused. Nothing will change until you press Resume.');
  else if (touring === 0) ((parts[0] = `Welcome${who}. `), 0);
  else if (touring === TOUR_END) 0;
  else {
    const born = S.reminders.filter((r) => r.kind === 'person' && r.stage === 'day');
    if (born.length) parts.push(born.map((r) => r.text.split('.')[0]).join('. ') + '. ');
    if (n) parts.push(`${cap(words(n, 'thing'))} ${n === 1 ? 'needs' : 'need'} you.`);
    else {
      const e = Object.entries(between(t, plus(t, 7)))
          .sort((a, b) => (a[0] < b[0] ? -1 : 1))
          .flatMap(([d, xs]) =>
            xs
              .filter((x) => x.kind === 'event' && !x.more && (d > t || !x.at || x.at >= clock_))
              .map((x) => ({ title: x.title, start: `${d} ${x.at}` }))
          )[0],
        day = e && dayName(e.start),
        at_ = e && e.start.slice(11);
      parts.push('You’re all caught up.');
      if (e)
        parts.push(
          ' Next is ',
          to(e.title, () => {
            picked = e.start.slice(0, 10);
            showing = picked.slice(0, 7);
            go('calendar');
          }),
          `, ${{ Today: 'today', Tomorrow: 'tomorrow' }[day] || (/day$/.test(day) ? `on ${day}` : day)}${at_ ? ` at ${clock(at_)}` : ''}.`
        );
    }
  }
  const sig = parts.map((p) => p.textContent || p).join('');
  if ($('line')._sig !== sig) {
    $('line')._sig = sig;
    $('line').replaceChildren(...parts);
  }
  $('practice').hidden = !S.practice;
  document.title = (n && !S.stopped ? `(${n}) ` : '') + 'Marley';
}

const gotLink = (p, n) => {
  const r = (p.results || []).find((x) => x.n === n && x.status === 'done');
  return r && S.links.find((l) => l.id === r.link);
};
function drawScan() {
  if (!scan) return;
  const p = live(),
    { marks, shown } = scan,
    reading = shown < marks.length,
    open_ = ['waiting', 'partly'].includes(p.status),
    rest = open_ ? left(p) : [],
    set = open_ ? pick(p) : new Set(),
    place = (c) => {
      const i = marks.findIndex((m) => m.ns.includes(c.n));
      return i < 0 ? marks.length : i;
    };
  const past = [],
    fullDate = (iso) =>
      new Date(iso.slice(0, 10) + 'T12:00').toLocaleDateString([], {
        month: 'long',
        day: 'numeric',
        year: 'numeric',
      });
  const isLeft = (c) => rest.includes(c),
    all = p.changes
      .slice()
      .sort((a, b) => (reading ? 0 : isLeft(b) - isLeft(a)) || place(a) - place(b) || a.n - b.n),
    rows = all.filter((c) => !reading || place(c) < shown),
    chosen = rest.filter((c) => set.has(c.n)),
    n = chosen.length,
    done = p.changes.length - rest.length;
  const alive = (c) =>
      isLeft(c) ? set.has(c.n) : (gotLink(p, c.n) || { status: 'done' }).status === 'done',
    touring = tourAt() != null;
  marks.forEach((m, i) => {
    m.el.className =
      (i < shown ? 'on' : '') +
      (p.changes.some((c) => m.ns.includes(c.n) && alive(c)) ? '' : ' off') +
      (editing && m.ns.some((x) => editing === `${p.id}-${x}`) ? ' at' : '');
    m.el.tabIndex = i < shown ? 0 : -1;
  });
  $('scanSaid').textContent =
    !p.changes.length && !scan.photo
      ? p.said
      : reading
        ? shown
          ? `Found ${words(rows.length, 'thing')} so far`
          : scan.photo
            ? 'Reading your photo'
            : 'Reading your letter'
        : !p.changes.length
          ? p.said || 'There was nothing to add from that.'
          : !rest.length
            ? p.back
              ? 'Done.'
              : `Added ${words(done, 'thing')}`
            : done
              ? `Added ${word(done)}. ${cap(word(rest.length))} ${rest.length === 1 ? 'needs' : 'need'} a look.`
              : p.said || `Found ${words(rest.length, 'thing')}`;
  $('scan').classList.toggle('scam', !!p.scam);
  $('scanGist').textContent = reading ? '' : (p.letter && p.letter.gist) || '';
  $('scanGist').hidden = !$('scanGist').textContent;
  $('scanNote').textContent =
    scan.sure < 75 ? 'Parts of this photo were hard to read, so check the dates and amounts.' : '';
  $('scanNote').hidden = reading || !(scan.sure < 75);
  const fixed = p.changes.some(
    (c) =>
      (gotLink(p, c.n) || {}).status === 'undone' ||
      S.lessons.some((x) => x.link === (gotLink(p, c.n) || {}).id)
  );
  $('scanTip').textContent =
    p.letter && /electric/i.test(p.letter.title)
      ? 'This bill is much higher than last time, so Marley is checking with you first. You can add it, change it or leave it out.'
      : fixed
        ? 'Marley will remember that for next time. Press Done to close this.'
        : p.changes.some((c) => /sunscreen/i.test(nameOf(c)) && gotLink(p, c.n))
          ? 'Say they already have sunscreen at home. Press Amend next to it to tell Marley.'
          : 'If something here is wrong, press Amend next to it.';
  $('scanTip').hidden = !touring || reading || !p.changes.length;
  const plain = (c) => {
    const l = gotLink(p, c.n),
      x = l && rowOf(l),
      gone = l && l.status !== 'done',
      d = details(p, { ...c, op: 'create', after: null, before: null, fields: x || c.fields });
    return el(
      'div',
      { class: `row plain${gone ? ' gone' : ''}` },
      el('span', { class: 'app' }, c.kind === 'item' ? 'To bring' : LABEL[c.kind]),
      el(
        'div',
        { class: 'body' },
        el('b', {}, x ? x.title || x.name : nameOf(c)),
        d.length ? el('div', { class: 'diff' }, d) : '',
        l ? learnt(l) : ''
      ),
      el(
        'div',
        { class: 'side' },
        gone
          ? el('span', { class: 'state' }, 'Taken off')
          : [el('span', { class: 'added' }, 'Added'), l && canUndo(l) ? amendBtn(l) : '']
      ),
      amending && l && amending.id === l.id ? amending.box : ''
    );
  };
  keyed(
    $('scanRows'),
    rows.map((c) => {
      const l = gotLink(p, c.n);
      return [
        `s${c.n}`,
        isLeft(c)
          ? [c, set.has(c.n), editing === `${p.id}-${c.n}`, busy, full.has(`${p.id}-${c.n}`)]
          : [
              'in',
              c,
              l,
              l && rowOf(l),
              busy,
              l && amending && amending.id === l.id,
              S.lessons.length,
            ],
        () => (isLeft(c) ? change(p, { ...c, why: '' }, set, null) : plain(c)),
      ];
    })
  );

  if (!reading)
    for (const c of p.gone || []) {
      const x =
        S.desk[c.kind] &&
        S.desk[c.kind].find(
          (x) =>
            x.title === c.fields.title && (x.due || x.start) === (c.fields.due || c.fields.start)
        );
      past.push([
        `g${c.n}`,
        [c, !!x, busy],
        () =>
          el(
            'div',
            { class: 'row plain' },
            el('span', { class: 'app' }, LABEL[c.kind]),
            el(
              'div',
              { class: 'body' },
              el('b', {}, c.fields.title),
              el('div', { class: 'diff' }, `${fullDate(c.fields.due || c.fields.start)} has passed`)
            ),
            el(
              'div',
              { class: 'side' },
              x
                ? el('span', { class: 'added' }, 'Added')
                : el(
                    'button',
                    {
                      class: 'act',
                      type: 'button',
                      disabled: !!busy,
                      onclick: () =>
                        act('gone', () =>
                          api('do', { op: 'create', target: `desk:${c.kind}`, fields: c.fields })
                        ),
                    },
                    'Add anyway'
                  )
            )
          ),
      ]);
    }
  if (!reading && p.back)
    past.push([
      'back',
      p.back,
      () =>
        el(
          'div',
          { class: 'back2' },
          el('p', { class: 'hint' }, 'A reply you could send'),
          el('p', {}, p.back),
          el(
            'button',
            { class: 'act', type: 'button', onclick: () => copyIt(p.back, 'Copied.')() },
            'Copy it'
          )
        ),
    ]);
  keyed($('scanGone'), past);
  const does = rest.every((c) => c.op === 'create')
    ? 'Add'
    : rest.every((c) => c.op === 'remove')
      ? 'Take off'
      : 'Change';
  const btn = (t, run, main) =>
    el(
      'button',
      {
        class: main ? 'btn main' : 'btn',
        type: 'button',
        'data-f': main ? 'go' : t,
        disabled: !!busy || !!(main && rest.length && !reading && (!n || S.stopped)),
        onclick: run,
      },
      t
    );
  keyed($('scanFeet'), [
    [
      'f',
      [reading, [...set], rest.length, busy, S.stopped, p.seal],
      () =>
        el(
          'div',
          { class: 'go' },
          reading
            ? btn('Skip ahead', showAll)
            : p.scam
              ? [
                  btn('Done', () => shutScan(), true),
                  btn('It’s real, read it', () =>
                    act('give', async () => {
                      const r = await api('give', {
                        name: p.letter.title,
                        text: p.letter.text,
                        real: true,
                      });
                      shutScan();
                      await landed(r);
                    })
                  ),
                ]
              : rest.length
                ? [
                    p.busy && p.letter
                      ? btn('Read it again', () =>
                          act('give', async () => {
                            await api('dismiss', { id: p.id });
                            shutScan(false);
                            await landed(
                              await api('give', { name: p.letter.title, text: p.letter.text })
                            );
                          })
                        )
                      : '',
                    btn(
                      busy === 'commit'
                        ? 'Working'
                        : !n
                          ? 'Nothing ticked'
                          : n === 1
                            ? `${does} it`
                            : n === rest.length && !done
                              ? `${does} all ${n}`
                              : `${does} ${n}`,
                      () => approve(p, chosen, does === 'Add' ? 'Add' : 'Approve'),
                      true
                    ),
                    btn('Decide later', () => shutScan()),
                    el(
                      'button',
                      {
                        class: 'act',
                        type: 'button',
                        disabled: !!busy,
                        onclick: () =>
                          act('dismiss', async () => {
                            await api('dismiss', { id: p.id });
                            shutScan(false);
                            toast(done ? 'Left out.' : 'Dismissed.');
                          }),
                      },
                      done ? 'Leave it out' : 'Dismiss'
                    ),
                  ]
                : btn('Done', () => shutScan(false), true)
        ),
    ],
  ]);
  $('scanFeet').hidden = !!editing || !!amending;
  $('scanFix').hidden = reading || scan.fixing || done > 0 || (!open_ && p.status !== 'empty');
  $('scanText').hidden = scan.fixing;
  $('scanWords').hidden = !scan.fixing;
}
