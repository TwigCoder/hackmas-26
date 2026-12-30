'use strict';

let asking_ = null,
  learnt_ = [],
  planWrong = '';
const given_ = new Map();
const heardOf = (r) => {
  if (r && r.learned && r.learned.length) learnt_ = r.learned;
};
const whose = (w) => (w === 'You' ? 'You' : w);
function askForm(f, goal, had, done) {
  const key_ = `${f.what}|${goal}|${f.fields.map((x) => x.id + x.label).join()}`;
  had = given_.get(key_) || had;
  const picked = Object.fromEntries(
      f.fields.map((x) => [x.id, String((had || {})[x.id] ?? x.value ?? '')])
    ),
    id = (n) => `q-${f.what}-${n}`,
    keep = el('input', { type: 'checkbox', id: id('keep'), checked: true });
  const one = (x) => {
    const box = el('div', { class: 'opts', role: 'radiogroup', 'aria-labelledby': id(x.id) }),
      opts = x.options.map((o) => (Array.isArray(o) ? o : [o, o])),
      own = el('input', {
        type: 'text',
        'aria-label': `${x.label}, something else`,
        placeholder: 'Something else',
        maxlength: '80',
      });
    const set = (v) => {
      picked[x.id] = v;
      [...box.querySelectorAll('[role=radio]')].forEach((b) =>
        b.setAttribute('aria-checked', String(b.dataset.v === v))
      );
    };
    box.append(
      ...opts.map(([v, t]) =>
        el(
          'button',
          {
            type: 'button',
            role: 'radio',
            'data-v': v,
            'aria-checked': String(picked[x.id] === v),
            onclick: () => {
              set(v);
              own.value = '';
            },
          },
          t
        )
      )
    );
    if (picked[x.id] && !opts.some(([v]) => v === picked[x.id])) own.value = picked[x.id];
    own.oninput = () => set(own.value.trim());
    if (f.what === 'meals' && x.id === 'days')
      return el('div', { class: 'q' }, el('p', { id: id(x.id) }, x.label), box);
    own.hidden = !own.value;
    const more = el(
      'button',
      {
        type: 'button',
        class: 'other',
        'aria-expanded': String(!own.hidden),
        onclick: () => {
          own.hidden = false;
          more.setAttribute('aria-expanded', 'true');
          own.focus();
        },
      },
      'Other'
    );
    return el(
      'div',
      { class: 'q' },
      el('p', { id: id(x.id) }, x.label),
      el('div', { class: 'optrow' }, box, more),
      own
    );
  };
  const text = (x) => {
    const i = el('input', {
      type: 'text',
      id: id(x.id),
      placeholder: x.hint || '',
      maxlength: '120',
    });
    i.value = picked[x.id];
    i.oninput = () => {
      picked[x.id] = i.value.trim();
    };
    return el('div', { class: 'q' }, el('label', { for: id(x.id) }, x.label), i);
  };
  given_.set(key_, picked);
  if (given_.size > 12) given_.delete(given_.keys().next().value);
  const whole = el(
    'form',
    {
      class: 'qform',
      'aria-busy': busy === 'plan' ? 'true' : null,
      onsubmit: (e) => {
        e.preventDefault();
        done(picked, keep.checked);
      },
    },
    f.fields.map((x) => (x.kind === 'text' ? text(x) : one(x))),
    f.remembers ? el('label', { class: 'keep' }, keep, ' Remember this for next time') : '',
    el(
      'div',
      { class: 'go' },
      el(
        'button',
        { class: 'btn main', disabled: !!busy },
        busy === 'plan'
          ? 'Working on it'
          : ['meals', 'scheme', 'meet'].includes(f.what)
            ? 'Plan it'
            : 'Update it'
      ),
      el(
        'button',
        {
          class: 'act',
          type: 'button',
          onclick: () => {
            given_.delete(key_);
            asking_ = null;
            draw();
          },
        },
        'Cancel'
      )
    )
  );
  if (busy === 'plan')
    whole.querySelectorAll('button,input').forEach((x) => {
      x.disabled = true;
    });
  return whole;
}
const answerForm = (f, goal, instead) => (a, remember) =>
  act('plan', async () => {
    const labels =
        f.what === 'meals'
          ? a
          : Object.fromEntries(f.fields.filter((x) => a[x.id]).map((x) => [x.label, a[x.id]])),
      r = await api('plan', {
        what: f.what,
        meal: f.meal,
        from: f.from,
        goal,
        answers: labels,
        remember,
        instead,
      });
    asking_ = null;
    heardOf(r);
    r.status
      ? await outcome(r)
      : toast(r.said || 'Changed.', r.links && r.links.length ? 'Undo' : null, () =>
          takeBack(r.links)
        );
  });
