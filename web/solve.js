'use strict';

const bucketOpen = () => found && found.need;
let bucketBusy = '',
  bucketWrong = '';
async function addTo(files) {
  if (busy || bucketBusy) return;
  const f0 = found;
  bucketWrong = '';
  for (const f of [...files].slice(0, 8 - (f0.files || []).length)) {
    bucketBusy = `Reading ${f.name || 'your photo'}`;
    draw();
    try {
      if (f.size > 4e7) throw Error(`${f.name} is too big. Try only the pages that matter.`);
      let text,
        more = false;
      if (Reader.can(f)) {
        if (!S.readers)
          throw Error(
            'Reading photos and PDFs isn’t set up on this server. Paste the words in instead.'
          );
        const r = await Reader.read(f, () => {}, 40);
        text = r.text;
        more = r.more;
      } else {
        text = await f.text();
        if (text.includes('\u0000'))
          throw Error(`I can’t read ${f.name}. Try a PDF or a photo, or paste the words in.`);
      }
      if (!text.trim()) throw Error(`There are no words in ${f.name}.`);
      f0.files = [
        ...(f0.files || []),
        { name: f.name || 'Photo', text: text.slice(0, 60000), more },
      ];
    } catch (e) {
      bucketWrong = e.message;
    }
  }
  bucketBusy = '';
  draw();
}
const addWords = (t) => {
  found.files = [...(found.files || []), { name: 'Pasted words', text: t.slice(0, 60000) }];
  bucketWrong = '';
  draw();
};
const lookThrough = () =>
  act('solve', async () => {
    const f = found,
      r = await api('solve', {
        question: f.question,
        files: (f.files || []).map(({ name, text }) => ({ name, text })),
      });
    found = r;
    look = () => {
      scrollTo(0, 0);
    };
  });
function bucket(f) {
  const files = f.files || [],
    pick = el('input', {
      type: 'file',
      multiple: true,
      hidden: true,
      accept: 'image/*,.pdf,.txt,.md,.html,.eml',
      onchange: (e) => {
        const got = [...e.target.files];
        if (got.length) addTo(got);
      },
    }),
    words_ = el('textarea', {
      rows: '4',
      'aria-label': 'Paste the words here',
      placeholder: 'Paste the words here',
      'data-f': 'bw',
    });
  return [
    el('blockquote', {}, f.looked ? 'That didn’t settle it.' : 'I can’t answer that yet.'),
    el(
      'p',
      {},
      f.looked
        ? 'I read what you added, and kept it. One of these might still help.'
        : 'Any of these would help. Add what you have and I’ll look through it.'
    ),
    el(
      'ul',
      { class: 'needs' },
      f.need.map((n) => el('li', {}, el('b', {}, n.what), n.where ? el('small', {}, n.where) : ''))
    ),
    el(
      'div',
      { class: 'bucket' },
      files.length
        ? el(
            'ul',
            { class: 'held' },
            files.map((x, i) =>
              el(
                'li',
                {},
                el('span', {}, x.name, x.more ? el('small', {}, 'I read the first 40 pages') : ''),
                el(
                  'button',
                  {
                    class: 'act',
                    type: 'button',
                    'aria-label': `Remove ${x.name}`,
                    disabled: !!busy,
                    onclick: () => {
                      f.files = files.filter((_, n) => n !== i);
                      draw();
                    },
                  },
                  'Remove'
                )
              )
            )
          )
        : '',
      bucketBusy ? el('p', { class: 'hint', role: 'status' }, bucketBusy) : '',
      bucketWrong ? el('p', { class: 'flag', role: 'alert' }, bucketWrong) : '',
      pick,
      el(
        'div',
        { class: 'go' },
        el(
          'button',
          {
            class: files.length ? 'btn' : 'btn main',
            type: 'button',
            'data-f': 'badd',
            disabled: !!busy || !!bucketBusy || files.length > 7,
            onclick: () => pick.click(),
          },
          files.length ? 'Add another' : S.readers ? 'Add a photo or file' : 'Add a file'
        ),
        files.length
          ? el(
              'button',
              {
                class: 'btn main',
                type: 'button',
                'data-f': 'bgo',
                disabled: !!busy || !!bucketBusy,
                onclick: lookThrough,
              },
              busy === 'solve'
                ? 'Looking through them'
                : files.length > 2
                  ? `Look through all ${files.length}`
                  : files.length > 1
                    ? 'Look through both'
                    : 'Look through it'
            )
          : ''
      ),
      el(
        'details',
        {},
        el('summary', {}, 'Paste words instead'),
        words_,
        el(
          'button',
          {
            class: 'btn small',
            type: 'button',
            onclick: () => {
              const t = words_.value.trim();
              if (t.length < 15) return words_.focus();
              addWords(t);
            },
          },
          'Add these words'
        )
      )
    ),
  ];
}
const theDay = (iso) =>
  new Date(iso + 'T12:00').toLocaleDateString([], {
    weekday: 'long',
    month: 'long',
    day: 'numeric',
  });
