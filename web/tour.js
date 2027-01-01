'use strict';

const mineFrom = () => {
  const runs = new Set(S.proposals.filter((p) => p.given).map((p) => p.id));
  return S.links.filter((l) => runs.has(l.run) && l.status === 'done');
};
const trip = () => {
  const l = mineFrom().find((l) => l.kind === 'event' && /zoo/i.test(l.what));
  return l && rowOf(l);
};
const inNeeds = (re) => [...$('needList').children].find((li) => re.test(li.textContent)),
  buttonIn = (li, re) =>
    li && [...li.querySelectorAll('button')].find((b) => re.test(b.textContent));
const navTo = (v) =>
  document.querySelector(`#nav a:nth-child(${VIEWS.findIndex((x) => x[0] === v) + 1})`);
const on = (v, head, then) =>
  view === v ? then() : [navTo(v), head, `Open ${VIEWS.find((x) => x[0] === v)[1]}.`];
const chips = (list) =>
  el(
    'div',
    { class: 'tries' },
    list.map((t) =>
      el('button', { class: 'btn small', type: 'button', onclick: () => typeIn(t) }, t)
    )
  );
const ahead_ = (k) => S.ahead.some((a) => a.kind === k),
  sent = () => S.proposals.find((p) => p.mail),
  dinners = () => S.proposals.find((p) => p.recipe === 'dinners'),
  open_ = (p) => p && ['waiting', 'partly'].includes(p.status);
const nextUp = () =>
  el(
    'button',
    {
      class: 'btn main',
      type: 'button',
      onclick: () => {
        tick(TOUR[tourAt()]);
        draw();
      },
    },
    'Next'
  );

