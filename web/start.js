'use strict';

let first = null;
const wants = () => S && !S.you.welcomed && !S.practice;
function paper(letter, notes) {
  return el(
    'figure',
    { class: 'paper' },
    el('div', { class: 'from' }, letter.from),
    el(
      'div',
      { class: 'typed' },
      letter.parts.map(([t, n], i) =>
        n
          ? [el('mark', {}, t), notes ? el('em', {}, n) : '']
          : notes && i
            ? t.replace(/^\.\n/, '')
            : t
      )
    )
  );
}
function personRow() {
  const row = el(
    'div',
    { class: 'person' },
    el('input', {
      type: 'text',
      'aria-label': 'Name',
      placeholder: 'Name',
      autocomplete: 'off',
      maxlength: '40',
    }),
    ...(S.you.us
      ? [monthPick('', 'Birthday'), dayPick('', 'Birthday')]
      : [dayPick('', 'Birthday'), monthPick('', 'Birthday')]),
    el(
      'button',
      {
        class: 'act',
        type: 'button',
        'aria-label': 'Remove this person',
        onclick: () => {
          const box = row.parentElement;
          row.remove();
          if (!box.children.length) box.append(personRow());
        },
      },
      'Remove'
    )
  );
  return row;
}
function peopleIn(box) {
  return [...box.children]
    .map((r) => {
      const [a, b] = r.querySelectorAll('select'),
        [day, month] = S.you.us ? [b, a] : [a, b];
      return {
        row: r,
        name: r.querySelector('input').value.trim(),
        day: day.value,
        month: month.value,
        first: a,
      };
    })
    .filter((p) => p.name || p.day || p.month)
    .map((p) => {
      if (!p.name) {
        p.row.querySelector('input').focus();
        throw Error('Whose birthday is that? Add a name, or remove the line.');
      }
      if (!p.day || !p.month) {
        p.first.focus();
        throw Error(`When is ${p.name}’s birthday? Choose the day and the month.`);
      }
      return { name: p.name, birthday: `${p.month}-${p.day}` };
    });
}

