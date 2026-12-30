'use strict';

const ICONS = {
  today: 'M3 11l9-7 9 7v9H3zM9 20v-6h6v6',
  calendar: 'M4 6h16v14H4zM4 10h16M8 3v5M16 3v5',
  shopping: 'M5 8h14l-1.4 12H6.400zM9 8V6a3 3 0 0 1 6 0v2',
  lists: 'M4 6l2 2 3-4M4 13l2 2 3-4M12 7h8M12 14h8M5 20h1M12 20h8',
  money: 'M3 6h18v13H3zM3 10h18M7 15h4',
  letters: 'M3 6h18v13H3zM3 7l9 7 9-7',
  settings: 'M4 7h9M17 7h3M4 17h3M11 17h9M15 5v4M9 15v4',
  event: 'M5 6h14v13H5zM5 10h14',
  task: 'M5 5h14v14H5zM8 12l3 3 5-6',
  bill: 'M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6',
  person: 'M4 20h16v-8H4zM4 15h16M12 12V8M12 5v1',
};
Object.assign(ICONS, {
  clear:
    'M12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.4 1.4M17.6 17.6L19 19M19 5l-1.4 1.4M6.4 17.6L5 19',
  cloud: 'M7 18h10a4 4 0 0 0 .6-8A6 6 0 0 0 6 9.5 4.3 4.3 0 0 0 7 18z',
  rain: 'M7 14h10a4 4 0 0 0 .6-8A6 6 0 0 0 6 6.5 3.8 3.8 0 0 0 7 14zM8 17l-1 4M12.5 17l-1 4M17 17l-1 4',
  snow: 'M12 3v18M4.2 7.5l15.6 9M19.8 7.5l-15.6 9M9.5 4.5L12 7l2.5-2.5M9.5 19.5L12 17l2.5 2.5',
  storm: 'M7 14h10a4 4 0 0 0 .6-8A6 6 0 0 0 6 6.5 3.8 3.8 0 0 0 7 14zM13 13l-3 5h4l-2 4',
  fog: 'M4 8h16M4 12h16M7 16h10M9 20h6',
  warn: 'M12 3l10 18H2zM12 10v5M12 18v.5',
  gift: 'M4 11h16v10H4zM2 7h20v4H2zM12 7v14M12 7c-6 0-5-6 0 0M12 7c6 0 5-6 0 0',
  price: 'M3 17l6-6 4 4 8-9M15 6h6v6',
  pack: 'M6 8h12v13H6zM9 8V5a3 3 0 0 1 6 0v3M9 13h6',
});
ICONS.ice = ICONS.snow;
const icon = (name) => {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'),
    p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  s.setAttribute('viewBox', '0 0 24 24');
  s.setAttribute('aria-hidden', 'true');
  s.setAttribute('class', 'icon');
  p.setAttribute('d', ICONS[name]);
  s.append(p);
  return s;
};