const STEPS = {
  move: ['Getting started'],
  today: [
    'Today',
    () =>
      on('today', 'Go to Today', () => [
        buttonIn(inNeeds(/library/i), /Done/) || inNeeds(/library/i),
        'This is what needs doing today',
        'The library books were due back yesterday. Press Done to say they’ve been returned.',
      ]),
    () => !S.reminders.some((r) => /library/i.test(r.text)),
  ],
  rain: [
    'Today',
    () =>
      on('today', 'Go back to Today', () => [
        buttonIn(inNeeds(/soccer/i), /Remind/) || inNeeds(/soccer/i),
        'It’s going to rain on Leo’s soccer',
        'Marley checks the weather for anything outdoors. Press the button to get a reminder about what to bring.',
      ]),
    () => !ahead_('weather'),
    () => ahead_('weather'),
  ],
  clash: [
    'Today',
    () =>
      on('today', 'Go back to Today', () => [
        buttonIn(inNeeds(/overlap/i), /dentist/i) || inNeeds(/overlap/i),
        'These two are at the same time',
        'Mia’s dentist overlaps with the parent-teacher meeting. Press the dentist button and change the start time to 2pm.',
      ]),
    () => !ahead_('clash'),
    () => ahead_('clash'),
  ],
  letter: ['Letters and mail'],
  fix: ['Letters and mail'],
  cal: [
    'Letters and mail',
    () => {
      const e = trip(),
        day = e.start.slice(0, 10);
      if (view !== 'calendar')
        return [
          navTo('calendar'),
          'See what got added',
          `“${e.title}” is on the calendar now. Open the calendar to find it.`,
        ];
      if (picked !== day)
        return showing !== day.slice(0, 7)
          ? [
              $(day > showing ? 'calNext' : 'calBack'),
              'It’s in a different month',
              'Use the arrow to get to the month the trip is in.',
            ]
          : [
              document.querySelector(`[data-day="${day}"]`).closest('.cell'),
              'Here’s the trip',
              `Press ${fullDay(day)} to see what’s on. If a plan changes, you can drag it to another day.`,
            ];
      return [
        [...$('dayList').querySelectorAll('.open')].find((b) => b.textContent.startsWith(e.title)),
        'Open the trip',
        'You can edit anything Marley adds, in case it got something wrong.',
      ];
    },
    null,
    () => trip(),
  ],
  bill: ['Letters and mail'],
  mail: [
    'Letters and mail',
    () =>
      sent() &&
      on('today', 'You have a new email', () => [
        buttonIn(inNeeds(/booster/i), /Add/) || inNeeds(/booster/i),
        'Marley asks when it doesn’t know the sender',
        'This is the vet’s first email. Press Add, and it won’t ask about the vet again.',
      ]),
    () => sent() && !open_(sent()),
  ],
  say: [
    'Telling and asking',
    () => [
      $('ask'),
      'Tell Marley something',
      S.ai.on
        ? 'You can put a few things in one message. Pick one of these, or type your own.'
        : 'Pick one of these, or type your own.',
      chips(S.trial.say),
    ],
  ],
  ask: [
    'Telling and asking',
    () => [
      $('ask'),
      'Now ask a question',
      'Marley keeps every letter you give it, so you can ask instead of looking through them.',
      chips(S.trial.ask),
    ],
  ],
  money: ['Money'],
  pay: [
    'Money',
    () =>
      on('money', 'Look at the spending', () => [
        $('spend').querySelector('.bar-row'),
        'They spend the most on this',
        'Press it to see each payment.',
      ]),
    null,
    () => S.money.files.length > 1,
  ],
  price: [
    'Money',
    () =>
      on('today', 'Marley found something', () => [
        buttonIn(inNeeds(/went up/i), /Update/) || inNeeds(/went up/i),
        'One of their bills went up',
        'The bank statement shows a higher price than the bill they had saved. Press Update to fix it.',
      ]),
    () => !ahead_('price'),
    () => ahead_('price'),
  ],
  dinners: [
    'Bigger jobs',
    () =>
      open_(dinners())
        ? on('today', 'Your dinners are ready', () => [
            $('needList').querySelector('.card .btn.main') || inNeeds(/dinner/i),
            'Check the plan, then add it',
            'Busy evenings get quick meals, and there are no nuts because Leo is allergic. The ingredients go on the shopping list.',
          ])
        : [
            $('ask'),
            'Ask for something bigger',
            'Marley can plan a week of dinners around what’s already on the calendar.',
            el(
              'div',
              { class: 'tries' },
              el(
                'button',
                { class: 'btn small', type: 'button', onclick: () => ask({ recipe: 'dinners' }) },
                'Plan this week’s dinners'
              )
            ),
          ],
    () => dinners() && !open_(dinners()),
  ],
  write: [
    'Bigger jobs',
    () => [
      $('ask'),
      'Have it write an email',
      'The gym’s letter explains how to cancel, so Marley uses that. It writes the email and you send it.',
      chips([S.trial.cancel]),
    ],
  ],
  undo: [
    'Undo and settings',
    () => {
      if (!S.desk.item.some((i) => i.got))
        return on('today', 'Try undoing something', () => [
          $('todayShop').querySelector('.box'),
          'Check something off the list',
          'It doesn’t matter which one.',
        ]);
      const b = $('toast').hidden ? null : $('toast').querySelector('button');
      return b
        ? [b, 'Now undo it', 'Press Undo. It works for almost everything Marley does.']
        : [$('ask'), 'Now undo it', 'You can also ask for it in words.', chips(['Undo that'])];
    },
    null,
    () => S.desk.item.length,
  ],
  auto: [
    'Undo and settings',
    () =>
      on('settings', 'One last thing, in Settings', () => [
        $('firstSet'),
        'Choose how much Marley does by itself',
        'Right now it adds things as soon as it reads them. If you’d rather check first, pick Show me first.',
        nextUp(),
      ]),
  ],
};
const TOUR = Object.keys(STEPS),
  TOUR_END = TOUR.length;
const ticked = (k) => S.trial.done.includes(k);
const tick = (k) => {
  if (!S || !S.trial || ticked(k)) return;
  S.trial.done.push(k);
  if (k !== 'today' && k !== 'undo') $('toast').hidden = true;
  api('trial', { what: 'done', part: k }).catch(() => {});
};
const hit = (k) => {
  if (S && TOUR[tourAt()] === k) tick(k);
};
let strolling = false;
function tourAt() {
  if (!S || !S.trial || strolling) return null;
  const past = Math.max(-1, ...S.trial.done.map((k) => TOUR.indexOf(k))),
    n = TOUR.findIndex((k, i) => i > past && !(STEPS[k][3] && !STEPS[k][3]()));
  return n < 0 ? TOUR_END : n;
}
const coaching = () => ['say', 'ask', 'write'].includes(TOUR[tourAt()]);
const leave = (done) => {
  store.set('tour-left', done ? 'done' : 'left');
  location.hash = '';
};
const progress = (at) =>
  el(
    'div',
    {
      class: 'prog',
      role: 'img',
      'aria-label': `Step ${at + 1} of ${TOUR_END}, ${STEPS[TOUR[at]][0]}`,
    },
    el('span', {}, STEPS[TOUR[at]][0]),
    el('i', {}, el('b', { style: `width:${Math.round((at / TOUR_END) * 100)}%` })),
    el('span', {}, `${at + 1} of ${TOUR_END}`)
  );