const planDo = (say) =>
  act('plan', async () => {
    planWrong = '';
    try {
      const r = await api('revise', { say });
      heardOf(r);
      toast(r.said || 'Changed.', r.links && r.links.length ? 'Undo' : null, () =>
        takeBack(r.links)
      );
    } catch (e) {
      planWrong = e.message;
    }
  });
function planCard(p) {
  const live = p.rows
      .map((r) => ({ ...r, x: (S.desk[r.kind] || []).find((y) => y.ref === r.ref) }))
      .filter((r) => r.x),
    box = el('input', {
      type: 'text',
      'data-f': 'planbox',
      'aria-label': 'Change the plan',
      placeholder:
        p.form && p.form.what === 'meals'
          ? 'Swap Tuesday, no tofu, make it for 3'
          : 'Move it a day later, add a cake, drop the last one',
      maxlength: '500',
    });
  const events = live
      .filter((r) => r.kind === 'event')
      .sort((a, b) => (a.x.start < b.x.start ? -1 : 1)),
    rest = live
      .filter((r) => !['event', 'item'].includes(r.kind))
      .sort((a, b) => ((a.x.due || '~') < (b.x.due || '~') ? -1 : 1)),
    items = live.filter((r) => r.kind === 'item');
  const off = (r) =>
    el(
      'button',
      {
        class: 'act',
        type: 'button',
        'aria-label': `Take off ${r.x.title}`,
        disabled: !!busy,
        onclick: () =>
          act('undo', async () => {
            await api('do', { op: 'remove', target: r.ref, fields: {} });
          }),
      },
      'Take off'
    );
  const row = (r) =>
    el(
      'li',
      {},
      el(
        'div',
        {},
        opens(r.kind, r.x, r.x.title.replace(/^(Lunch|Dinner|Breakfast): /, '')),
        r.x.notes
          ? el(
              'details',
              { class: 'where' },
              el('summary', {}, (r.x.notes.match(/^\d+ minutes/) || ['Details'])[0]),
              el('p', { class: 'steps' }, r.x.notes.replace(/^\d+ minutes\n?/, ''))
            )
          : ''
      ),
      el(
        'span',
        { class: 'none' },
        r.kind === 'event'
          ? `${longDay(r.x.start.slice(0, 10))}${r.x.allday ? '' : ' ' + clock(r.x.start.slice(11))}`
          : r.x.due
            ? longDay(r.x.due)
            : r.kind === 'bill'
              ? cash(r.x)
              : ''
      ),
      off(r)
    );
  return el(
    'article',
    { class: 'card answered plan' },
    el(
      'div',
      { class: 'top' },
      el('p', {}, p.goal.split('\n')[0]),
      el(
        'blockquote',
        {},
        p.said && !/^Here’s/.test(p.said) ? `Done. ${p.said}` : 'Done. It’s all in place.'
      ),
      p.assumed ? el('p', {}, p.assumed) : '',
      p.unsure.length
        ? el(
            'ul',
            { class: 'unsure' },
            p.unsure.map((u) => el('li', {}, u))
          )
        : '',
      (p.checked || []).length
        ? el(
            'div',
            { class: 'checked' },
            el('h3', {}, 'What I checked'),
            el(
              'ul',
              {},
              p.checked.map((c) => el('li', {}, c))
            )
          )
        : '',
      events.length ? el('ul', { class: 'prows' }, events.map(row)) : '',
      rest.length ? el('ul', { class: 'prows' }, rest.map(row)) : '',
      items.length
        ? el(
            'details',
            { class: 'where shop' },
            el(
              'summary',
              {},
              `Shopping, ${items.length} ${items.length === 1 ? 'thing' : 'things'}`
            ),
            el(
              'button',
              { class: 'act', type: 'button', onclick: () => go('shopping') },
              'Open the shopping list'
            ),
            el(
              'ul',
              { class: 'prows' },
              items.map((r) =>
                el(
                  'li',
                  {},
                  el('div', {}, r.x.title, r.x.for ? el('small', {}, r.x.for) : ''),
                  el('span', {}),
                  off(r)
                )
              )
            )
          )
        : '',
      el(
        'form',
        {
          class: 'inline change',
          onsubmit: (e) => {
            e.preventDefault();
            const t = box.value.trim();
            if (t) planDo(t);
            else box.focus();
          },
        },
        box,
        el(
          'button',
          { class: 'btn', disabled: !!busy },
          busy === 'plan' ? 'Changing it' : 'Change it'
        )
      ),
      planWrong ? el('p', { class: 'flag', role: 'alert' }, planWrong) : '',
      p.form
        ? el(
            'details',
            { class: 'where' },
            el('summary', {}, p.form.what === 'meals' ? 'Change the answers' : p.form.title),
            askForm(p.form, p.goal, null, answerForm(p.form, p.goal, p.form.what === 'meals'))
          )
        : ''
    ),
    el(
      'div',
      { class: 'feet' },
      el(
        'button',
        {
          class: 'btn small',
          type: 'button',
          disabled: !!busy,
          onclick: () => act('plan', () => api('plan/close', {})),
        },
        'Looks good'
      ),
      el(
        'button',
        {
          class: 'act',
          type: 'button',
          disabled: !!busy,
          onclick: () =>
            act('plan', async () => {
              await api('plan/undo', {});
              toast('Taken back.');
            }),
        },
        'Undo all of it'
      )
    )
  );
}
function drawPlan() {
  const rows = [];
  if (learnt_.length)
    rows.push([
      'l',
      [learnt_, busy],
      () =>
        el(
          'div',
          { class: 'learnt' },
          learnt_.map((f) =>
            el(
              'p',
              {},
              'I’ll remember: ',
              el('b', {}, `${whose(f.who)}: ${f.said}`),
              ' ',
              el(
                'button',
                {
                  class: 'act',
                  type: 'button',
                  disabled: !!busy,
                  onclick: () =>
                    act('fact', async () => {
                      await api('facts/drop', { id: f.id });
                      learnt_ = learnt_.filter((x) => x.id !== f.id);
                    }),
                },
                'Forget it'
              )
            )
          ),
          el(
            'button',
            {
              class: 'act',
              type: 'button',
              onclick: () => {
                learnt_ = [];
                draw();
              },
            },
            'OK'
          )
        ),
    ]);
  if (asking_)
    rows.push([
      'q',
      [asking_, busy],
      () =>
        el(
          'article',
          { class: 'card answered' },
          el(
            'div',
            { class: 'top' },
            el('p', {}, asking_.goal),
            el('blockquote', {}, asking_.form.title),
            askForm(asking_.form, asking_.goal, null, answerForm(asking_.form, asking_.goal))
          )
        ),
    ]);
  else if (S.plan)
    rows.push([
      `p${S.plan.id}`,
      [
        S.plan,
        S.plan.rows.map((r) => (S.desk[r.kind] || []).find((y) => y.ref === r.ref)),
        busy,
        planWrong,
      ],
      () => planCard(S.plan),
    ]);
  for (const x of S.meets || []) rows.push([x.id, [x, busy], () => meetCard(x)]);
  keyed($('planBox'), rows);
  drawPeople();
  drawReceipts();
}