function solved(f) {
  const s = f.solved,
    tag = { yes: 'Helps you', no: 'Doesn’t help', '': '' };
  const early = () => {
    const d = new Date(s.by + 'T12:00');
    d.setDate(d.getDate() - 7);
    const t = dayOf(d),
      n = dayOf(now());
    return t > n ? t : n;
  };
  const remind = async () => {
    try {
      const on = early();
      await api('do', {
        op: 'create',
        target: 'desk:task',
        fields: {
          title: `Send the claim, by ${theDay(s.by)}`,
          due: on,
          notes: f.question.slice(0, 200),
        },
      });
      f.set = true;
      await refresh();
      toast(
        on === dayOf(now())
          ? 'It’s on today’s to-dos.'
          : `I’ll remind you on ${theDay(on)}, a week before.`
      );
    } catch (e) {
      trouble(e.message);
    }
  };
  return [
    el('blockquote', {}, s.said),
    s.sums ? el('p', { class: 'sums' }, s.sums) : '',
    s.by
      ? el(
          'p',
          { class: s.late ? 'flag' : 'sums' },
          s.late ? `The last day to claim was ${theDay(s.by)}.` : `Claim by ${theDay(s.by)}.`
        )
      : '',
    el(
      'ul',
      { class: 'points' },
      s.points.map((p) =>
        el(
          'li',
          { class: p.helps },
          el(
            'div',
            {},
            el(
              'button',
              { class: 'act', type: 'button', onclick: () => openPaper(p.paper) },
              p.title
            ),
            tag[p.helps] ? el('span', { class: 'tag' }, tag[p.helps]) : ''
          ),
          p.says ? el('p', {}, p.says) : '',
          el('q', {}, p.quote)
        )
      )
    ),
    s.claim || (s.by && !s.late)
      ? el(
          'div',
          { class: 'go' },
          s.claim
            ? el(
                'button',
                { class: 'btn main', type: 'button', disabled: !!busy, onclick: () => claim(f) },
                busy === 'claim' ? 'Writing' : 'Write the claim'
              )
            : '',
          s.by && !s.late && !f.set
            ? el('button', { class: 'btn', type: 'button', onclick: remind }, 'Remind me')
            : ''
        )
      : '',
    el('p', { class: 'hint' }, 'This is my reading of your papers. They make the final decision.'),
  ];
}
const claim = (f) =>
  act('claim', async () => {
    const s = f.solved,
      best = s.points.find((p) => p.helps === 'yes');
    const d = await api('draft', {
      kind: 'other',
      about: `A claim to ${best.title}, about this: ${f.question}\nTheir terms say: “${best.quote}”${s.sums ? `\n${s.sums}` : ''}\nAsk them to confirm what they need from me and when they will pay. Leave gaps in [brackets] for a policy or order number.`,
    });
    look = () => write('other', '', d);
  });

const atTime = (t) => {
  const d = new Date(t * 1000);
  return clock(`${d.getHours()}:${String(d.getMinutes()).padStart(2, '0')}`);
};
const unsend = (id) =>
  act('unsend', async () => {
    await api('unsend', { id });
    toast('Stopped. It hasn’t been sent.');
  });