const skips = () =>
  el(
    'div',
    { class: 'skips' },
    el(
      'button',
      {
        class: 'act',
        type: 'button',
        onclick: () => {
          tick(TOUR[tourAt()]);
          draw();
        },
      },
      'Skip this'
    ),
    el('button', { class: 'act', type: 'button', onclick: () => finish() }, 'End tour')
  );

function lift(kid, label, give) {
  let from = null,
    moved = false,
    gone = false;
  const box = $('ask');
  const fly = () => {
    if (gone || busy) return;
    gone = true;
    const a = e.getBoundingClientRect(),
      b = box.getBoundingClientRect(),
      end = () => {
        e.style.visibility = 'hidden';
        document.body.classList.remove('holding');
        give();
      };
    if (still.matches || !e.animate) return end();
    const was = e.style.transform || 'none',
      an = e.animate(
        [
          { transform: was, opacity: 1 },
          {
            transform: `translate(${b.left + b.width / 2 - a.left - a.width / 2 + (from ? from.dx : 0)}px,${b.top + b.height / 2 - a.top - a.height / 2 + (from ? from.dy : 0)}px) scale(.08)`,
            opacity: 0.2,
          },
        ],
        { duration: 420, easing: 'cubic-bezier(.5,0,.8,.6)' }
      );
    an.onfinish = end;
    an.oncancel = end;
  };
  const over = (y) => y < $('bar').getBoundingClientRect().bottom + 30,
    drop = () => {
      from = null;
      document.body.classList.remove('holding');
      e.classList.remove('up');
      e.style.transform = '';
    };
  const e = el(
    'button',
    {
      class: 'lift',
      type: 'button',
      disabled: !!busy,
      onclick: () => {
        if (moved) {
          moved = false;
          return;
        }
        from = null;
        fly();
      },
      onpointerdown: (x) => {
        if (x.pointerType !== 'mouse' || x.button) return;
        from = { x: x.clientX, y: x.clientY, dx: 0, dy: 0 };
        moved = false;
        e.setPointerCapture(x.pointerId);
      },
      onpointermove: (x) => {
        if (!from || gone) return;
        from.dx = x.clientX - from.x;
        from.dy = x.clientY - from.y;
        if (!moved && Math.hypot(from.dx, from.dy) < 6) return;
        moved = true;
        document.body.classList.add('holding');
        e.classList.add('up');
        $('ask').classList.toggle('ready', over(x.clientY));
        e.style.transform = `translate(${from.dx}px,${from.dy}px) rotate(-2deg)`;
      },
      onpointerup: (x) => {
        if (!from || !moved) {
          from = null;
          return;
        }
        $('ask').classList.remove('ready');
        over(x.clientY) ? fly() : drop();
      },
      onpointercancel: () => {
        moved = false;
        drop();
      },
    },
    el('span', { class: 'hid' }, `${label}. `),
    kid
  );
  return e;
}

const ROOMS = [
  [
    'people',
    'Leo, Mia, Jo and Grandma Rose',
    'Their birthdays, allergies and shoe sizes, and Biscuit the dog.',
  ],
  [
    'week',
    'What’s on this week',
    'Soccer, ballet, the dentist and the vet. Two things are at the same time.',
  ],
  ['lists', 'To-dos and shopping', 'One of the to-dos is already late.'],
  ['bills', 'Six monthly bills', 'Rent, electricity, internet, the gym and so on.'],
  ['letters', 'Five old letters', 'From the school, the vet, the landlord, the gym and the pool.'],
  ['spending', 'Three months of spending', 'From their bank, sorted into groups.'],
];
let moving = -1;
async function moveIn() {
  moving = 0;
  draw();
  try {
    for (const [part] of ROOMS) {
      const wait = new Promise((ok) => setTimeout(ok, still.matches ? 80 : 750));
      await api('trial', { what: 'build', part });
      await wait;
      moving++;
      await refresh();
    }
    tick('move');
  } catch (e) {
    trouble(e.message);
  }
  moving = -1;
  draw();
  scrollTo(0, 0);
}
async function finish() {
  if (moving >= 0) return;
  go('today');
  scrollTo(0, 0);
  document.body.classList.add('leaving');
  $('coach').hidden = true;
  await new Promise((ok) => setTimeout(ok, still.matches ? 0 : 1100));
  try {
    await api('erase', {});
  } catch {}
  leave(true);
}