function keyStep(ai, a, check, choose, go, said, again) {
  const i = el('input', {
      type: 'password',
      id: 'firstkey',
      autocomplete: 'off',
      spellcheck: 'false',
      maxlength: '140',
    }),
    links = a.options.some((o) => o.url),
    b = el('button', { class: 'btn main' }, 'Turn it on');
  const save = async (e) => {
    e.preventDefault();
    if (!i.value.trim()) return i.focus();
    b.disabled = true;
    b.textContent = 'Checking';
    said.textContent = '';
    try {
      await api('ai/own', { key: i.value.trim() });
      S = await api('state');
      go(2);
    } catch (x) {
      said.textContent = x.message;
      b.disabled = false;
      b.textContent = 'Turn it on';
      i.focus();
    }
  };
  ai.replaceChildren(
    el('h1', { tabindex: '-1' }, 'Turn on your AI'),
    el(
      'p',
      { class: 'big' },
      'This is what does the thinking. It reads your letters, works out what you mean, makes plans, writes emails and answers questions.'
    ),
    el(
      'form',
      { onsubmit: save },
      el('label', { class: 'field' }, el('span', {}, 'Your Gemini key'), i),
      el(
        'p',
        { class: 'hint' },
        'Google gives you one for free. ',
        el(
          'a',
          { href: 'https://aistudio.google.com/apikey', target: '_blank', rel: 'noopener' },
          'Get a key'
        ),
        ', copy it and paste it here. I keep it encrypted and never show it again. The words you type, your lists and the text of your letters go to Google, which may use them to improve its services.'
      ),
      said,
      el(
        'div',
        { class: 'go' },
        b,
        el(
          'button',
          { class: 'act', type: 'button', onclick: () => choose(false) },
          'Carry on without AI'
        ),
        el('button', { class: 'act', type: 'button', onclick: () => go(0) }, 'Back')
      )
    ),
    links
      ? el(
          'div',
          {},
          el('h2', {}, 'Or connect one on Fly.io'),
          plugs(),
          el(
            'button',
            { class: 'btn', type: 'button', onclick: (e) => check(e.currentTarget) },
            'Check again'
          )
        )
      : ''
  );
  if (again) ai.querySelector('h1').focus({ preventScroll: true });
}
function firstPage() {
  const wrong = el('p', { class: 'say', role: 'alert', hidden: true }),
    fail = (t) => {
      wrong.textContent = t;
      wrong.hidden = !t;
    };
  const name = el('input', {
    type: 'text',
    id: 'myname',
    autocomplete: 'given-name',
    maxlength: '40',
  });
  const one = el(
    'form',
    {
      class: 'step',
      onsubmit: (e) => {
        e.preventDefault();
        go(1);
      },
    },
    el('h1', {}, 'Snap the letter. Skip the paperwork.'),
    el(
      'p',
      { class: 'big' },
      'I’m Marley, an AI agent for your home. Give me a letter or a bank statement, or just tell me what you need. I’ll work out what needs doing, do it, and show you what I did.'
    ),
    el('label', { class: 'field' }, el('span', {}, 'What’s your first name?'), name),
    el(
      'div',
      { class: 'go' },
      el('button', { class: 'btn main' }, 'Get started'),
      el(
        'button',
        {
          class: 'act',
          type: 'button',
          onclick: () => {
            location.hash = 'tour';
          },
        },
        'Take the tour first'
      )
    ),
    signedIn()
      ? ''
      : el(
          'p',
          { class: 'have' },
          'Already have an account? ',
          el('button', { class: 'act', type: 'button', onclick: () => openSign('in') }, 'Sign in')
        ),
    el(
      'p',
      { class: 'have' },
      el('a', { class: 'act', href: 'overview.html' }, 'Overview of the project (for judges)')
    ),
    el(
      'p',
      { class: 'fine' },
      `${S.pinecone.connected ? 'Everything you add is encrypted, both here and in the backup, with a key that only your home has.' : 'Everything you add is encrypted with a key that only your home has.'} I never spend money, and I never write to anyone but you.`
    )
  );
  const people = el('div', { class: 'people' }, personRow()),
    chip = (f) =>
      el(
        'button',
        {
          type: 'button',
          'aria-pressed': 'false',
          onclick: (e) => {
            const b = e.currentTarget;
            b.setAttribute('aria-pressed', String(b.getAttribute('aria-pressed') !== 'true'));
          },
        },
        f
      );
  const diets = S.you.food.slice(0, 3).map(chip),
    avoid = S.you.food.slice(3).map(chip);
  diets.forEach((b) =>
    b.addEventListener('click', () =>
      diets.forEach((x) => {
        if (x !== b) x.setAttribute('aria-pressed', 'false');
      })
    )
  );
  const done = async (skip, b) => {
    fail('');
    try {
      const who = skip ? [] : peopleIn(people);
      b.disabled = true;
      const said = await api('welcome', {
        name: name.value,
        people: who,
        town: skip ? '' : town.value.trim(),
        food: skip
          ? []
          : [...diets, ...avoid]
              .filter((x) => x.getAttribute('aria-pressed') === 'true')
              .map((x) => x.textContent),
      });
      S = said;
      first = null;
      if (S.townWrong) toast(S.townWrong);
      await refresh();
      scrollTo(0, 0);
      const h = document.querySelector('#tour .btn.main, #tour .lift');
      if (h) h.focus({ preventScroll: true });
    } catch (e) {
      fail(e.message);
      b.disabled = false;
    }
  };
  const ai = el('div', { class: 'step', hidden: true }),
    brain = (again) => {
      const a = S.ai,
        choose = async (on) => {
          try {
            if (a.there) await api('ai', { on });
            go(2);
          } catch (e) {
            look1.textContent = e.message;
          }
        },
        look1 = el('p', { class: 'hint', role: 'status' });
      const check = async (b) => {
        b.disabled = true;
        b.textContent = 'Checking';
        try {
          S = await api('connect', {});
          brain(true);
          if (!S.ai.there)
            ai.querySelector('[role=status]').textContent =
              'Nothing’s connected yet. It can take a few seconds after you finish on Fly.io.';
        } catch (e) {
          look1.textContent = e.message;
          b.disabled = false;
          b.textContent = 'Check again';
        }
      };
      if (!a.there) return keyStep(ai, a, check, choose, (n) => go(n), look1, again);
      ai.replaceChildren(
        el('h1', { tabindex: '-1' }, 'Turn on your AI'),
        el(
          'p',
          { class: 'big' },
          'This is what does the thinking. It reads your letters, works out what you mean, makes plans, writes emails and answers questions.'
        ),
        plugs(),
        el('p', { class: 'hint' }, aiSays().split('. ').slice(1).join('. ')),
        look1,
        el(
          'div',
          { class: 'go' },
          el(
            'button',
            { class: 'btn main', type: 'button', onclick: () => choose(true) },
            `Turn on ${a.name}`
          ),
          el(
            'button',
            { class: 'act', type: 'button', onclick: () => choose(false) },
            'Carry on without AI'
          ),
          el('button', { class: 'act', type: 'button', onclick: () => go(0) }, 'Back')
        )
      );
      if (again) ai.querySelector('h1').focus({ preventScroll: true });
    };
  brain();
  const two = el(
    'form',
    {
      class: 'step',
      hidden: true,
      onsubmit: (e) => {
        e.preventDefault();
        keep(false, two.querySelector('.main'));
      },
    },
    el('h1', { tabindex: '-1' }, 'A few optional questions'),
    el('p', { class: 'big' }, 'You can skip any of these and change them later.'),
    el('h2', {}, 'Birthdays to remember'),
    el('p', { class: 'hint' }, 'I’ll remind you in time to get a present.'),
    people,
    el(
      'button',
      {
        class: 'act',
        type: 'button',
        onclick: () => {
          people.append(personRow());
          people.lastElementChild.querySelector('input').focus();
        },
      },
      'Add another'
    ),
    el('h2', {}, 'Food'),
    el('p', { class: 'hint' }, 'I’ll use this when you ask me to plan dinners.'),
    el(
      'div',
      { class: 'chips' },
      el('div', { role: 'group', 'aria-label': 'Diet' }, el('span', {}, 'Diet'), diets),
      el('div', { role: 'group', 'aria-label': 'Allergies' }, el('span', {}, 'Allergies'), avoid)
    ),
    el('h2', {}, el('label', { for: 'mytown' }, 'Your town')),
    el('p', { class: 'hint' }, 'So I can warn you when the weather could spoil a plan.'),
    el('input', {
      type: 'text',
      id: 'mytown',
      class: 'town',
      autocomplete: 'address-level2',
      maxlength: '80',
      placeholder: S.you.us ? 'Austin, Texas' : 'Leeds',
    }),
    wrong,
    el(
      'div',
      { class: 'go' },
      el('button', { class: 'btn main' }, 'Continue'),
      el(
        'button',
        { class: 'btn', type: 'button', onclick: (e) => keep(true, e.currentTarget) },
        'Skip'
      ),
      el('button', { class: 'act', type: 'button', onclick: () => go(1) }, 'Back')
    )
  );
  const town = two.querySelector('#mytown');
  two.addEventListener('input', () => fail(''));

  let skipped = false;
  const four = signForm(
    'up',
    async () => {
      newKey();
      await done(skipped, four.querySelector('.main'));
    },
    [
      el(
        'button',
        { class: 'btn', type: 'button', onclick: (e) => done(skipped, e.currentTarget) },
        'Not now'
      ),
      el('button', { class: 'act', type: 'button', onclick: () => go(2) }, 'Back'),
    ]
  );
  four.hidden = true;
  const keep = (skip, b) => {
    fail('');
    if (!skip) {
      try {
        peopleIn(people);
      } catch (e) {
        return fail(e.message);
      }
    }
    skipped = skip;
    if (!S.account || signedIn()) return done(skip, b);
    go(3);
  };
  const side = el('div', { class: 'show' }, paper(S.you.letter, true));
  const go = (n) => {
    [one, ai, two, four].forEach((x, i) => {
      x.hidden = i !== n;
    });
    side.hidden = n !== 0;
    (n ? [one, ai, two, four][n].querySelector('h1') : name).focus({ preventScroll: true });
    scrollTo(0, 0);
  };
  return el(
    'main',
    { class: 'first' },
    el('div', { class: 'mark' }, 'Marley'),
    el('div', { class: 'two' }, el('div', {}, one, ai, two, four), side)
  );
}

