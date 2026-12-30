'use strict';

let mailTrouble = '';
const mailDo = (what, body, said) =>
  act('mail', async () => {
    mailTrouble = '';
    try {
      S.post = await api(`post/${what}`, body || {});
      if (said) toast(said);
    } catch (e) {
      mailTrouble = e.message;
    }
  });
const copyIt = (t, said) => async () => {
  try {
    await navigator.clipboard.writeText(t);
    toast(said);
  } catch {
    toast(`Select it to copy it: ${t}`);
  }
};
const field = (label, props, button, run) => {
  const id = `m-${label.replace(/\W/g, '')}`,
    i = el('input', { id, type: 'text', ...props });
  return el(
    'form',
    {
      onsubmit: (e) => {
        e.preventDefault();
        if (i.value.trim()) run(i.value.trim());
        else i.focus();
      },
    },
    el('label', { for: id }, label),
    el(
      'div',
      { class: 'inline' },
      i,
      el('button', { class: 'btn small', disabled: !!busy }, button)
    )
  );
};
function drawMail() {
  const p = S.post;
  $('mailBox').hidden = !S.home || !!world;
  if ($('mailBox').hidden) return keyed($('mailSet'), []);
  const lead = (t) => el('p', { class: 'lead' }, t),
    wrong = mailTrouble || p.trouble;
  const box = !p.there
    ? el(
        'div',
        {},
        lead('Forward letters to me and I’ll sort them. I can email you each morning too.'),
        el(
          'div',
          { class: 'go' },
          p.url
            ? el(
                'a',
                { class: 'btn', href: p.url, target: '_blank', rel: 'noopener' },
                'Connect AgentMail'
              )
            : '',
          el(
            'button',
            {
              class: 'btn',
              type: 'button',
              disabled: !!busy,
              onclick: () =>
                act('mail', async () => {
                  S = await api('connect', {});
                  toast(S.post.there ? 'AgentMail is connected.' : 'It isn’t connected yet.');
                }),
            },
            'Check again'
          )
        )
      )
    : !p.inbox
      ? el(
          'div',
          {},
          lead('Forward letters to me and I’ll sort them. I can email you each morning too.'),
          el(
            'button',
            { class: 'btn main', type: 'button', disabled: !!busy, onclick: () => mailDo('open') },
            busy === 'mail' ? 'Setting it up' : 'Get my address'
          )
        )
      : el(
          'div',
          {},
          lead(
            `Forward anything here and I’ll sort it. ${S.alerts.wakes && p.to ? 'I wake up and look every 15 minutes, from 7am to 10pm.' : 'New mail is sorted when you open Marley.'}`
          ),
          el(
            'p',
            { class: 'addr' },
            el('b', {}, p.inbox),
            el(
              'button',
              { class: 'btn small', type: 'button', onclick: copyIt(p.inbox, 'Address copied.') },
              'Copy'
            )
          ),
          p.gmail
            ? el(
                'div',
                { class: 'aside' },
                el('p', {}, 'Gmail sent me a code to confirm forwarding: ', el('b', {}, p.gmail)),
                el(
                  'div',
                  { class: 'go' },
                  el(
                    'button',
                    {
                      class: 'btn small',
                      type: 'button',
                      onclick: copyIt(p.gmail, 'Code copied.'),
                    },
                    'Copy the code'
                  ),
                  el(
                    'button',
                    {
                      class: 'act',
                      type: 'button',
                      onclick: () => act('mail', () => api('post/gmail', {})),
                    },
                    'I’ve used it'
                  )
                )
              )
            : '',
          el(
            'details',
            { class: 'where' },
            el('summary', {}, 'Forward from Gmail automatically'),
            el(
              'ol',
              { class: 'steps' },
              el(
                'li',
                {},
                'On a computer, open Gmail settings, choose See all settings, then Forwarding and POP/IMAP.'
              ),
              el('li', {}, 'Choose Add a forwarding address and paste mine.'),
              el('li', {}, 'Gmail emails me a code. It’ll show up here, so you can paste it in.'),
              el(
                'li',
                {},
                'To send me only some mail, make a filter for your school or your bills and choose Forward it to.'
              )
            )
          ),
          el('h3', {}, 'Morning email'),
          !p.to && !p.asked
            ? field(
                'What’s your email address?',
                { type: 'email', autocomplete: 'email', placeholder: 'you@example.com' },
                'Send a code',
                (to) => mailDo('email', { to })
              )
            : p.asked
              ? el(
                  'div',
                  {},
                  field(
                    `Type the code I sent to ${p.asked}`,
                    { inputmode: 'numeric', autocomplete: 'one-time-code', maxlength: '12' },
                    'Confirm',
                    (code) =>
                      mailDo(
                        'code',
                        { code },
                        'That’s set up. I’ll email you on mornings when there’s something on.'
                      )
                  ),
                  el(
                    'button',
                    {
                      class: 'act',
                      type: 'button',
                      disabled: !!busy,
                      onclick: () => mailDo('email', { to: p.asked }, 'Sent again.'),
                    },
                    'Send it again'
                  )
                )
              : el(
                  'div',
                  {},
                  lead(
                    `${p.brief ? `Goes to ${p.to} on days with something on, even when Marley’s closed.` : `Off. It would go to ${p.to}.`} What you forward from there is added straight away. Mail from someone new waits for you the first time.`
                  ),
                  el(
                    'div',
                    { class: 'go' },
                    p.brief
                      ? el(
                          'label',
                          { class: 'at' },
                          'At ',
                          el('input', {
                            type: 'time',
                            value: p.at,
                            'aria-label': 'Time of the morning email',
                            onchange: (e) =>
                              e.target.value &&
                              mailDo(
                                'brief',
                                { on: true, at: e.target.value },
                                `I’ll send it at ${clock(e.target.value)}.`
                              ),
                          })
                        )
                      : '',
                    el(
                      'button',
                      {
                        class: 'btn small',
                        type: 'button',
                        disabled: !!busy,
                        onclick: () => mailDo('brief', { on: !p.brief }),
                      },
                      p.brief ? 'Turn it off' : 'Turn it on'
                    )
                  )
                )
        );
  if (p.inbox && p.to) box.append(el('h3', {}, 'When I write to you'), ...alerts(p.to));
  if (wrong) box.append(el('p', { class: 'flag', role: 'alert' }, wrong));
  keyed($('mailSet'), [
    [
      'm',
      [p.there, p.inbox, p.to, p.brief, p.at, p.asked, p.gmail, wrong, busy, S.alerts],
      () => box,
    ],
  ]);
}