async function cameBack() {
  const how = store.get('tour-left');
  if (world || !how || !S) return;
  store.set('tour-left', '');
  await act('tour', async () => {
    await api('tour', { what: 'over' });
  });
  store.set('kept', '');
  draw();
  if (how === 'done') toast('This is your own home now. Add anything you like.');
}
const took = () => ({
  letters: S.proposals.filter((p) => p.letter).length,
  did: S.links.filter((l) => l.status === 'done').length,
});

let cardWas = null;

let keyWrong = '';
function tourKey() {
  const i = el('input', {
    type: 'password',
    id: 'tourkey',
    autocomplete: 'off',
    spellcheck: 'false',
    maxlength: '140',
  });
  return el(
    'form',
    {
      onsubmit: (e) => {
        e.preventDefault();
        const key = i.value.trim();
        if (!key) return i.focus();
        act('ownkey', async () => {
          keyWrong = '';
          try {
            await api('ai/own', { key });
            toast('The AI is on.');
          } catch (x) {
            keyWrong = x.message;
          }
        });
      },
    },
    el(
      'label',
      { class: 'field' },
      el('span', {}, 'The AI isn’t on yet. Add your Gemini key'),
      el(
        'div',
        { class: 'inline' },
        i,
        el(
          'button',
          { class: 'btn main', disabled: !!busy },
          busy === 'ownkey' ? 'Checking' : 'Turn it on'
        )
      )
    ),
    keyWrong ? el('p', { class: 'flag', role: 'alert' }, keyWrong) : '',
    el(
      'p',
      { class: 'hint' },
      'Google gives you one for free. ',
      el(
        'a',
        { href: 'https://aistudio.google.com/apikey', target: '_blank', rel: 'noopener' },
        'Get a key'
      ),
      '. The tour works without it, but the AI is most of what you’d be seeing. What you type here goes to Google, which may use it to improve its services.'
    )
  );
}