function arrival(id) {
  const back = () => {
    history.replaceState(null, '', location.pathname);
    location.reload();
  };
  document.body.classList.add('at-first');
  $('first').replaceChildren(
    el(
      'main',
      { class: 'first' },
      el('div', { class: 'mark' }, 'Marley'),
      el(
        'div',
        { class: 'step' },
        el('h1', {}, 'Open this account here?'),
        el(
          'p',
          { class: 'big' },
          'This link opens an account from another device. Only continue if it’s yours, or if someone you live with shared it with you.'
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
                store.set('visitor-before', store.get('visitor') || '');
                store.set('visitor', id);
                store.set('kept', '1');
                back();
              },
            },
            'Open it'
          ),
          el('button', { class: 'btn', type: 'button', onclick: back }, 'Cancel')
        )
      )
    )
  );
}

const still = matchMedia('(prefers-reduced-motion:reduce)');
function placed(text, quote) {
  const esc = (w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'),
    w = quote.replace(/…$/, '').split(/\s+/).filter(Boolean),
    cut = /…$/.test(quote);
  for (const n of [6, 4, 3]) {
    if (w.length < n) continue;
    const a = w.slice(0, n).map(esc).join('\\s+'),
      z = w
        .slice(-Math.min(2, w.length - n))
        .map(esc)
        .join('\\s+');
    const m =
      (!cut && w.length > n + 1 && new RegExp(`${a}[\\s\\S]{0,400}?${z}`, 'i').exec(text)) ||
      new RegExp(`${a}[^.!?\\n]*`, 'i').exec(text);
    if (m) return [m.index, m.index + m[0].length];
  }
  return null;
}

let scan = null;
function review(p, photo, sure) {
  const text = p.letter.text,
    found = new Map();
  for (const c of p.changes) {
    const q = /^It says: ([\s\S]+?)(?:\. I |  ?I took | No time | I worked out |$)/.exec(
        c.why || ''
      ),
      at = q && placed(text, q[1]);
    if (!at) continue;
    at[1] += /^[.,;:!)]*/.exec(text.slice(at[1]))[0].length;
    const k = at.join();
    if (!found.has(k)) found.set(k, { at, ns: [] });
    found.get(k).ns.push(c.n);
  }
  const marks = [...found.values()].sort((a, b) => a.at[0] - b.at[0]);
  for (let n = 1; n < marks.length; n++)
    if (marks[n].at[0] < marks[n - 1].at[1]) {
      marks[n - 1].ns.push(...marks[n].ns);
      marks.splice(n--, 1);
    }
  const mine = (scan = { id: p.id, p, photo, sure, marks, shown: 0, fixing: false }),
    kids = [];
  let from = 0;
  marks.forEach((m, i) => {
    const pick_ = () => {
      if (i >= scan.shown) return;
      const l = m.ns.map((n) => gotLink(live(), n)).find((l) => l && canUndo(l));
      if (l) return amend(l);
      const c = live().changes.find((x) => m.ns.includes(x.n) && canEdit(x));
      if (c) {
        editing = `${scan.id}-${c.n}`;
        draw();
        const r = $('scanRows').querySelector('.edit');
        if (r) r.scrollIntoView({ block: 'nearest' });
      }
    };
    m.el = el(
      'mark',
      {
        tabindex: '-1',
        role: 'button',
        onclick: pick_,
        onkeydown: (e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            pick_();
          }
        },
      },
      text.slice(...m.at)
    );
    kids.push(text.slice(from, m.at[0]), m.el);
    from = m.at[1];
  });
  kids.push(text.slice(from));
  $('scanHead').textContent = p.letter.title;
  $('scanText').replaceChildren(...kids);
  const d = $('scan');
  d.oncancel = (e) => {
    e.preventDefault();
    scan && scan.shown < marks.length ? showAll() : shutScan();
  };
  d.onclick = (e) => {
    if (e.target === d && !editing) scan.shown < marks.length ? showAll() : shutScan();
  };
  drawScan();
  if (!d.open) d.showModal();
  $('scanPaper').scrollTop = 0;
  const step = () => {
    if (scan !== mine || mine.shown >= marks.length) return;
    mine.shown++;
    drawScan();
    marks[mine.shown - 1].el.scrollIntoView({ block: 'nearest' });
    setTimeout(step, still.matches ? 150 : Math.max(650, Math.min(1100, 3600 / marks.length)));
  };
  setTimeout(step, still.matches ? 200 : 900);
}
const live = () => S.proposals.find((p) => p.id === scan.id) || scan.p;
const showAll = () => {
  scan.shown = scan.marks.length;
  drawScan();
};
function shutScan(said) {
  const p = scan && live(),
    kept = p && ['waiting', 'partly'].includes(p.status) && left(p).length && said !== false;
  scan = null;
  editing = amending = null;
  hit('fix');
  hit('bill');
  $('scan').close();
  document.body.append($('toast'));
  draw();
  if (kept) toast('I’ve left this on Today for later.');
}
function fixWords() {
  scan.fixing = true;
  const b = $('scanWords').querySelector('textarea');
  b.value = scan.p.letter.text;
  drawScan();
  b.focus({ preventScroll: true });
  b.setSelectionRange(0, 0);
  $('scanWords').onsubmit = (e) => {
    e.preventDefault();
    const t = b.value.trim(),
      was = scan;
    if (!t) return b.focus();
    if (t === was.p.letter.text.trim()) {
      was.fixing = false;
      return drawScan();
    }
    act('give', async () => {
      if (was.id) await api('dismiss', { id: was.id });
      if (was.p.paper) await api('paper/drop', { id: was.p.paper });
      editing = null;
      await landed(await api('give', { name: 'Pasted', text: t }), { photo: was.photo });
    });
  };
  $('scanBack').onclick = () => {
    scan.fixing = false;
    drawScan();
  };
}