function drawOut() {
  const o = S.outbox || { rows: [] },
    going = o.rows.filter((r) => r.status === 'waiting');
  keyed(
    $('going'),
    going.map((r) => [
      r.id,
      [r, busy],
      () =>
        el(
          'div',
          { class: 'kept' },
          el('p', {}, el('b', {}, `Going out at ${atTime(r.at)}: `), `${r.subject}, to ${r.to}`),
          el(
            'div',
            { class: 'go' },
            el(
              'button',
              {
                class: 'btn small',
                type: 'button',
                disabled: !!busy,
                'aria-label': `Stop it: ${r.subject}`,
                onclick: () => unsend(r.id),
              },
              'Stop it'
            )
          )
        ),
    ])
  );
  $('sentBox').hidden = !o.rows.length;
  keyed(
    $('sentList'),
    o.rows.map((r) => [
      r.id,
      [r, busy],
      () =>
        el(
          'li',
          {},
          el(
            'span',
            {},
            r.subject,
            el(
              'small',
              {},
              `${{ waiting: `Going out at ${atTime(r.at)}`, sent: `Sent ${onDay(r.at)}`, stopped: 'Stopped, not sent', failed: 'This may not have gone. Check your copy before you send it again' }[r.status]}, to ${r.to}`
            )
          ),
          r.status === 'waiting'
            ? el(
                'button',
                {
                  class: 'act',
                  type: 'button',
                  disabled: !!busy,
                  'aria-label': `Stop it: ${r.subject}`,
                  onclick: () => unsend(r.id),
                },
                'Stop it'
              )
            : ''
        ),
    ])
  );
}

const settle = (id, act_, said) =>
  act('aside', async () => {
    const r = await api('aside', { id, do: act_ });
    if (said) toast(said);
    if (act_ === 'real' && r.id) await landed(r);
  });
function drawAside() {
  const all = S.aside || [],
    scams = all.filter((r) => r.kind === 'scam'),
    fresh_ = scams.filter((r) => !r.seen);
  $('asideBox').hidden = !all.length;
  keyed(
    $('asideList'),
    all.map((r) => [
      r.id,
      [r, busy],
      () =>
        el(
          'li',
          { class: `aside-${r.kind}` },
          el(
            'details',
            {},
            el(
              'summary',
              {},
              el('span', { class: 'tag' }, { scam: 'Scam', file: 'File' }[r.kind] || 'Advert'),
              el('b', {}, r.subject),
              el('span', { class: 'none' }, onDay(r.at))
            ),
            el('p', {}, r.kind !== 'advert' ? r.why : `“${r.why}”`),
            r.like
              ? el('p', { class: 'hint' }, `Much like “${r.like}”, which you had before.`)
              : '',
            el('p', { class: 'hint' }, `From ${r.from}`),
            el(
              'div',
              { class: 'go' },
              el(
                'button',
                {
                  class: 'btn small',
                  type: 'button',
                  disabled: !!busy,
                  onclick: () => settle(r.id, 'real'),
                },
                r.kind === 'scam'
                  ? 'It’s real, read it'
                  : r.kind === 'file'
                    ? 'It’s mine, add it'
                    : 'Read it anyway'
              ),
              el(
                'button',
                {
                  class: 'act',
                  type: 'button',
                  disabled: !!busy,
                  onclick: () => settle(r.id, 'drop', 'Deleted.'),
                },
                'Delete'
              )
            )
          )
        ),
    ])
  );
  keyed(
    $('asideNew'),
    fresh_.length
      ? [
          [
            'n',
            [fresh_.length, fresh_[0].id, busy],
            () =>
              el(
                'div',
                { class: 'kept' },
                el(
                  'p',
                  {},
                  el(
                    'b',
                    {},
                    fresh_.length === 1
                      ? 'I kept out a scam.'
                      : `I kept out ${words(fresh_.length, 'scam')}.`
                  ),
                  ` ${fresh_[0].why}`
                ),
                el(
                  'div',
                  { class: 'go' },
                  el(
                    'button',
                    {
                      class: 'btn small',
                      type: 'button',
                      onclick: () => {
                        go('letters');
                        act('aside', () => api('aside', { do: 'seen' }));
                        const d = $('asideList').querySelector('details');
                        if (d) d.open = true;
                        $('asideBox').scrollIntoView({ block: 'center' });
                      },
                    },
                    'See it'
                  ),
                  el(
                    'button',
                    {
                      class: 'act',
                      type: 'button',
                      disabled: !!busy,
                      onclick: () => act('aside', () => api('aside', { do: 'seen' })),
                    },
                    'OK'
                  )
                )
              ),
          ],
        ]
      : []
  );
}