const LEADS = [
  [0, 'Never'],
  [15, '15 minutes before'],
  [30, '30 minutes before'],
  [60, '1 hour before'],
  [120, '2 hours before'],
  [1440, 'The day before'],
];
function alerts(to) {
  const a = S.alerts,
    set = (b) => act('mail', () => api('post/alerts', b)),
    when = (at) =>
      new Date(at * 1000).toLocaleString([], {
        weekday: 'short',
        hour: 'numeric',
        minute: '2-digit',
      });
  const seg = (label, on, run) =>
    el(
      'div',
      { class: 'may' },
      el('span', {}, label),
      el(
        'div',
        { class: 'seg', role: 'group', 'aria-label': label },
        [
          [true, 'Yes'],
          [false, 'No'],
        ].map(([v, t]) =>
          el(
            'button',
            {
              type: 'button',
              'data-f': `${label}${t}`,
              'aria-pressed': String(on === v),
              disabled: !!busy,
              onclick: () => run(v),
            },
            t
          )
        )
      )
    );
  if (!a.on) return [seg('Email me when something matters', false, (on) => set({ on }))];
  const known = LEADS.some(([v]) => v === a.lead)
    ? LEADS
    : [...LEADS, [a.lead, `${a.lead} minutes before`]].sort((x, y) => x[0] - y[0]);
  return [
    seg('Email me when something matters', true, (on) => set({ on })),
    seg('When mail that comes in is urgent', a.urgent, (urgent) => set({ urgent })),
    el(
      'div',
      { class: 'may' },
      el('label', { for: 'lead' }, 'Before things on my calendar'),
      el(
        'select',
        { id: 'lead', disabled: !!busy, onchange: (e) => set({ lead: +e.target.value }) },
        known.map(([v, t]) => el('option', { value: v, selected: v === a.lead }, t))
      )
    ),
    el(
      'ul',
      { class: 'list' },
      a.watch.map((w) =>
        el(
          'li',
          {},
          el('span', {}, cap(w.say)),
          el(
            'button',
            {
              class: 'act',
              type: 'button',
              'aria-label': `Remove: ${w.say}`,
              disabled: !!busy,
              onclick: () => act('mail', () => api('post/unwatch', { id: w.id })),
            },
            'Remove'
          )
        )
      )
    ),
    field(
      'Also email me if',
      { placeholder: 'my landlord writes', maxlength: '200' },
      'Add',
      (say) =>
        act('mail', async () => {
          const r = await api('post/watch', { say });
          toast(r.said);
        })
    ),
    a.next
      ? el(
          'p',
          { class: 'hint' },
          `Next email: ${new Date(a.next).toLocaleString([], { weekday: 'long', hour: 'numeric', minute: '2-digit' })}.`
        )
      : '',
    a.log.length
      ? el(
          'details',
          { class: 'where' },
          el('summary', {}, 'What I’ve sent'),
          el(
            'ul',
            { class: 'list' },
            a.log.map((l) =>
              el('li', {}, el('span', {}, l.what), el('span', { class: 'none' }, when(l.at)))
            )
          )
        )
      : '',
  ];
}

function drawFirst() {
  keyed($('firstSet'), [
    ['l', 0, () => el('span', {}, 'When you give me a letter')],
    [
      's',
      [S.first, busy],
      () =>
        el(
          'div',
          { class: 'seg', role: 'group', 'aria-label': 'When you give me a letter' },
          [
            [true, 'Add it'],
            [false, 'Show me first'],
          ].map(([v, t]) =>
            el(
              'button',
              {
                type: 'button',
                'data-f': t,
                'aria-pressed': String(S.first === v),
                disabled: !!busy,
                onclick: () => act('trust', () => api('first', { on: v })),
              },
              t
            )
          )
        ),
    ],
  ]);
}