const KINDS = {
  cancel: ['Cancel something', 'What do you want to cancel?', 'gym membership'],
  refund: ['Ask for a refund', 'What was it for?', 'the kettle I bought'],
  repair: ['Report a problem at home', 'What’s wrong?', 'the heating isn’t working'],
  absence: ['Explain an absence', 'Who’s away, and when?', 'Leo is sick today'],
  complain: ['Make a complaint', 'What’s it about?', 'a delivery that never came'],
  accept: ['Accept an invitation', 'What’s the event?', 'Priya’s party'],
  decline: ['Turn down an invitation', 'What’s the event?', 'Priya’s party'],
};
const OTHER = [
  'Something else',
  'Who’s it to, and what do you want to say?',
  'ask my neighbor to trim the hedge',
];
function write(kind, about, ready) {
  const d = $('write'),
    wrong = el('p', { class: 'say', role: 'alert', hidden: true }),
    fail = (t) => {
      wrong.textContent = t;
      wrong.hidden = !t;
    };
  const shut = el('button', { class: 'act', type: 'button', onclick: () => d.close() }, 'Close');
  const ask = () => {
    const pick = el(
        'select',
        { id: 'wk' },
        [...Object.entries(KINDS), ...(S.ai.on ? [['other', OTHER]] : [])].map(([k, v]) =>
          el('option', { value: k, selected: k === kind }, v[0])
        )
      ),
      box = el('input', { id: 'wa', type: 'text', maxlength: '600', autocomplete: 'off' }),
      label = el('label', { for: 'wa' }),
      set = () => {
        const k = KINDS[pick.value] || OTHER;
        label.textContent = k[1];
        box.placeholder = `For example, ${k[2]}`;
      };
    pick.onchange = set;
    set();
    box.value = about || '';
    d.replaceChildren(
      el(
        'form',
        {
          novalidate: true,
          onsubmit: async (e) => {
            e.preventDefault();
            if (!box.value.trim()) {
              box.focus();
              return fail('Tell me a little about it first.');
            }
            const b = e.target.querySelector('.main');
            b.disabled = true;
            b.textContent = 'Writing';
            try {
              edit(await api('draft', { kind: pick.value, about: box.value.trim() }));
            } catch (x) {
              b.disabled = false;
              b.textContent = 'Write it';
              fail(x.message);
            }
          },
        },
        el('h2', { id: 'writeHead' }, 'Write a letter'),
        el(
          'div',
          { class: 'fields' },
          el('div', { class: 'f wide' }, el('label', { for: 'wk' }, 'What kind?'), pick),
          el('div', { class: 'f wide' }, label, box)
        ),
        wrong,
        el('div', { class: 'go' }, el('button', { class: 'btn main' }, 'Write it'), shut)
      )
    );
    box.focus();
  };
  const edit = (v) => {
    const to = el('input', {
        id: 'we',
        type: 'email',
        placeholder: 'name@example.com',
        autocomplete: 'off',
      }),
      sub = el('input', { id: 'ws', type: 'text' }),
      body = el('textarea', { id: 'wb', rows: '12' }),
      gaps = el('p', { class: 'hint' }),
      after = el('div', { class: 'go' }),
      where = el('p', { class: 'hint', role: 'status', hidden: true }),
      full = el('input', {
        id: 'wn',
        type: 'text',
        autocomplete: 'name',
        placeholder: 'First and last name',
      });
    sub.value = v.subject;
    body.value = v.body;
    const look0 = () => {
      const n = (body.value.match(/\[[^\]]+\]/g) || []).length;
      gaps.textContent = n ? `${cap(words(n, 'gap'))} to fill in, shown in [brackets].` : '';
    };
    body.oninput = look0;
    look0();

    const signed = v.me || S.you.name || '';
    full.value = signed;
    let was = signed;
    full.onchange = () => {
      const n = full.value.trim();
      if (!n || n === was) return;
      const at = body.value.lastIndexOf(was || '[Your name]');
      if (at >= 0)
        body.value =
          body.value.slice(0, at) + n + body.value.slice(at + (was || '[Your name]').length);
      was = n;
      look0();
      api('fullname', { name: n }).catch(() => {});
    };
    const tell_ = (...kids) => {
        where.hidden = false;
        where.replaceChildren(...kids.flat(9).filter(Boolean));
      },
      web = (q) =>
        el(
          'a',
          {
            href: `https://www.google.com/search?q=${encodeURIComponent(q)}`,
            target: '_blank',
            rel: 'noopener noreferrer',
          },
          'Search the web'
        );
    if (v.find) {
      tell_(`Looking for ${v.find}’s email address`);
      api('contact', { name: v.find, paper: v.paper || '' })
        .then((c) => {
          const link = (href, t) =>
            el(
              'a',
              {
                href: /^https?:/.test(href) ? href : `https://${href}`,
                target: '_blank',
                rel: 'noopener noreferrer',
              },
              t
            );
          if (c.email && !to.value) to.value = c.email;
          tell_(
            c.email
              ? [
                  'From ',
                  c.from === 'letter'
                    ? 'their letter to you'
                    : c.from === 'site'
                      ? link(c.link, new URL(c.link).hostname.replace(/^www\./, ''))
                      : link(c.link, 'OpenStreetMap'),
                  c.place && c.from !== 'letter' ? `, ${c.place}` : '',
                  '. Check it’s the right one.',
                ]
              : [
                  `I couldn’t find an email for ${v.find}. `,
                  c.site
                    ? [
                        link(c.link && c.from === 'site' ? c.link : c.site, 'Their contact page'),
                        '. ',
                      ]
                    : [web(`${v.find} ${S.town ? S.town.name : ''} contact email`), '. '],
                ],
            c.phone ? ` Phone: ${c.phone}.` : ''
          );
        })
        .catch(() => {
          where.hidden = true;
        });
    } else if (v.tip) tell_(v.tip);
    const sent = () => {
      after.replaceChildren(
        el('span', { class: 'hint' }, 'Want a reminder if they don’t reply?'),
        el(
          'button',
          {
            class: 'btn small',
            type: 'button',
            onclick: async () => {
              try {
                await api('do', {
                  op: 'create',
                  target: 'desk:task',
                  fields: { title: v.chase, due: v.again },
                });
                await refresh();
                d.close();
                toast(
                  `I’ll remind you ${/^[A-Z][a-z]+day$/.test(dayName(v.again)) ? 'on ' : ''}${longDay(v.again)}.`
                );
              } catch (x) {
                fail(x.message);
              }
            },
          },
          'Remind me in 2 weeks'
        )
      );
    };
    d.replaceChildren(
      el(
        'form',
        { onsubmit: (e) => e.preventDefault() },
        el('h2', { id: 'writeHead' }, 'Here’s a draft'),
        v.says
          ? el('p', { class: 'aside' }, `Your letter from ${v.from} says: “${v.says}”`)
          : v.from
            ? el('p', { class: 'hint' }, `I used details from your letter from ${v.from}.`)
            : '',
        el(
          'div',
          { class: 'fields' },
          el('div', { class: 'f wide' }, el('label', { for: 'we' }, 'Send to'), to, where),
          el('div', { class: 'f wide' }, el('label', { for: 'ws' }, 'Subject'), sub),
          el('div', { class: 'f wide' }, el('label', { for: 'wb' }, 'Message'), body),
          signed.includes(' ')
            ? ''
            : el(
                'div',
                { class: 'f wide' },
                el('label', { for: 'wn' }, 'Sign it with your full name'),
                full
              )
        ),
        S.outbox && S.outbox.can
          ? el(
              'p',
              { class: 'hint' },
              `If I send it, it comes from my address with a copy to ${S.post.to}. Replies go to you. You have 10 minutes to stop it.`
            )
          : S.post.there && !world
            ? el(
                'p',
                { class: 'hint' },
                'I can send it for you once your email address is in Settings, under Mail.'
              )
            : '',
        gaps,
        S.ai.on ? changing(sub, body, look0, fail) : '',
        wrong,
        el(
          'div',
          { class: 'go' },
          S.outbox && S.outbox.can
            ? el(
                'button',
                {
                  class: 'btn main',
                  type: 'button',
                  onclick: async (e) => {
                    const b = e.currentTarget;
                    b.disabled = true;
                    fail('');
                    try {
                      const r = await api('send', {
                        to: to.value.trim(),
                        subject: sub.value,
                        body: body.value,
                      });
                      await refresh();
                      d.close();
                      toast(`It goes out at ${atTime(r.at)}. You’ll get a copy.`, 'Stop it', () =>
                        unsend(r.id)
                      );
                    } catch (x) {
                      b.disabled = false;
                      fail(x.message);
                      if (/address/.test(x.message)) to.focus();
                    }
                  },
                },
                'Send it for me'
              )
            : '',
          el(
            'button',
            {
              class: S.outbox && S.outbox.can ? 'btn' : 'btn main',
              type: 'button',
              onclick: async () => {
                try {
                  await navigator.clipboard.writeText(body.value);
                  toast('Copied.');
                  sent();
                } catch {
                  body.select();
                  fail(
                    'Your browser wouldn’t let me copy it. It’s selected, so you can copy it yourself.'
                  );
                }
              },
            },
            'Copy'
          ),
          el(
            'button',
            {
              class: 'btn',
              type: 'button',
              onclick: () => {
                location.href = `mailto:${encodeURIComponent(to.value.trim())}?subject=${encodeURIComponent(sub.value)}&body=${encodeURIComponent(body.value.replace(/\n/g, '\r\n'))}`;
                sent();
              },
            },
            'Open in email'
          ),
          shut
        ),
        after
      )
    );
    d.scrollTop = 0;
  };
  d.onclick = (e) => {
    if (e.target === d) d.close();
  };
  ready ? edit(ready) : ask();
  d.showModal();
}