function drawTour() {
  $('trial').hidden = world !== 'tour';
  $('trialEnd').onclick = () => finish();
  document.body.dataset.tour = '';
  if (world !== 'tour') return drawOffer();
  const at = tourAt(),
    step = TOUR[at],
    box = $('tour'),
    fine = matchMedia('(hover:hover) and (pointer:fine)').matches;
  if (
    at != null &&
    at < TOUR_END &&
    ((step === 'fix' && !scan && !busy) ||
      (STEPS[step][2] && !busy && !document.querySelector('dialog[open]') && STEPS[step][2]()))
  ) {
    tick(step);
    return draw();
  }
  document.body.dataset.tour = at == null ? '' : step || 'end';
  if (
    at == null ||
    !(
      at === TOUR_END ||
      ['move', 'letter', 'bill', 'money'].includes(step) ||
      (step === 'mail' && !sent())
    )
  ) {
    cardWas = null;
    return keyed(box, []);
  }
  if (cardWas !== at) {
    cardWas = at;
    setTimeout(() => scrollTo(0, 0));
  }
  const how = fine ? 'Drag it to the box at the top, or click it.' : 'Tap it to hand it over.',
    head = (h, t) => [at < TOUR_END ? progress(at) : '', el('h2', {}, h), el('p', {}, t)],
    hold = (kid, label, give) => el('div', { class: 'desk' }, lift(kid, label, give));
  const bank = () =>
    el(
      'figure',
      { class: 'paper bank' },
      el('div', { class: 'from' }, 'This week’s spending'),
      el(
        'div',
        { class: 'typed' },
        'GREENLEAF GROCERY\nFILMBOX\nPIZZA PLACE\nPIZZA PLACE\nMORNING STAR COFFEE'
      )
    );
  const cards = {
    move: () => [
      head(
        'This is the Parker family',
        'They have two kids, a dog and a busy week. You’ll use Marley to run their home for about five minutes. It’s separate from your own account, and it gets deleted when you’re done.'
      ),
      el(
        'ol',
        { class: 'rooms' },
        ROOMS.map(([, a, b], i) =>
          el(
            'li',
            { class: i < moving ? 'in' : i === moving ? 'now' : '' },
            el('i', { 'aria-hidden': 'true' }),
            el('div', {}, el('b', {}, a), el('small', {}, b))
          )
        )
      ),
      moving < 0 && !S.ai.there ? tourKey() : '',
      moving < 0
        ? el(
            'div',
            { class: 'go' },
            el(
              'button',
              { class: S.ai.there ? 'btn main' : 'btn', type: 'button', onclick: moveIn },
              S.ai.there ? 'Start the tour' : 'Start without AI'
            ),
            el('button', { class: 'act', type: 'button', onclick: () => leave(false) }, 'Not now')
          )
        : el(
            'p',
            { role: 'status', class: 'hint' },
            ROOMS[moving] ? `Adding: ${ROOMS[moving][1]}` : 'Ready'
          ),
    ],
    letter: () => [
      head(
        'A letter comes home from school',
        `Marley will find the dates, the money and what to bring. ${how}`
      ),
      hold(paper(S.you.letter, false), 'Give Marley the letter from school', () =>
        act('give', async () => {
          await landed(await api('trial', { what: 'letter' }));
          tick('letter');
        })
      ),
      skips(),
    ],
    bill: () => [
      head(
        'This month’s electric bill',
        `They normally pay about ${cash({ currency: S.money.symbol, amount: 84 })}, so see if Marley notices anything. ${how}`
      ),
      hold(paper(S.trial.electric, false), 'Give Marley the electric bill', () =>
        act('give', async () => landed(await api('trial', { what: 'bill' })))
      ),
      skips(),
    ],
    mail: () => [
      head(
        'Letters can come by email too',
        `Marley has its own email address that you can forward things to. Here’s one from the vet. ${how}`
      ),
      hold(
        el(
          'figure',
          { class: 'paper envelope' },
          el('div', { class: 'from' }, 'Riverside Vets'),
          el('div', {}, 'Biscuit’s booster')
        ),
        'Let the vet’s email arrive',
        () =>
          act('give', async () => {
            await api('trial', { what: 'mail' });
            go('today');
          })
      ),
      skips(),
    ],
    money: () => [
      head(
        'Add a bank statement',
        `Marley sorts the payments into groups and points out anything that looks wrong. ${how}`
      ),
      hold(bank(), 'Give Marley this week’s statement', () =>
        act('give', async () => {
          await api('trial', { what: 'statement' });
          tick('money');
          go('money');
        })
      ),
      skips(),
    ],
  };
  keyed(box, [
    [
      'card' + at,
      [at, busy, moving, S.ai.there, keyWrong],
      () =>
        el(
          'article',
          { class: 'tour' },
          at === TOUR_END
            ? [
                head(
                  'That’s the end of the tour',
                  `Marley read ${words(took().letters, 'letter')} and did ${words(took().did, 'thing')} along the way. This family’s home is deleted when you finish, with anything you added to it. Yours starts empty.`
                ),
                el(
                  'div',
                  { class: 'go' },
                  el(
                    'button',
                    { class: 'btn main', type: 'button', disabled: !!busy, onclick: finish },
                    'Start my own'
                  ),
                  el(
                    'button',
                    {
                      class: 'btn',
                      type: 'button',
                      onclick: () => {
                        strolling = true;
                        draw();
                      },
                    },
                    'Keep looking around'
                  )
                ),
              ]
            : cards[step]()
        ),
    ],
  ]);
}

function drawOffer() {
  const t = S.you.tour,
    box = $('tour'),
    over = (what) => act('tour', () => api('tour', { what }));
  keyed(
    box,
    world || t.over
      ? []
      : [
          [
            'offer',
            [t.samples, busy],
            () =>
              el(
                'article',
                { class: 'tour' },
                t.samples
                  ? [
                      el('h2', {}, 'Remove the example letters?'),
                      el('p', {}, 'They’re left over from the tour you took before.'),
                      el(
                        'div',
                        { class: 'go' },
                        el(
                          'button',
                          { class: 'btn main', type: 'button', onclick: () => over('clear') },
                          'Remove them'
                        ),
                        el(
                          'button',
                          { class: 'btn', type: 'button', onclick: () => over('over') },
                          'Keep them'
                        )
                      ),
                    ]
                  : [
                      el('h2', {}, 'Want a quick tour?'),
                      el(
                        'p',
                        {},
                        'It takes about five minutes. You use Marley to run a family’s home, so you read their mail, fix a clash and plan their dinners. Nothing gets added to your own account.'
                      ),
                      el(
                        'div',
                        { class: 'go' },
                        el(
                          'button',
                          {
                            class: 'btn main',
                            type: 'button',
                            onclick: () => {
                              location.hash = 'tour';
                            },
                          },
                          'Start'
                        ),
                        el(
                          'button',
                          {
                            class: 'btn',
                            type: 'button',
                            disabled: !!busy,
                            onclick: () => over('over'),
                          },
                          'Skip'
                        )
                      ),
                    ]
              ),
          ],
        ]
  );
}