const VIEWS = [
  ['today', 'Today'],
  ['calendar', 'Calendar'],
  ['lists', 'To do'],
  ['shopping', 'Shopping'],
  ['money', 'Money'],
  ['letters', 'Letters'],
  ['settings', 'Settings'],
];
const base = world ? `#${world}` : '',
  viewOf = () => {
    const v = location.hash.replace(/^#((pretend|tour)\/?)?/, '');
    return VIEWS.some((x) => x[0] === v) ? v : 'today';
  };
let view = viewOf();
function go(v, then) {
  if (v !== view) {
    view = v;
    found = null;
    history.pushState(
      null,
      '',
      v === 'today' ? base || location.pathname : world ? `#${world}/${v}` : `#${v}`
    );
    draw();
    scrollTo(0, 0);
  }
  if (then) then();
}
addEventListener('popstate', () => {
  view = viewOf();
  if (S) {
    draw();
    scrollTo(0, 0);
  }
});
function drawNav() {
  const t = dayOf(now()),
    counts = {
      today: askCount(),
      lists: S.desk.task.filter((x) => !x.done && x.due && x.due <= t).length,
      money: S.desk.bill.filter((b) => !b.paid && b.due && b.due <= t).length,
    },
    say = { today: 'to check', lists: 'due', money: 'due' };
  keyed(
    $('nav'),
    VIEWS.map(([v, name]) => [
      v,
      [v === view, counts[v]],
      () =>
        el(
          'a',
          {
            href: v === 'today' ? base || '#' : world ? `#${world}/${v}` : `#${v}`,
            'aria-current': v === view ? 'page' : null,
            onclick: (e) => {
              if (e.metaKey || e.ctrlKey) return;
              e.preventDefault();
              go(v);
            },
          },
          icon(v),
          el('span', {}, name),
          counts[v]
            ? el('b', {}, String(counts[v]), el('span', { class: 'hid' }, ` ${say[v]}`))
            : ''
        ),
    ])
  );
  for (const [v] of VIEWS) $(`v-${v}`).hidden = v !== view;
}

const at12 = (iso) => new Date(iso.slice(0, 10) + 'T12:00'),
  plus = (iso, n) => {
    const d = at12(iso);
    d.setDate(d.getDate() + n);
    return dayOf(d);
  };
const firstDay = () => (S.you.us ? 0 : 1),
  weekOf = (iso) => plus(iso, -((at12(iso).getDay() - firstDay() + 7) % 7));
const fullDay = (iso) =>
  at12(iso).toLocaleDateString([], { weekday: 'long', day: 'numeric', month: 'long' });
function nextOn(iso, every, dom) {
  if (every === 'weekday') {
    let d = plus(iso, 1);
    while ([0, 6].includes(at12(d).getDay())) d = plus(d, 1);
    return d;
  }
  const nth = /^(first|second|third|fourth|last) (\w+)$/.exec(every);
  if (nth) {
    const w = [
        'sunday',
        'monday',
        'tuesday',
        'wednesday',
        'thursday',
        'friday',
        'saturday',
      ].indexOf(nth[2]),
      k = { first: 0, second: 1, third: 2, fourth: 3 }[nth[1]];
    for (let y = at12(iso).getFullYear(), mo = at12(iso).getMonth(), i = 0; i < 3; i++, mo++) {
      const all = [];
      for (
        let d = new Date(y, mo, 1, 12), m = d.getMonth();
        d.getMonth() === m;
        d.setDate(d.getDate() + 1)
      )
        if (d.getDay() === w) all.push(dayOf(d));
      const hit = k == null ? all[all.length - 1] : all[k];
      if (hit > iso) return hit;
    }
  }
  const m = /^(\d+) (\w+?)s?$/.exec(every),
    n = m ? Number(m[1]) : 1,
    unit = m ? m[2] : every;
  if (unit === 'day' || unit === 'week') return plus(iso, n * (unit === 'week' ? 7 : 1));
  const d = at12(iso),
    a = d.getMonth() + n * { month: 1, quarter: 3, year: 12 }[unit],
    y = d.getFullYear() + Math.floor(a / 12),
    mo = ((a % 12) + 12) % 12;
  return dayOf(new Date(y, mo, Math.min(dom, new Date(y, mo + 1, 0).getDate()), 12));
}

function between(a, b) {
  const out = {},
    put = (iso, x) => {
      if (iso >= a && iso <= b) (out[iso] = out[iso] || []).push(x);
    };
  for (const e of events()) {
    const first = e.start.slice(0, 10),
      long = Math.round((at12(e.end) - at12(e.start)) / 864e5),
      stop = e.until && e.until < b ? e.until : b,
      m = /^(\d+ )?(day|week)s?$/.exec(e.every || ''),
      step = m ? (parseInt(m[1]) || 1) * (m[2] === 'week' ? 7 : 1) : 0;
    let d = first;
    if (step && plus(a, -long) > first)
      d = plus(
        first,
        Math.floor(Math.round((at12(plus(a, -long)) - at12(first)) / 864e5) / step) * step
      );
    for (let k = 0; k < 3000 && d <= stop; k++) {
      if (!(e.skip || []).includes(d))
        for (let i = d, n = 0; n <= long && n < 60; i = plus(i, 1), n++)
          put(i, {
            kind: 'event',
            row: e,
            title: e.title,
            at: n || e.allday ? '' : e.start.slice(11),
            own: e.ref.startsWith('desk'),
            key: e.ref + i,
            more: n > 0,
            day: d,
            last: plus(d, long),
          });
      if (!e.every) break;
      d = nextOn(d, e.every, at12(first).getDate());
    }
  }
  const run = (kind, x) => {
    if (!x.due) return;
    let d = x.due;
    const dom = at12(d).getDate();
    put(d, { kind, row: x, title: x.title, at: x.time || '', own: true, key: x.ref + d });
    for (let n = 0; x.every && n < 400; n++) {
      d = nextOn(d, x.every, dom);
      if (d > b) break;
      put(d, {
        kind,
        row: x,
        title: x.title,
        at: x.time || '',
        own: true,
        key: x.ref + d,
        ahead: true,
      });
    }
  };
  S.desk.task.filter((x) => !x.done).forEach((x) => run('task', x));
  S.desk.bill.filter((x) => !x.paid).forEach((x) => run('bill', x));
  for (const p of S.desk.person)
    if (p.birthday)
      for (let y = Number(a.slice(0, 4)); y <= Number(b.slice(0, 4)); y++) {
        const md = p.birthday.slice(-5),
          iso = md === '02-29' && new Date(y, 1, 29).getMonth() !== 1 ? `${y}-02-28` : `${y}-${md}`;
        put(iso, {
          kind: 'person',
          row: p,
          title: `${p.name}’s birthday`,
          at: '',
          own: true,
          key: p.ref + y,
        });
      }
  const order = ['person', 'event', 'task', 'bill'];
  for (const k in out)
    out[k].sort((x, y) =>
      (x.at || (x.kind === 'event' || x.kind === 'person' ? '' : '~')) <
      (y.at || (y.kind === 'event' || y.kind === 'person' ? '' : '~'))
        ? -1
        : (x.at || '') === (y.at || '')
          ? order.indexOf(x.kind) - order.indexOf(y.kind)
          : 1
    );
  return out;
}
const chip = (x) =>
  el(
    x.own ? 'button' : 'span',
    {
      class: `chip k-${x.kind}${x.ahead ? ' ahead' : ''}`,
      type: x.own ? 'button' : null,
      draggable:
        x.own && !x.ahead && !x.more && x.kind !== 'person' && !(x.kind === 'event' && x.row.every)
          ? 'true'
          : null,
      title: x.title,
      onclick: x.own
        ? (e) => {
            e.stopPropagation();
            thing(x.kind, x.row, null, x.day);
          }
        : null,
      ondragstart: (e) => {
        e.dataTransfer.setData('text/marley', JSON.stringify([x.kind, x.row.ref]));
        e.dataTransfer.effectAllowed = 'move';
      },
    },
    icon(x.kind),
    el(
      'span',
      {},
      el('span', { class: 'hid' }, `${LABEL[x.kind]}: `),
      x.at ? el('time', {}, clock(x.at)) : '',
      x.at ? ' ' : '',
      x.title,
      x.kind === 'bill' ? el('i', {}, ` ${cash(x.row).replace(/\.00$/, '')}`) : ''
    )
  );
const moveTo = (kind, ref, day) =>
  act('move', async () => {
    const row = S.desk[kind].find((x) => x.ref === ref);
    if (!row) return;
    const was = kind === 'event' ? row.start.slice(0, 10) : row.due;
    if (was === day) return;
    const by = Math.round((at12(day) - at12(was)) / 864e5),
      r = await api('do', {
        op: 'update',
        target: ref,
        fields:
          kind === 'event'
            ? { start: day + row.start.slice(10), end: plus(row.end, by) + row.end.slice(10) }
            : { due: day },
      });
    const c =
      kind === 'event' && !row.allday
        ? await api('clash', {
            start: day + row.start.slice(10),
            end: plus(row.end, by) + row.end.slice(10),
            ref,
          })
        : { with: [] };
    toast(
      `Moved “${row.title}” to ${longDay(day).replace(/^(Today|Tomorrow)$/, (x) => x.toLowerCase())}.${c.with.length ? ` It overlaps ${c.with[0].title}.` : ''}${also_(r)}`,
      'Undo',
      () => act('undo', () => api('undo', { ids: r.links }))
    );
  });
const drops = (day) => ({
  ondragover: (e) => {
    if ([...e.dataTransfer.types].includes('text/marley')) {
      e.preventDefault();
      e.currentTarget.classList.add('over');
    }
  },
  ondragleave: (e) => e.currentTarget.classList.remove('over'),
  ondrop: (e) => {
    const d = e.dataTransfer.getData('text/marley');
    e.currentTarget.classList.remove('over');
    if (d) {
      e.preventDefault();
      e.stopPropagation();
      moveTo(...JSON.parse(d), day);
    }
  },
});

const small = (...x) => {
  const kids = x.flat().filter(Boolean);
  return kids.length ? el('small', {}, kids) : '';
};
const wasDue = (iso) => el('span', { class: 'flag' }, `Was due ${longPast(iso)}`);
const taskRow = (x, dated = true) => {
  const t = dayOf(now()),
    late = x.due && x.due < t;
  return [
    x.ref,
    [x, busy, t, dated],
    () =>
      el(
        'li',
        { class: 'tick' },
        tickBox(x, `Done: ${x.title}`, { done: true }, 'Done.'),
        opens(
          'task',
          x,
          x.title,
          small(
            late ? wasDue(x.due) : dated && x.due ? longDay(x.due) : '',
            [late || (dated && x.due) ? '' : null, x.time && clock(x.time), often(x.every)]
              .filter((s) => s != null && s !== '')
              .map((s, i) => (i || late || (dated && x.due) ? ', ' : '') + s)
          )
        )
      ),
  ];
};
const itemRow = (i, why) => [
  i.ref,
  [i, busy, why === true],
  () =>
    el(
      'li',
      { class: 'tick' },
      tickBox(i, `Got ${i.title}`, { got: true }, `Got ${i.title.toLowerCase()}.`),
      opens(
        'item',
        i,
        i.title,
        why === true && i.for ? small(`For ${i.for.replace(/^For /, '')}`) : ''
      )
    ),
];
const billRow = (b) => {
  const t = dayOf(now());
  return [
    b.ref,
    [b, busy, t],
    () =>
      el(
        'li',
        { class: 'tick' },
        tickBox(b, `Paid ${b.title}`, { paid: true }, `Marked ${b.title} as paid.`),
        opens(
          'bill',
          b,
          b.title,
          small(
            b.due && b.due < t ? wasDue(b.due) : b.due ? `Due ${inText(b.due)}` : 'No date',
            b.every ? `, ${often(b.every)}` : ''
          )
        ),
        el('span', { class: 'sum' }, cash(b))
      ),
  ];
};
const none = (text) => [['none', text, () => el('li', { class: 'none' }, text)]];
const headed = (h, rows) =>
  rows.length ? [['h-' + h, h, () => el('li', { class: 'dayhead' }, h)], ...rows] : [];
const openTasks = () =>
  S.desk.task
    .filter((x) => !x.done)
    .sort((a, b) => ((a.due || '9') + (a.time || '~') < (b.due || '9') + (b.time || '~') ? -1 : 1));
const openBills = () =>
  S.desk.bill.filter((b) => !b.paid).sort((a, b) => ((a.due || '9') < (b.due || '9') ? -1 : 1));
const shopping = () => S.desk.item.filter((i) => !i.got);

const AISLES = [
  [
    'Fruit and vegetables',
    /apple(?! juice)|banana|orange(?! juice)|berr(y|ies)|grape|lemon|lime|avocado|tomato(?!.*(can|tin|sauce|paste))|potato(?! chip)|onion|garlic|carrot|lettuce|salad|spinach|kale|broccoli|cauliflower|pepper(?!oni|corn|mint)s?\b|cucumber|zucchini|courgette|mushroom|celery|herb|cilantro|parsley|basil|ginger|fruit|veg|corn\b|cabbage|squash|pear|peach|melon|mango/i,
  ],
  [
    'Bread and bakery',
    /bread|bagel|bun\b|buns|roll\b|rolls\b(?! of)|tortilla|wrap|croissant|muffin|cake|pita|naan/i,
  ],
  [
    'Meat and fish',
    /chicken|beef|pork|bacon|ham\b|turkey|sausage|mince|steak|lamb|fish|salmon|tuna(?!.*can)|shrimp|prawn|deli|pepperoni/i,
  ],
  [
    'Dairy and eggs',
    /milk|egg|cheese|butter(?!nut)|yog|cream(?! cracker)|cheddar|mozzarella|parmesan|tofu/i,
  ],
  ['Frozen', /frozen|ice cream|\bice\b|popsicle|fish sticks/i],
  ['Drinks', /juice|soda|coffee|tea\b|water\b|wine|beer|cola|seltzer|sparkling/i],
  [
    'Around the house',
    /paper|towel|tissue|toilet|soap|detergent|dish|sponge|bleach|cleaner|trash bag|bin bag|foil|battery|batteries|bulb|laundry|wipes|candle/i,
  ],
  [
    'Health and beauty',
    /shampoo|conditioner|toothpaste|toothbrush|deodorant|vitamin|medicine|ibuprofen|tylenol|plaster|band.?aid|sunscreen|razor|diaper|nappies|pads|tampon|lotion/i,
  ],
  [
    'Cupboard',
    /rice|pasta|spaghetti|noodle|bean|lentil|flour|sugar|salt|oil\b|vinegar|sauce|ketchup|mustard|mayo|cereal|oat|granola|honey|jam|peanut|spice|cumin|stock|broth|soup|can of|canned|tin of|cracker|chips|crisps|cookie|biscuit|chocolate|snack|nuts|popcorn|baking/i,
  ],
];
const aisle = (t) => (AISLES.find((a) => a[1].test(t)) || ['Everything else'])[0];
function byAisle(list) {
  const g = {};
  list.forEach((i) => (g[aisle(i.title)] = g[aisle(i.title)] || []).push(i));
  return [...AISLES.map((a) => a[0]), 'Everything else'].flatMap((h) =>
    headed(
      h,
      (g[h] || []).map((i) => itemRow(i, true))
    )
  );
}
const whole = (n) => cash({ currency: S.money.symbol, amount: Math.round(n) }).replace(/\.00$/, '');

const SKY = {
  clear: 'Clear',
  cloud: 'Cloudy',
  fog: 'Fog',
  rain: 'Rain',
  ice: 'Freezing rain',
  snow: 'Snow',
  storm: 'Thunderstorms',
};
function drawToday() {
  const t = dayOf(now()),
    sky = Object.fromEntries((S.sky || []).map((d) => [d.day, d])),
    days = between(t, plus(t, 6));
  keyed(
    $('week'),
    Array.from({ length: 7 }, (_, n) => {
      const iso = plus(t, n),
        rows = days[iso] || [];
      return [
        iso,
        [rows.map((r) => [r.key, r.title, r.at, r.row]), iso === t, sky[iso]],
        () =>
          el(
            'li',
            { class: (n ? '' : 'now') + (rows.length ? '' : ' bare'), ...drops(iso) },
            el(
              'button',
              {
                class: 'daytop',
                type: 'button',
                onclick: () => {
                  picked = iso;
                  showing = iso.slice(0, 7);
                  go('calendar');
                },
              },
              el('span', {}, n ? at12(iso).toLocaleDateString([], { weekday: 'short' }) : 'Today'),
              el('b', {}, String(at12(iso).getDate())),
              el('span', { class: 'hid' }, `, open ${fullDay(iso)} in the calendar`)
            ),
            sky[iso]
              ? el(
                  'span',
                  {
                    class: 'sky',
                    title: `${SKY[sky[iso].kind]}, ${sky[iso].lo} to ${sky[iso].hi}`,
                  },
                  icon(sky[iso].kind),
                  el('span', { class: 'hid' }, `${SKY[sky[iso].kind]}, high of `),
                  sky[iso].hi.replace(/[FC]$/, '')
                )
              : '',
            rows.map(chip)
          ),
      ];
    })
  );
  const soon = openTasks().filter((x) => !x.due || x.due <= t),
    shop = shopping(),
    bills = openBills().filter((b) => b.due && b.due <= plus(t, 14));
  keyed(
    $('todayTasks'),
    soon.length
      ? soon.slice(0, 6).map((x) => taskRow(x))
      : none(openTasks().length ? 'Nothing due today.' : 'Nothing to do yet.')
  );
  keyed(
    $('todayShop'),
    shop.length ? shop.slice(0, 6).map((i) => itemRow(i)) : none('The list is empty.')
  );
  keyed(
    $('todayBills'),
    bills.length ? bills.slice(0, 4).map(billRow) : none('Nothing to pay in the next two weeks.')
  );
  const more = (id, n, text, v) =>
    keyed(
      $(id),
      n > 0
        ? [
            [
              'm',
              n,
              () => el('button', { class: 'act', type: 'button', onclick: () => go(v) }, text),
            ],
          ]
        : []
    );
  more('moreTasks', openTasks().length - Math.min(soon.length, 6), 'All to-dos', 'lists');
  more('moreShop', shop.length - 6, `All ${shop.length} items`, 'shopping');
  const m = S.money.months[t.slice(0, 7)];
  keyed(
    $('todaySpend'),
    m
      ? [
          [
            's',
            [m.total, S.money.budget],
            () =>
              el(
                'button',
                { class: 'open spendline', type: 'button', onclick: () => go('money') },
                `${whole(m.total)} spent this month`,
                S.money.budget ? el('small', {}, `of ${whole(S.money.budget)}`) : ''
              ),
          ],
        ]
      : []
  );
}

let showing = null,
  picked = null,
  off = new Set(JSON.parse(store.get('off') || '[]'));
const KINDS_ON = [
  ['event', 'Events'],
  ['task', 'To-dos'],
  ['bill', 'Bills'],
  ['person', 'Birthdays'],
];
function turn_(by) {
  const [y, m] = showing.split('-').map(Number),
    d = new Date(y, m - 1 + by, 1, 12);
  showing = dayOf(d).slice(0, 7);
  picked = showing === dayOf(now()).slice(0, 7) ? dayOf(now()) : `${showing}-01`;
  draw();
}
function drawCalendar() {
  const t = dayOf(now());
  showing = showing || t.slice(0, 7);
  picked = picked || t;
  $('calHead').textContent = at12(`${showing}-01`).toLocaleDateString([], {
    month: 'long',
    year: 'numeric',
  });
  const start = weekOf(`${showing}-01`),
    last = dayOf(new Date(Number(showing.slice(0, 4)), Number(showing.slice(5)), 0, 12)),
    own = Math.ceil((Math.round((at12(last) - at12(start)) / 864e5) + 1) / 7),
    weeks =
      own + (showing === t.slice(0, 7) && at12(t) - at12(start) >= (own - 2) * 7 * 864e5 ? 2 : 0),
    end = plus(start, weeks * 7 - 1);
  const days = between(start < picked ? start : picked, end > picked ? end : picked),
    seen = (d) => (days[d] || []).filter((x) => !off.has(x.kind));
  keyed(
    $('calKinds'),
    KINDS_ON.map(([k, name]) => [
      k,
      off.has(k),
      () =>
        el(
          'button',
          {
            type: 'button',
            class: `kind k-${k}`,
            'data-f': k,
            'aria-pressed': String(!off.has(k)),
            onclick: () => {
              off.has(k) ? off.delete(k) : off.add(k);
              store.set('off', JSON.stringify([...off]));
              draw();
            },
          },
          icon(k),
          name
        ),
    ])
  );
  keyed(
    $('calDays'),
    Array.from({ length: 7 }, (_, i) => {
      const d = plus(start, i);
      return [
        String(i),
        firstDay(),
        () =>
          el(
            'div',
            { role: 'columnheader' },
            el(
              'abbr',
              { title: at12(d).toLocaleDateString([], { weekday: 'long' }) },
              at12(d).toLocaleDateString([], { weekday: 'short' })
            )
          ),
      ];
    })
  );
  keyed(
    $('calGrid'),
    Array.from({ length: weeks }, (_, w) => {
      const row = Array.from({ length: 7 }, (_, i) => plus(start, w * 7 + i));
      return [
        'w' + w,
        row.map((d) => [
          d,
          d === t,
          d === picked,
          seen(d).map((x) => [x.key, x.title, x.at, x.row, x.ahead]),
        ]),
        () =>
          el(
            'div',
            { role: 'row' },
            row.map((d) => {
              const list = seen(d),
                out = d.slice(0, 7) !== showing,
                room = list.length > 3 ? 2 : 3;
              return el(
                'div',
                {
                  role: 'gridcell',
                  class:
                    'cell' +
                    (out ? ' out' : '') +
                    (d === t ? ' now' : '') +
                    (d === picked ? ' on' : ''),
                  'aria-selected': String(d === picked),
                  onclick: () => pickDay(d),
                  ...drops(d),
                },
                el(
                  'button',
                  {
                    type: 'button',
                    class: 'num',
                    'data-f': d,
                    'data-day': d,
                    tabindex: d === picked ? '0' : '-1',
                    'aria-label': `${d.endsWith('-01') && d !== `${showing}-01` ? at12(d).toLocaleDateString([], { day: 'numeric', month: 'short' }) + ', ' : ''}${fullDay(d)}${d === t ? ', today' : ''}, ${list.length ? words(list.length, 'thing') : 'nothing'}`,
                  },
                  d.endsWith('-01') && d !== `${showing}-01`
                    ? at12(d).toLocaleDateString([], { day: 'numeric', month: 'short' })
                    : String(at12(d).getDate())
                ),
                list.slice(0, room).map(chip),
                list.length > room
                  ? el('span', { class: 'plus' }, `${list.length - room} more`)
                  : '',
                list.length
                  ? el(
                      'span',
                      { class: 'dots', 'aria-hidden': 'true' },
                      list.slice(0, 4).map((x) => el('i', { class: `k-${x.kind}` }))
                    )
                  : ''
              );
            })
          ),
      ];
    })
  );
  const list = seen(picked);
  $('dayHead').textContent =
    `${picked === t ? 'Today, ' : ''}${at12(picked).toLocaleDateString([], { weekday: picked === t ? undefined : 'long', day: 'numeric', month: 'long' })}`;
  keyed(
    $('dayList'),
    list.length
      ? list.map((x) => [
          x.key,
          [x, busy],
          () =>
            el(
              'li',
              { class: x.kind === 'task' && !x.ahead ? 'tick' : 'lead-icon' },
              x.kind === 'task' && !x.ahead
                ? tickBox(x.row, `Done: ${x.title}`, { done: true }, 'Done.')
                : el('span', { class: `k-${x.kind}` }, icon(x.kind)),
              el(
                x.own ? 'button' : 'span',
                {
                  class: x.own ? 'open' : '',
                  type: x.own ? 'button' : null,
                  onclick: x.own ? () => thing(x.kind, x.row, null, x.day) : null,
                },
                x.title,
                small(
                  x.kind === 'event'
                    ? [
                        x.last === x.day
                          ? x.row.allday
                            ? ''
                            : hours(x.row).slice(2)
                          : `Until ${longDay(x.last)}`,
                        often(x.row.every),
                        x.row.place,
                      ]
                        .filter(Boolean)
                        .join(', ') || 'All day'
                    : x.kind === 'bill'
                      ? `${cash(x.row)}${x.row.every ? `, ${often(x.row.every)}` : ''}`
                      : x.kind === 'person'
                        ? x.row.notes || 'Birthday'
                        : [x.at && clock(x.at), often(x.row.every)].filter(Boolean).join(', ')
                )
              )
            ),
        ])
      : none('Nothing on this day.')
  );
  for (const b of document.querySelectorAll('[data-on]'))
    b.onclick = () => {
      const k = b.dataset.on;
      thing(
        k,
        null,
        k === 'event' ? { start: `${picked} 09:00`, end: `${picked} 10:00` } : { due: picked }
      );
    };
  $('toPhone').hidden =
    !!world ||
    !(S.desk.event.length + S.desk.task.length + S.desk.bill.length + S.desk.person.length);
}
function pickDay(d, focus) {
  picked = d;
  if (d.slice(0, 7) !== showing) showing = d.slice(0, 7);
  draw();
  if (focus) {
    const b = document.querySelector(`[data-day="${d}"]`);
    if (b) b.focus();
  } else if (matchMedia('(max-width:1000px)').matches)
    $('dayHead').scrollIntoView({ block: 'nearest' });
}
$('calGrid').onkeydown = (e) => {
  const d = e.target.dataset.day,
    by = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[e.key];
  if (d && by) {
    e.preventDefault();
    pickDay(plus(d, by), true);
  }
};
$('calBack').onclick = () => turn_(-1);
$('calNext').onclick = () => turn_(1);
$('calNow').onclick = () => {
  picked = dayOf(now());
  showing = picked.slice(0, 7);
  draw();
};

function drawLists() {
  const t = dayOf(now()),
    all = openTasks(),
    end = plus(t, 6),
    part = (a, b) => all.filter((x) => x.due && x.due >= a && x.due <= b);
  const rows = [
    ...headed(
      'Overdue',
      all.filter((x) => x.due && x.due < t).map((x) => taskRow(x))
    ),
    ...headed(
      'Today',
      part(t, t).map((x) => taskRow(x, false))
    ),
    ...headed(
      'Next 7 days',
      part(plus(t, 1), end).map((x) => taskRow(x))
    ),
    ...headed(
      'Later',
      part(plus(t, 7), '9').map((x) => taskRow(x))
    ),
    ...headed(
      'Any time',
      all.filter((x) => !x.due).map((x) => taskRow(x))
    ),
  ];
  keyed(
    $('tasks'),
    rows.length ? rows : none('Nothing to do. Add something, or give me a letter to go through.')
  );
  const groups = new Map([['', []]]);
  for (const i of shopping()) {
    const k = i.for || '';
    if (!groups.has(k)) groups.set(k, []);
    groups.get(k).push(i);
  }
  const buy = shopping(),
    list = buy.length >= 8 && new Set(buy.map((i) => aisle(i.title))).size > 2 ? byAisle(buy) : [];
  if (!list.length)
    for (const [name, some] of groups)
      list.push(
        ...(name
          ? headed(
              `For ${name.replace(/^For /, '')}`,
              some.map((i) => itemRow(i))
            )
          : some.map((i) => itemRow(i)))
      );
  keyed($('items'), list.length ? list : none('The list is empty.'));
  $('share').hidden = !list.length;
  keyed(
    $('noteList'),
    S.desk.note.length
      ? S.desk.note.map((n) => [
          n.ref,
          n,
          () =>
            el(
              'li',
              {},
              opens(
                'note',
                n,
                n.title,
                n.text && n.text !== n.title ? small(n.text.split('\n')[0].slice(0, 90)) : ''
              )
            ),
        ])
      : none('Anything worth remembering: a door code, a size, who’s allergic to what.')
  );
  const did = [
    ...S.desk.task.filter((x) => x.done).map((x) => ['task', x, { done: false }]),
    ...S.desk.item.filter((x) => x.got).map((x) => ['item', x, { got: false }]),
  ]
    .slice(-12)
    .reverse();
  for (const [box, list, mine] of [
    ['doneBox', 'doneList', did.filter(([k]) => k !== 'item')],
    ['gotBox', 'gotList', did.filter(([k]) => k === 'item')],
  ]) {
    $(box).hidden = !mine.length;
    keyed(
      $(list),
      mine.map(([k, x, back]) => [
        x.ref,
        [x, busy],
        () =>
          el(
            'li',
            {},
            el('span', {}, x.title),
            el(
              'button',
              {
                class: 'act',
                type: 'button',
                disabled: !!busy,
                'aria-label': `Put back ${x.title}`,
                onclick: () =>
                  act('back', () => api('do', { op: 'update', target: x.ref, fields: back })),
              },
              'Put back'
            )
          ),
      ])
    );
  }
}
for (const f of document.querySelectorAll('[data-quick]'))
  f.onsubmit = (e) => {
    e.preventDefault();
    const i = f.querySelector('input'),
      t = i.value.trim();
    if (!t) return i.focus();
    i.value = '';
    const kind = f.dataset.quick;
    look = () => i.focus();
    if (kind === 'item')
      return act('item', async () => {
        for (const x of t
          .split(',')
          .map((x) => x.trim())
          .filter(Boolean))
          await api('do', { op: 'create', target: 'desk:item', fields: { title: cap(x) } });
      });
    if (kind === 'ask') return find(t);
    ask({
      goal:
        kind === 'task' && !/^(remind|to-?do)/i.test(t)
          ? `to-do: ${t}`
          : kind === 'spend' && !/^(i |we )?(spent|paid|bought)/i.test(t)
            ? `spent ${t}`
            : t,
    });
  };

let monthOn = null,
  groupOn = null,
  pays = { key: '', rows: null };
const monthName = (m, short) =>
  at12(`${m}-01`).toLocaleDateString([], short ? { month: 'short' } : { month: 'long' });
async function loadPays() {
  const key = monthOn + S.head[0] + JSON.stringify(S.money.months[monthOn]);
  if (pays.key === key) return;
  pays = { key, rows: pays.rows };
  try {
    const r = await api('money', { month: monthOn });
    pays = { key, rows: r.rows };
    draw();
  } catch (e) {
    trouble(e.message);
  }
}
function drawMoney() {
  const M = S.money,
    t = dayOf(now()),
    this_ = t.slice(0, 7),
    have = Object.keys(M.months),
    any = have.length > 0;
  monthOn =
    monthOn && (have.includes(monthOn) || monthOn === this_)
      ? monthOn
      : have.includes(this_) || !any
        ? this_
        : have[have.length - 1];
  const m = M.months[monthOn] || { total: 0, groups: {} },
    before = plus(`${monthOn}-01`, -1).slice(0, 7),
    b = M.months[before],
    bills = openBills(),
    left_ = bills
      .filter((x) => x.due && x.due.slice(0, 7) <= this_)
      .reduce((n, x) => n + x.amount, 0);
  const name = monthName(monthOn),
    gap = monthOn === this_ ? M.before - m.total : b ? b.total - m.total : 0,
    than =
      b && Math.abs(gap) >= 1 && (monthOn !== this_ || M.before)
        ? ` That’s ${whole(Math.abs(gap))} ${gap > 0 ? 'less' : 'more'} than ${monthOn === this_ ? `at this point in ${monthName(before)}` : monthName(before)}.`
        : '';
  $('moneyLine').textContent = any
    ? `You${monthOn === this_ ? '’ve' : ''} spent ${whole(m.total)} in ${name}.`
    : 'Money';
  $('moneySub').textContent = any ? than.trim() : '';
  $('moneySub').hidden = !any || !than;

  const last = have.slice(-6),
    top = Math.max(1, ...last.map((k) => M.months[k].total));
  $('monthsBox').hidden = last.length < 2;
  keyed(
    $('months'),
    last.map((k) => [
      k,
      [k === monthOn, M.months[k].total, top],
      () =>
        el(
          'button',
          {
            type: 'button',
            'data-f': k,
            class: 'mon',
            'aria-pressed': String(k === monthOn),
            onclick: () => {
              monthOn = k;
              groupOn = null;
              draw();
            },
          },
          el('span', { class: 'amt' }, whole(M.months[k].total)),
          el('i', {
            style: `height:${Math.max(3, Math.round((M.months[k].total / top) * 118))}px`,
          }),
          el('span', {}, monthName(k, true))
        ),
    ])
  );
  const budget = M.budget,
    used = budget ? m.total / budget : 0;
  keyed($('budget'), [
    [
      'b',
      [budget, m.total, monthOn, budgeting],
      () =>
        budgeting
          ? el(
              'form',
              {
                class: 'inline',
                onsubmit: (e) => {
                  e.preventDefault();
                  const v = e.target.querySelector('input').value.replace(/[^\d.]/g, '');
                  act('budget', async () => {
                    await api('money/budget', { amount: v || 0 });
                    budgeting = false;
                  });
                },
              },
              el('input', {
                inputmode: 'decimal',
                'aria-label': 'Monthly budget',
                placeholder: `${M.symbol}2,000 a month`,
                value: budget || '',
              }),
              el('button', { class: 'btn small' }, 'Save'),
              el(
                'button',
                {
                  class: 'act',
                  type: 'button',
                  onclick: () => {
                    budgeting = false;
                    draw();
                  },
                },
                'Cancel'
              )
            )
          : budget
            ? el(
                'div',
                { class: 'gauge' },
                el(
                  'div',
                  {},
                  el(
                    'span',
                    {},
                    used > 1
                      ? `${whole(m.total - budget)} over your ${whole(budget)} budget`
                      : `${whole(budget - m.total)} left of your ${whole(budget)} budget`
                  ),
                  el(
                    'button',
                    {
                      class: 'act',
                      type: 'button',
                      onclick: () => {
                        budgeting = true;
                        draw();
                      },
                    },
                    'Change'
                  )
                ),
                el(
                  'div',
                  { class: 'track' },
                  el('i', {
                    class: used > 1 ? 'over' : '',
                    style: `width:${Math.min(100, used * 100)}%`,
                  })
                )
              )
            : el(
                'button',
                {
                  class: 'act',
                  type: 'button',
                  onclick: () => {
                    budgeting = true;
                    draw();
                    look = null;
                    const i = $('budget').querySelector('input');
                    if (i) i.focus();
                  },
                },
                'Set a monthly budget'
              ),
    ],
  ]);
  const groups = Object.entries(m.groups).sort((x, y) => y[1] - x[1]),
    high = Math.max(
      1,
      ...groups.map((g) => Math.max(g[1], monthOn !== this_ && b ? b.groups[g[0]] || 0 : 0))
    );
  $('spendBox').hidden = !groups.length;
  $('spendNone').hidden = any;
  $('spendHead').textContent = `Where it went in ${name}`;
  if (groupOn && !m.groups[groupOn]) groupOn = null;
  if (groupOn) loadPays();
  keyed(
    $('spend'),
    groups.map(([g, v]) => {
      const was = b ? b.groups[g] || 0 : 0,
        on = groupOn === g,
        list = on && pays.rows ? pays.rows.filter((r) => r.group === g) : [];
      return [
        g,
        [v, high, was, on, list, busy, monthOn],
        () =>
          el(
            'li',
            { class: on ? 'on' : '' },
            el(
              'button',
              {
                type: 'button',
                class: 'bar-row',
                'data-f': g,
                'aria-expanded': String(on),
                title: b ? `${monthName(before)}: ${whole(was)}` : null,
                onclick: () => {
                  groupOn = on ? null : g;
                  if (!on) hit('pay');
                  draw();
                },
              },
              el('span', {}, g),
              el('span', { class: 'sum' }, whole(v)),
              el('span', { class: 'track' }, el('i', { style: `width:${(v / high) * 100}%` }))
            ),
            on
              ? el(
                  'ul',
                  { class: 'pays' },
                  list.length
                    ? list.slice(0, 60).map((r) =>
                        el(
                          'li',
                          {},
                          el('span', { class: 'none' }, longPast(r.date)),
                          r.ref ? opens('spend', r, r.title) : el('span', {}, r.title),
                          el('span', { class: 'sum' }, cash(r)),
                          r.items && r.items.length
                            ? el(
                                'small',
                                { class: 'bought' },
                                r.items
                                  .slice(0, 8)
                                  .map((i) => i.name)
                                  .join(', ') +
                                  (r.items.length > 8 ? ` and ${r.items.length - 8} more` : '')
                              )
                            : '',
                          r.shop
                            ? el(
                                'select',
                                {
                                  'aria-label': `Category for ${r.title}`,
                                  onchange: (e) => {
                                    const to = e.target.value;
                                    act('group', async () => {
                                      await api('money/group', { shop: r.shop, group: to });
                                      toast(`${r.title} now counts as ${to.toLowerCase()}.`);
                                    });
                                  },
                                },
                                M.groups.map((x) =>
                                  el('option', { value: x, selected: x === g }, x)
                                )
                              )
                            : ''
                        )
                      )
                    : el('li', { class: 'none' }, 'Loading')
                )
              : ''
          ),
      ];
    })
  );
  const per = { day: 30.4, week: 4.35, '2 weeks': 2.17, month: 1, quarter: 1 / 3, year: 1 / 12 },
    regular = bills.filter((x) => x.every),
    sum = regular.reduce((n, x) => n + x.amount * (per[x.every] || 0), 0);
  keyed(
    $('bills'),
    bills.length
      ? bills.map(billRow)
      : none('No bills yet. I’ll add them from your letters and statements.')
  );
  $('billSum').textContent = [
    left_ ? `${whole(left_)} still to pay this month.` : '',
    regular.length > 1 ? `Regular payments come to about ${whole(sum)} a month.` : '',
  ]
    .filter(Boolean)
    .join(' ');
  $('billSum').hidden = !$('billSum').textContent;
  keyed(
    $('files'),
    M.files.map((f) => [
      f.id,
      [f, busy],
      () =>
        el(
          'li',
          {},
          el('span', {}, f.name, el('small', {}, `${longPast(f.from)} to ${longPast(f.to)}`)),
          el(
            'button',
            {
              class: 'act',
              type: 'button',
              'aria-label': `Remove ${f.name}`,
              onclick: () =>
                act('drop', async () => {
                  await api('money/drop', { id: f.id });
                  toast('Statement removed.');
                }),
            },
            'Remove'
          )
        ),
    ])
  );
  $('filesBox').hidden = !M.files.length;
}
let budgeting = false;
$('give2').onclick = () => hand();
$('write2').onclick = () => write();
for (const b of document.querySelectorAll('[data-statement]')) b.onclick = () => $('file').click();

if (invited && invited[1] !== me) arrival(invited[1]);
else {
  if (invited) history.replaceState(null, '', location.pathname);
  refresh().then(shared).then(cameBack);
}
if (!(invited && invited[1] !== me))
  setInterval(() => {
    if (!busy && !undoing && !editing && !document.hidden) refresh();
  }, 4000);
document.addEventListener('visibilitychange', () => {
  if (!document.hidden && !busy && S) refresh();
});