const told0 = (l) => l.goal === 'What you told me';
const say = (t) => {
  $('q').value = t;
  $('q').focus();
  $('q').select();
  show(true);
};
function drawIdeas() {
  const runsSoFar = new Set(S.links.filter((l) => !told0(l)).map((l) => l.run)).size,
    quiet = !world && S.you.tour.over && !askCount() && runsSoFar < 6,
    has = (k) => S.desk[k].length;
  const all = [
    ...(S.home && S.post.there && !S.post.inbox
      ? [
          [
            'Get your mail sorted for you',
            'I’ll have my own email address you can forward to',
            'Set it up',
            () => go('settings', () => $('mailBox').scrollIntoView({ block: 'center' })),
            false,
          ],
        ]
      : []),
    [
      'Read a letter',
      S.readers ? 'Paste it, or add a photo or PDF' : 'Paste it, or add a file',
      'Add a letter',
      () => hand(),
      S.papers.length > 1,
    ],
    [
      'Remind you of things',
      'Once, or every Tuesday',
      'Try it',
      () => say('Take the trash out every Tuesday'),
      S.desk.task.some((t) => t.every),
    ],
    [
      'Write a letter for you',
      'Cancel something, ask for a refund, report a problem',
      'Write one',
      () => write(),
      false,
    ],
    [
      'Plan this week’s dinners',
      'With a shopping list',
      'Plan them',
      () => ask({ recipe: 'dinners' }),
      S.desk.event.some((e) => e.title.startsWith('Dinner:')),
    ],
    [
      'Show where your money goes',
      'From a bank statement (CSV file)',
      'Choose a file',
      () => $('file').click(),
      S.money.files.length > 0,
    ],
    [
      'Remember a birthday',
      'With time to get a present',
      'Add one',
      () => thing('person'),
      has('person') > 0,
    ],
  ].filter((r) => !r[4]);
  keyed(
    $('ideas'),
    quiet && all.length
      ? [
          [
            'ideas',
            [all.map((r) => r[0]), busy],
            () =>
              el(
                'div',
                { class: 'ideas' },
                el('h2', {}, 'Things I can do'),
                el(
                  'ul',
                  {},
                  all.map(([a, b, c, go]) =>
                    el(
                      'li',
                      {},
                      el('span', {}, a, el('small', {}, b)),
                      el(
                        'button',
                        {
                          class: 'btn small',
                          type: 'button',
                          disabled: !!busy,
                          'aria-label': `${c}: ${a}`,
                          onclick: go,
                        },
                        c
                      )
                    )
                  )
                )
              ),
          ],
        ]
      : []
  );
}