function drawPeople() {
  const by = new Map();
  for (const p of S.desk.person) by.set(p.name.toLowerCase(), { name: p.name, p, facts: [] });
  for (const f of S.facts) {
    const k = f.who.toLowerCase();
    if (!by.has(k)) by.set(k, { name: f.who, facts: [] });
    by.get(k).facts.push(f);
  }
  const all = [...by.values()].sort(
    (a, b) => (b.name === 'You') - (a.name === 'You') || a.name.localeCompare(b.name)
  );
  keyed(
    $('peopleList'),
    all.length
      ? all.map((x) => [
          x.name,
          [x, busy],
          () =>
            el(
              'li',
              { class: 'person' },
              el(
                'div',
                {},
                x.p
                  ? opens('person', x.p, x.name, x.p.notes ? el('small', {}, x.p.notes) : '')
                  : el('b', {}, x.name),
                x.facts.length
                  ? el(
                      'ul',
                      { class: 'facts' },
                      x.facts.map((f) =>
                        el(
                          'li',
                          {},
                          f.said,
                          el(
                            'button',
                            {
                              class: 'act',
                              type: 'button',
                              'aria-label': `Forget: ${x.name}, ${f.said}`,
                              disabled: !!busy,
                              onclick: () =>
                                act('fact', async () => {
                                  await api('facts/drop', { id: f.id });
                                  toast('Forgotten.');
                                }),
                            },
                            'Forget'
                          )
                        )
                      )
                    )
                  : ''
              ),
              el('span', { class: 'none' }, x.p && x.p.birthday ? monthDay(x.p.birthday) : '')
            ),
        ])
      : [
          [
            'none',
            0,
            () =>
              el(
                'li',
                { class: 'none' },
                'Tell me about someone, like “Priya is vegetarian and loves ramen”, and I’ll use it when I plan.'
              ),
          ],
        ]
  );
}
$('factForm').onsubmit = (e) => {
  e.preventDefault();
  const i = $('factForm').querySelector('input'),
    t = i.value.trim();
  if (!t) return i.focus();
  act('fact', async () => {
    const r = await api('propose', { goal: t });
    heardOf(r);
    if (!(r.learned || []).length && r.said !== 'I know that already.') {
      const w = t.replace(/^my /i, '').split(/\s+/);
      learnt_ = [
        await api('facts/add', {
          who: /^(i|i'm|i’m)$/i.test(w[0]) ? 'You' : w[0],
          said: w.slice(1).join(' ').replace(/^is /i, '') || t,
        }),
      ];
    }
    i.value = '';
  });
};

const meetDo = (id, b, said) =>
  act('meet', async () => {
    await api('meet', { id, ...b });
    if (said) toast(said);
  });
function meetCard(x) {
  const pickRow = (label, opts, on, run) =>
    el(
      'div',
      { class: 'q' },
      el('p', {}, label),
      el(
        'div',
        { class: 'opts' },
        opts.map(([v, t]) =>
          el(
            'button',
            {
              type: 'button',
              'aria-pressed': String(v === on),
              disabled: !!busy,
              onclick: () => v !== on && run(v),
            },
            t
          )
        )
      )
    );
  const spot = x.places.find((p) => p.name === x.place),
    day = (s) => `${longDay(s.slice(0, 10))}, ${clock(s.slice(11))}`,
    msg = el('textarea', { rows: '4', 'aria-label': 'Your reply', 'data-f': `r${x.id}` });
  msg.value = x.reply;
  const link = (p) =>
    p.site
      ? el(
          'a',
          {
            href: /^https?:/.test(p.site) ? p.site : `https://${p.site}`,
            target: '_blank',
            rel: 'noopener noreferrer',
          },
          'Website'
        )
      : el(
          'a',
          {
            href: `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${p.name} ${p.street || (S.town ? S.town.name : '')}`)}`,
            target: '_blank',
            rel: 'noopener noreferrer',
          },
          'Map'
        );
  return el(
    'article',
    { class: 'card answered plan' },
    el(
      'div',
      { class: 'top' },
      el('p', {}, `“${x.words.length > 160 ? x.words.slice(0, 158) + '…' : x.words}”`),
      el(
        'blockquote',
        {},
        `${x.name}${x.who.length ? ` with ${x.who.join(' and ')}` : ''}: ${day(x.start)}${x.place ? ` at ${x.place}` : ''}.`
      ),
      el(
        'p',
        {},
        x.wait
          ? 'They’re new to me, so this isn’t in your calendar yet. Choose a time to add it.'
          : 'It’s in your calendar as a hold. Nothing’s been sent.'
      ),
      x.times.length > 1
        ? pickRow(
            'When you’re free',
            x.times.map((t) => [t.start, day(t.start)]),
            x.start,
            (start) => meetDo(x.id, { start })
          )
        : '',
      x.places.length > 1
        ? pickRow(
            'Where',
            x.places.map((p) => [p.name, p.name]),
            x.place,
            (place) => meetDo(x.id, { place })
          )
        : '',
      spot && (spot.why.length || spot.miles)
        ? el(
            'p',
            {},
            `${x.place}: ${[...spot.why, spot.miles ? `${spot.miles} miles away` : '', ...spot.unsure].filter(Boolean).join(', ')}. `,
            link(spot)
          )
        : '',
      x.looked
        ? el(
            'p',
            { class: 'outside' },
            'Places looked up on ',
            el(
              'a',
              {
                href: 'https://www.openstreetmap.org/copyright',
                target: '_blank',
                rel: 'noopener noreferrer',
              },
              'OpenStreetMap'
            ),
            '. I sent only your town and the kind of place.'
          )
        : '',
      x.why.length
        ? el(
            'details',
            { class: 'where' },
            el('summary', {}, 'What I went by'),
            el(
              'ul',
              {},
              x.why.map((w) => el('li', {}, w))
            )
          )
        : '',
      x.unsure.length
        ? el(
            'ul',
            { class: 'unsure' },
            x.unsure.map((u) => el('li', {}, u))
          )
        : '',
      el(
        'div',
        { class: 'q reply' },
        el('p', {}, 'A reply to send'),
        msg,
        el(
          'div',
          { class: 'go' },
          el(
            'button',
            {
              class: 'btn main',
              type: 'button',
              onclick: async () => {
                try {
                  await navigator.clipboard.writeText(msg.value);
                  toast('Copied. Paste it into your chat.');
                } catch {
                  msg.select();
                }
              },
            },
            'Copy it'
          ),
          navigator.share
            ? el(
                'button',
                {
                  class: 'btn',
                  type: 'button',
                  onclick: () => navigator.share({ text: msg.value }).catch(() => {}),
                },
                'Send it'
              )
            : ''
        )
      )
    ),
    el(
      'div',
      { class: 'feet' },
      el(
        'button',
        {
          class: 'btn small',
          type: 'button',
          disabled: !!busy,
          onclick: () => meetDo(x.id, { do: 'agreed' }, 'It’s on.'),
        },
        'They said yes'
      ),
      el(
        'button',
        {
          class: 'act',
          type: 'button',
          disabled: !!busy,
          onclick: () => meetDo(x.id, { do: 'drop' }, 'Taken off your calendar.'),
        },
        'Not happening'
      )
    )
  );
}
const nearbyCard = (f) => [
  el('blockquote', {}, `${f.nearby[0].name} looks best.`),
  el(
    'ul',
    { class: 'prows' },
    f.nearby.map((p) =>
      el(
        'li',
        {},
        el(
          'div',
          {},
          el('b', {}, p.name),
          el(
            'small',
            {},
            [p.cuisine, `${p.miles} miles away`, ...p.why, ...p.unsure].filter(Boolean).join(', ')
          )
        ),
        el(
          'a',
          {
            href: p.site
              ? /^https?:/.test(p.site)
                ? p.site
                : `https://${p.site}`
              : `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${p.name} ${p.street || f.town}`)}`,
            target: '_blank',
            rel: 'noopener noreferrer',
          },
          p.site ? 'Website' : 'Map'
        ),
        el('span', {})
      )
    )
  ),
  el(
    'p',
    { class: 'outside' },
    'Looked up on ',
    el(
      'a',
      {
        href: 'https://www.openstreetmap.org/copyright',
        target: '_blank',
        rel: 'noopener noreferrer',
      },
      'OpenStreetMap'
    ),
    '. It doesn’t give prices or reviews.'
  ),
];
const outsideCard = (o) => [
  el('p', { class: 'outside' }, 'Not from your papers. I looked this up.'),
  el('blockquote', {}, o.said),
  el(
    'p',
    {},
    'From ',
    el(
      'a',
      { href: o.url, target: '_blank', rel: 'noopener noreferrer' },
      `“${o.title}” on ${o.from}`
    ),
    `. I searched for “${o.searched}”.`
  ),
];

function drawReceipts() {
  const all = S.money.receipts || [];
  $('receiptBox').hidden = !all.length;
  keyed(
    $('receipts'),
    all.map((r) => [
      r.id,
      [r, busy],
      () =>
        el(
          'li',
          {},
          el(
            'details',
            { class: 'where' },
            el(
              'summary',
              {},
              el('b', {}, r.shop),
              ` ${longPast(r.date)}`,
              el(
                'small',
                {},
                r.bank ? 'On your bank statement too, counted once' : 'Not on a bank statement yet'
              )
            ),
            el(
              'ul',
              { class: 'prows' },
              r.items.length
                ? r.items.map((i) =>
                    el(
                      'li',
                      {},
                      el('div', {}, i.n > 1 ? `${i.name} x${i.n}` : i.name),
                      el('span', {}, cash({ currency: r.currency, amount: i.price })),
                      el('span', {})
                    )
                  )
                : el('li', { class: 'none' }, 'No items could be read.')
            ),
            el(
              'button',
              {
                class: 'act',
                type: 'button',
                disabled: !!busy,
                onclick: () =>
                  act('receipt', async () => {
                    await api('receipt/drop', { id: r.id });
                    toast('Receipt removed.');
                  }),
              },
              'Remove receipt'
            )
          ),
          el('span', { class: 'sum' }, cash({ currency: r.currency, amount: r.total }))
        ),
    ])
  );
}