let lit = null,
  coachAt = '',
  typing = 0;
function typeIn(text) {
  clearInterval(typing);
  typing = 0;
  const q = $('q');
  q.value = '';
  let n = 0;
  if (still.matches) {
    q.value = text;
    return drawCoach();
  }
  typing = setInterval(() => {
    q.value = text.slice(0, ++n);
    if (n >= text.length) {
      clearInterval(typing);
      typing = 0;
      drawCoach();
    }
  }, 16);
}
function drawCoach() {
  const c = $('coach'),
    at = S ? tourAt() : null,
    how = at != null && at < TOUR_END && STEPS[TOUR[at]][1],
    to =
      !how ||
      document.querySelector('dialog[open]') ||
      busy ||
      moving >= 0 ||
      document.body.classList.contains('leaving')
        ? null
        : how();
  if (lit && (!to || lit !== to[0])) {
    lit.classList.remove('lit');
    lit = null;
  }
  if (!to || !to[0]) {
    c.hidden = true;
    return;
  }
  const [target, head, text, more] = to,
    typed = $('q').value.trim(),
    ready = more && target === $('ask') && !typing && typed,
    sig = `${at}${head}${text}${!!ready}`;
  lit = target;
  target.classList.add('lit');
  if (coachAt !== sig || c.hidden) {
    const had = c.contains(document.activeElement);
    coachAt = sig;
    c.replaceChildren(
      progress(at),
      el('div', { role: 'status' }, el('h2', {}, head), el('p', {}, text)),
      more || '',
      ready
        ? el(
            'button',
            { class: 'btn main', type: 'button', onclick: () => $('ask').requestSubmit() },
            TOUR[at] === 'ask' ? 'Ask it' : 'Tell Marley'
          )
        : '',
      skips()
    );
    c.hidden = false;
    const seen = () => {
      if (lit !== target || c.hidden) return;
      const r = target.getBoundingClientRect();
      if (
        (r.top < 90 || r.bottom > innerHeight - 90) &&
        !$('bar').contains(target) &&
        !$('nav').contains(target) &&
        !$('toast').contains(target)
      )
        target.scrollIntoView({ block: 'center' });
      place();
    };
    seen();
    setTimeout(seen, 60);
    if (had) {
      const b = c.querySelector('.btn');
      if (b) b.focus({ preventScroll: true });
    }
  }
  place();
}
function place() {
  const c = $('coach');
  if (c.hidden || !lit) return;
  const r = lit.getBoundingClientRect(),
    w = c.offsetWidth,
    h = c.offsetHeight,
    gap = 14,
    phone = innerWidth < 700,
    below = r.bottom + gap + h < innerHeight - (phone ? 80 : 10),
    above = r.top - gap - h > 10,
    side =
      ((!below && !above) || (!phone && $('nav').contains(lit))) && r.right + gap + w < innerWidth;
  const x = side
      ? r.right + gap
      : Math.max(12, Math.min(innerWidth - w - 12, r.left + Math.min(r.width / 2, 60) - 40)),
    y_ = side
      ? Math.max(10, Math.min(innerHeight - h - 10, r.top))
      : below
        ? r.bottom + gap
        : above
          ? r.top - gap - h
          : innerHeight - h - (phone ? 90 : 10);
  const y = Math.max(8, Math.min(innerHeight - h - (phone ? 84 : 8), y_));
  c.style.left = `${x}px`;
  c.style.top = `${y}px`;
  const t = $('toast'),
    b = t.getBoundingClientRect();
  if (
    !t.hidden &&
    !t.contains(lit) &&
    b.top < y + h &&
    b.bottom > y &&
    b.left < x + w &&
    b.right > x
  )
    t.hidden = true;
  c.dataset.side = side ? 'right' : below ? 'below' : above ? 'above' : 'over';
  c.style.setProperty('--at', `${Math.max(18, Math.min(w - 30, r.left + r.width / 2 - x - 7))}px`);
}
addEventListener('scroll', place, { passive: true });
addEventListener('resize', place);
for (const d of document.querySelectorAll('dialog'))
  d.addEventListener('close', () =>
    setTimeout(() => {
      if (d.id === 'write') hit('write');
      if (S && !wants()) draw();
    })
  );