const save = (blob, name) => {
  const a = el('a', { href: URL.createObjectURL(blob), download: name });
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
};
function handShow(head, note, busyNow) {
  const d = $('hand');
  $('handHead').textContent = head;
  $('handNote').textContent = note;
  $('handWrong').hidden = $('handEyes').hidden = true;
  $('handBusy').hidden = !busyNow;
  $('handText').hidden = !!busyNow;
  d.querySelector('.btn.main').hidden = !!busyNow;
  $('handFile').hidden = !!busyNow;
  $('handSnap').hidden = !!busyNow || !S.readers || !matchMedia('(pointer:coarse)').matches;
  if (!d.open) d.showModal();
}
function hand() {
  $('handText').value = '';
  handShow(
    'Add a letter',
    S.readers || S.sees
      ? 'Paste the words, or choose a photo, PDF, bank statement (CSV) or calendar file.'
      : 'Paste the words, or choose a bank statement (CSV) or calendar file.'
  );
  $('handText').focus();
}

const stops = (t) =>
  t
    .split('\n')
    .map((l, i, all) =>
      /,$/.test(l) &&
      l.split(' ').length > 4 &&
      /^[A-Z][a-z]+ [a-z]/.test(all[i + 1] || '') &&
      !/^(dear|many|thank|kind|best|yours|with|hi|hello)\b/i.test(l)
        ? l.slice(0, -1) + '.'
        : l
    )
    .join('\n');
let turnNo = 0;
async function check(file, note) {
  const mine = ++turnNo;
  $('handSaid').textContent = `Reading ${file.name || 'your photo'}`;
  $('handBar').value = 0;
  handShow(
    'Reading your photo',
    `This happens on your device, so the picture isn’t uploaded. The first one takes longer. ${note || ''}`.trim(),
    true
  );
  try {
    const r = await Reader.read(file, (p) => {
      if (mine === turnNo) $('handBar').value = p;
    });
    if (mine !== turnNo) return;
    if (!r.seen) {
      $('hand').close();
      return giveText(r.text);
    }
    const use = () => {
      $('hand').close();
      giveText(stops(r.text), '', { photo: true, sure: r.sure });
    };
    if (r.sure >= 72 || !S.hears) return use();
    handShow(
      'Some of this was hard to read',
      'The AI is better at handwriting and faint print. It would mean sending this photo to Google. I don’t keep it.',
      false
    );
    $('handText').value = stops(r.text);
    $('handEyes').hidden = false;
    $('handEyes').onclick = () => byAI(file);
    $('handEyes').focus();
  } catch (e) {
    if (mine !== turnNo) return;
    $('handText').value = '';
    handShow(
      'Add a letter',
      S.hears
        ? 'The AI can read handwriting and faint print. It would mean sending this photo to Google. I don’t keep it. You can also paste the words in here.'
        : 'You can also paste the words in here.'
    );
    $('handWrong').textContent = e.message;
    $('handWrong').hidden = false;
    if (S.hears && e.unread) {
      $('handEyes').hidden = false;
      $('handEyes').onclick = () => byAI(file);
      $('handEyes').focus();
    }
  }
}

async function byAI(file) {
  const mine = ++turnNo;
  $('handSaid').textContent = 'The AI is reading it';
  $('handBar').removeAttribute('value');
  handShow('Reading your photo', 'This can take up to half a minute.', true);
  try {
    const [data, kind] = await shrink(file),
      r = await api('look', { data, kind });
    if (mine !== turnNo) return;
    $('hand').close();
    giveText(r.text, '', { photo: true, sure: /\[\?\]/.test(r.text) ? 60 : 100 });
  } catch (e) {
    if (mine !== turnNo) return;
    handShow('Add a letter', 'You can also paste the words in here.');
    $('handWrong').textContent = e.message;
    $('handWrong').hidden = false;
    $('handEyes').hidden = false;
    $('handEyes').onclick = () => byAI(file);
  }
}
function wireHand() {
  $('scanFix').onclick = fixWords;
  const d = $('hand');
  $('handForm').onsubmit = (e) => {
    e.preventDefault();
    const t = $('handText').value.trim();
    if (!t) {
      $('handWrong').textContent = 'Paste something first, or choose a file.';
      $('handWrong').hidden = false;
      return $('handText').focus();
    }
    d.close();
    giveText(t);
  };
  $('handFile').onclick = () => {
    d.close();
    $('file').click();
  };
  $('handSnap').onclick = () => {
    d.close();
    $('snap').click();
  };
  $('snap').onchange = () => {
    if ($('snap').files.length) giveFiles($('snap').files);
    $('snap').value = '';
  };
  $('handShut').onclick = () => d.close();
  d.addEventListener('close', () => {
    turnNo++;
  });
  d.onclick = (e) => {
    if (e.target === d) d.close();
  };
}

let erasing = false;
function drawYours() {
  const on = S.home,
    link = (t, go) =>
      el(
        'li',
        {},
        el('button', { class: 'act', type: 'button', disabled: !!busy, onclick: go }, t)
      );
  $('yours').hidden = !!world;
  $('back').hidden = !!world;
  if (world) return;
  const lasting =
    on &&
    !signedIn() &&
    !store.get('kept') &&
    (guest() || new Set(S.links.filter((l) => !told0(l)).map((l) => l.run)).size >= 3);
  keyed(
    $('back'),
    lasting && view === 'today'
      ? [
          [
            'b',
            [busy, guest()],
            () =>
              el(
                'div',
                { class: 'back' },
                el('h2', {}, guest() ? 'Keep what you add' : 'Create your account'),
                el(
                  'p',
                  {},
                  guest()
                    ? 'This home is a scratchpad. It’s deleted a day after you last open it. Create an account to keep it and open it on any device.'
                    : 'Right now this only opens in this browser. With an email and password you can open it on any device.'
                ),
                el(
                  'div',
                  { class: 'go' },
                  el(
                    'button',
                    { class: 'btn small', type: 'button', onclick: () => openSign('up') },
                    'Create an account'
                  ),
                  el(
                    'button',
                    {
                      class: 'act',
                      type: 'button',
                      onclick: () => {
                        store.set('kept', 'no');
                        draw();
                      },
                    },
                    'Not now'
                  )
                )
              ),
          ],
        ]
      : on && guest() && view === 'today'
        ? [
            [
              'g',
              busy,
              () =>
                el(
                  'p',
                  { class: 'hint keepit' },
                  'This home is deleted a day after you last open it. ',
                  el(
                    'button',
                    { class: 'act', type: 'button', onclick: () => openSign('up') },
                    'Keep it'
                  )
                ),
            ],
          ]
        : []
  );
  keyed($('yourList'), [
    ...(on ? accountRows() : []),
    ...(on ? lockRows() : []),
    [
      'tour',
      busy,
      () =>
        link('Take the tour', () => {
          location.hash = 'tour';
        }),
    ],
    [
      'save',
      busy,
      () =>
        link('Download my data', () =>
          act('save', async () => {
            save(
              new Blob([JSON.stringify(await api('export', {}), null, 2)], {
                type: 'application/json',
              }),
              'marley.json'
            );
          })
        ),
    ],
    ...(on
      ? [
          [
            'erase',
            [erasing, busy],
            () =>
              erasing
                ? el(
                    'li',
                    { class: 'erase' },
                    el(
                      'p',
                      {},
                      signedIn()
                        ? 'This permanently deletes your account and everything in it, including the backup.'
                        : 'This permanently deletes everything, including the backup.'
                    ),
                    el(
                      'div',
                      { class: 'go' },
                      el(
                        'button',
                        {
                          class: 'btn small danger',
                          type: 'button',
                          disabled: !!busy,
                          onclick: () =>
                            act('erase', async () => {
                              await api('erase', {});
                              forgetKept();
                              store.set('account', '');
                              newKey();
                              erasing = false;
                              first = null;
                              found = null;
                              told.clear();
                              picks.clear();
                              open.clear();
                              look = () => scrollTo(0, 0);
                            }),
                        },
                        'Delete everything'
                      ),
                      el(
                        'button',
                        {
                          class: 'btn small',
                          type: 'button',
                          onclick: () => {
                            erasing = false;
                            draw();
                          },
                        },
                        'Cancel'
                      )
                    )
                  )
                : link('Delete everything', () => {
                    erasing = true;
                    draw();
                  }),
          ],
        ]
      : []),
  ]);
}

const watching = (q) =>
  /^(?:please |pls |can you |could you )?(?:(?:message|e-?mail|text|alert|notify|ping) me|(?:let me know|tell me|warn me) (?:right away |straight away )?(?:if|when(?:ever)?|as soon as|about|before)\b(?=.*\b(?:comes?|arrives?|e?mails?|writes?|repl(?:y|ies)|sends?|gets?|goes|asks?|says?|cancels?|chang(?:es?|ed)|moves?|messages?|mentions?|urgent|important|anything|anyone|someone|something|more than|less than|over|above|below|rains?|snows?|clash\w*)\b))/i.test(
    q
  );
const asking = (q) =>
  q.length > 5 &&
  !watching(q) &&
  !/^what (should|can|could) (i|we) (cook|make|eat)\b/i.test(q) &&
  !/^(can|could|would|will) you\b.*\b(remind|add|buy|get|put|book|cancel|write|delete|remove|move|plan|save|note|mark|draft|tell)\b/i.test(
    q
  ) &&
  (/\?\s*$/.test(q) ||
    /^(?:find|recommend|suggest)\b.*\b(?:near(?:by| me| here)|around here|in town|to eat|close by|open (?:now|tonight))\b/i.test(
      q
    ) ||
    (/^(?:(?:the |any |todays |tomorrows )?(?:weather|forecast)|any(?:thing|one)?|hows|how's|(?:show|tell|give|list|remind) (?:me|us) (?:(?:about|all|again) )?(?:what|when|where|who|which|how|my|our|the)|(?:show|list) (?:my|our|all)) /i.test(
      q
    ) &&
      !/^(?:tell|remind) (?:me|us) (?:the|how) .*\bto\b/i.test(q)) ||
    /^(what|will|when|where|who|whats|whens|wheres|whos|whose|which|how|why|did|does|do we|do i|is|are|am i|was|has|have|can|could|should)\b/i.test(
      q
    ));
let found = null;
const find = (q) =>
  act('find', async () => {
    hit('ask');
    bucketWrong = '';
    found = await api('ask', { question: q });
    look = () => scrollTo(0, 0);
  });
const onDay = (at) => {
  const d = new Date(at * 1000);
  return dayOf(d) === dayOf(now())
    ? 'Today'
    : d.toLocaleDateString([], { day: 'numeric', month: 'short' });
};
const source = (a) =>
  a.kind === 'paper'
    ? el(
        'button',
        { class: 'act', type: 'button', onclick: () => openPaper(a.paper) },
        `From “${a.title}”`
      )
    : el(
        'span',
        { class: 'none' },
        {
          date: 'From your calendar',
          task: 'From your to-dos',
          bill: 'From your bills',
          birthday: 'From your birthdays',
          note: 'From your notes',
          money: 'Added up from your spending',
          weather: 'Forecast from Open-Meteo',
          list: 'From your shopping list',
        }[a.kind]
      );
function agendaList(f) {
  const out = [];
  let head = '';
  for (const r of f.agenda) {
    const h = r.when < dayOf(now()) ? 'Overdue' : longDay(r.when);
    if (h !== head) {
      head = h;
      out.push(el('li', { class: 'dayhead' }, h));
    }
    out.push(
      el(
        'li',
        { class: 'when' },
        el('span', { class: 'none' }, r.time ? clock(r.time) : LABEL[r.kind]),
        el('span', {}, r.title, r.note ? `, ${r.note}` : '')
      )
    );
  }
  return out;
}
function drawPapers() {
  const f = found,
    close = () =>
      el(
        'button',
        {
          class: 'btn small',
          type: 'button',
          onclick: () => {
            found = null;
            draw();
          },
        },
        'Close'
      );
  keyed(
    $('answer'),
    f
      ? [
          [
            'a',
            [f, bucketBusy, bucketWrong, f.need || f.solved ? busy : ''],
            () =>
              el(
                'article',
                { class: 'card answered' },
                el(
                  'div',
                  { class: 'top' },
                  el('p', {}, f.question),
                  f.nearby
                    ? nearbyCard(f)
                    : f.outside
                      ? outsideCard(f.outside)
                      : f.solved
                        ? solved(f)
                        : f.need
                          ? bucket(f)
                          : f.agenda
                            ? [
                                el(
                                  'blockquote',
                                  {},
                                  f.say
                                    ? f.say
                                    : f.agenda.length
                                      ? `${cap(words(f.agenda.length, f.money ? 'bill' : 'thing'))} ${f.name}.`
                                      : `Nothing ${f.name}.`
                                ),
                                el('ul', {}, agendaList(f)),
                              ]
                            : f.told
                              ? [
                                  el('blockquote', {}, f.told),
                                  el(
                                    'details',
                                    { class: 'where' },
                                    el('summary', {}, 'Where that’s from'),
                                    el(
                                      'ul',
                                      {},
                                      f.answers.map((a) => el('li', {}, a.said, ' ', source(a)))
                                    )
                                  ),
                                ]
                              : f.answers.length
                                ? [el('blockquote', {}, f.answers[0].said), source(f.answers[0])]
                                : [
                                    el(
                                      'blockquote',
                                      {},
                                      f.papers
                                        ? 'Nothing you’ve added says.'
                                        : 'I don’t have a letter about that yet.'
                                    ),
                                    el(
                                      'p',
                                      {},
                                      f.papers
                                        ? 'If it’s in a letter or email, add it and ask again.'
                                        : 'Add the letter or email it would be in, and ask again.'
                                    ),
                                  ],
                  f.answers.length && f.answers[0].by === 'meaning'
                    ? el(
                        'p',
                        { class: 'hint' },
                        'This doesn’t use the same words as your question, but it’s about the same thing.'
                      )
                    : '',
                  f.answers.length > 1 && !f.told
                    ? el(
                        'ul',
                        {},
                        el('li', { class: 'none' }, 'Also'),
                        f.answers.slice(1).map((a) => el('li', {}, a.said, ' ', source(a)))
                      )
                    : '',
                  (f.related || []).length
                    ? el(
                        'ul',
                        {},
                        el('li', { class: 'none' }, 'Here’s what I do have on it'),
                        f.related.map((a) => el('li', {}, a.said, ' ', source(a)))
                      )
                    : ''
                ),
                el(
                  'div',
                  { class: 'feet' },
                  f.answers.length || f.agenda || f.need || f.solved || f.outside || f.nearby
                    ? ''
                    : el(
                        'button',
                        { class: 'btn small', type: 'button', onclick: () => hand() },
                        'Add a letter'
                      ),
                  close()
                )
              ),
          ],
        ]
      : []
  );
  keyed(
    $('paperList'),
    S.papers.length
      ? S.papers.map((p) => [
          p.id,
          p,
          () =>
            el(
              'li',
              {},
              el(
                'button',
                { class: 'open', type: 'button', onclick: () => openPaper(p.id) },
                p.title,
                p.gist ? el('small', {}, p.gist) : ''
              ),
              el('span', { class: 'none' }, onDay(p.at))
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
                'No letters yet. Add one and I’ll keep it here, so you can ask about it later.'
              ),
          ],
        ]
  );
  $('askPapers').hidden = !S.papers.length;
}
const openPaper = async (id) => {
  try {
    const p = await api('paper', { id }),
      d = $('sheet1');
    $('paperHead').textContent = p.title;
    $('paperText').textContent = p.text;
    $('paperGist').textContent = p.gist || '';
    $('paperGist').hidden = !p.gist;
    d.showModal();
    d.scrollTop = 0;
    $('paperShut').onclick = () => d.close();
    d.onclick = (e) => {
      if (e.target === d) d.close();
    };
    $('paperDrop').onclick = () => {
      d.close();
      act('forget', async () => {
        await api('paper/drop', { id });
        if (found && found.answers.some((a) => a.paper === id)) found = null;
        toast(`Deleted “${p.title}”. Anything you added from it is still here.`);
      });
    };
  } catch (e) {
    trouble(e.message);
  }
};

function drawStart() {
  const w = wants();
  document.body.classList.toggle('at-first', !!w);
  $('sheet').hidden = $('bar').hidden = !!w;
  if (w) {
    if (!first) {
      first = firstPage();
      $('first').replaceChildren(first);
      document.title = 'Welcome to Marley';
    }
    return true;
  }
  if ($('first').firstChild) $('first').replaceChildren();
  drawTour();
  drawIdeas();
  drawYours();
  $('tour').hidden = !world && view !== 'today';
  $('done').hidden = !S.links.some((l) => !told0(l));
  $('learnedBox').hidden = !S.rules.length && !S.regrets.length && !S.lessons.length;
  return false;
}
