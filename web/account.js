let signing = '';
const newKey = () => {
  me = [...crypto.getRandomValues(new Uint8Array(16))]
    .map((b) => b.toString(16).padStart(2, '0'))
    .join('');
  store.set('visitor', me);
};
const signedIn = () => !!(S && S.account && S.account.email);
const guest = () => !!(S && S.account && S.account.guest);
function forgetHere() {
  try {
    localStorage.clear();
  } catch {}
  newKey();
}

const SIGN = {
  in: { head: 'Sign in', go: 'Sign in', busy: 'Signing in' },
  up: {
    head: 'Create your account',
    big: 'Open Marley on your phone, your laptop or anywhere else.',
    go: 'Create account',
    busy: 'Creating',
  },
  forgot: {
    head: 'Reset your password',
    big: 'I’ll email you a code.',
    go: 'Email me a code',
    busy: 'Sending',
  },
  reset: {
    head: 'Check your email',
    big: 'If there’s an account with that email, a code is on its way. It works for 15 minutes.',
    go: 'Save and sign in',
    busy: 'Saving',
  },
  password: {
    head: 'Change your password',
    big: 'This signs you out everywhere else.',
    go: 'Change password',
    busy: 'Changing',
  },
};
let typedEmail = '';

function signForm(kind, after, other = [], note = '') {
  const t = SIGN[kind],
    id = (n) => `acc-${n}`,
    say = el('p', { class: 'say', role: 'alert', hidden: !note }, note);
  const box = (n, label, type, auto, more = {}) =>
    el(
      'label',
      { class: 'field', for: id(n) },
      el('span', {}, label),
      el('input', {
        id: id(n),
        name: n,
        type,
        autocomplete: auto,
        required: true,
        maxlength: '200',
        ...more,
      })
    );
  const mail = box('email', 'Email', 'email', 'username', {
      inputmode: 'email',
      autocapitalize: 'none',
      spellcheck: 'false',
    }),
    code = box('code', 'Code from the email', 'text', 'one-time-code', {
      inputmode: 'numeric',
      maxlength: '10',
    });
  const spare = box('spare', 'Recovery code', 'text', 'off', {
    autocapitalize: 'characters',
    spellcheck: 'false',
    maxlength: '40',
  });
  spare.hidden = true;
  spare.querySelector('input').required = false;
  const old = box('old', 'Current password', 'password', 'current-password'),
    word = box(
      'password',
      kind === 'in' || kind === 'up' ? 'Password' : 'New password',
      'password',
      kind === 'in' ? 'current-password' : 'new-password',
      kind === 'in' ? {} : { minlength: '8', 'aria-describedby': id('rule') }
    );
  mail.querySelector('input').value = typedEmail || store.get('account') || '';
  const show = el(
    'button',
    {
      class: 'act',
      type: 'button',
      'aria-pressed': 'false',
      onclick: () => {
        const on = show.getAttribute('aria-pressed') !== 'true';
        show.setAttribute('aria-pressed', String(on));
        show.textContent = on ? 'Hide password' : 'Show password';
        form.querySelectorAll('#acc-password,#acc-old').forEach((i) => {
          i.type = on ? 'text' : 'password';
        });
      },
    },
    'Show password'
  );
  const parts = {
    in: [mail, word, show],
    up: [mail, word, el('p', { class: 'hint', id: id('rule') }, 'At least 8 characters.'), show],
    forgot: [mail],
    reset: [
      code,
      spare,
      word,
      el('p', { class: 'hint', id: id('rule') }, 'At least 8 characters.'),
      show,
    ],
    password: [
      old,
      word,
      el('p', { class: 'hint', id: id('rule') }, 'At least 8 characters.'),
      show,
    ],
  }[kind];
  const main = el('button', { class: 'btn main' }, t.go);
  const form = el(
    'form',
    {
      class: 'step sign',
      novalidate: true,
      onsubmit: async (e) => {
        e.preventDefault();
        const v = Object.fromEntries(new FormData(form));
        say.hidden = true;
        const gap = [...form.querySelectorAll('input')].find(
          (i) => !i.value.trim() && !i.closest('[hidden]')
        );
        if (gap) {
          say.textContent = `Fill in ${{ email: 'your email', password: 'a password', old: 'your current password', code: 'the code', spare: 'your recovery code' }[gap.name]}.`;
          say.hidden = false;
          return gap.focus();
        }
        if (v.email) typedEmail = v.email.trim();
        main.disabled = true;
        main.textContent = t.busy;
        try {
          await api(`account/${kind}`, { ...v, email: v.email || typedEmail });
          if (kind === 'in' || kind === 'up' || kind === 'reset')
            store.set('account', typedEmail.toLowerCase());
          await after();
        } catch (err) {
          if (/recovery code too/.test(err.message)) spare.hidden = false;
          say.textContent = err.message;
          say.hidden = false;
        }
        main.disabled = false;
        main.textContent = t.go;
      },
    },
    el('h1', { tabindex: '-1' }, t.head),
    t.big ? el('p', { class: 'big' }, t.big) : '',
    parts,
    say,
    el('div', { class: 'go' }, main, other)
  );
  return form;
}
const plain_ = (t, go, cls = 'act') => el('button', { class: cls, type: 'button', onclick: go }, t);

function startAgain() {
  const email = store.get('account');
  forgetHere();
  if (email) store.set('account', email);
  signing = '';
  history.replaceState(null, '', location.pathname);
  location.reload();
}

function openSign(kind, note = '') {
  signing = kind;
  document.body.classList.add('at-first');
  $('sheet').hidden = $('bar').hidden = true;
  const shut = () => {
      signing = '';
      first = null;
      $('first').replaceChildren();
      if (S) {
        draw();
        scrollTo(0, 0);
      } else location.reload();
    },
    gone = !S && !!note;
  const other = {
    in: () => [
      plain_('Create an account', async () => {
        if (gone) {
          await leaveHere(false);
          store.set('visitor', '');
          store.set('account', '');
          return location.reload();
        }
        openSign('up');
      }),
      plain_('Forgot your password?', () => openSign('forgot')),
      gone ? '' : plain_('Back', shut),
    ],
    up: () => [plain_('Sign in instead', () => openSign('in')), plain_('Back', shut)],
    forgot: () => [plain_('Back', () => openSign('in'))],
    reset: () => [
      plain_('Send another code', () => openSign('forgot')),
      plain_('Back', () => openSign('in')),
    ],
    password: () => [plain_('Back', shut)],
  }[kind]();
  const after = {
    in: startAgain,
    reset: startAgain,
    forgot: () => openSign('reset'),
    up: async () => {
      newKey();
      await refresh();
      shut();
      toast('Your account is ready. Sign in with it on any device.');
    },
    password: async () => {
      await refresh();
      shut();
      toast('Password changed. Everywhere else is signed out.');
    },
  }[kind];
  const lose =
    kind === 'in' && S && !signedIn() && S.links.length
      ? 'What you’ve added here without an account won’t move over. To keep it, create an account instead.'
      : '';
  $('first').replaceChildren(
    el(
      'main',
      { class: 'first' },
      el('div', { class: 'mark' }, 'Marley'),
      signForm(kind, after, other, note || lose)
    )
  );
  const i = $('first').querySelector('input:placeholder-shown, input'),
    empty = [...$('first').querySelectorAll('input')].find((x) => !x.value);
  (empty || i).focus({ preventScroll: true });
  document.title = `${SIGN[kind].head} · Marley`;
  scrollTo(0, 0);
}
async function leaveHere(again = true) {
  try {
    await api('account/out', {});
  } catch (e) {
    if (e.away) return trouble('You need a connection to sign out.');
  }
  forgetHere();
  if (again) location.reload();
}

function accountRows() {
  if (!S.account) return [];
  const row = (k, sig, make) => [`acc${k}`, [sig, busy], make],
    a = S.account,
    btn = (t, go) =>
      el(
        'li',
        {},
        el('button', { class: 'act', type: 'button', disabled: !!busy, onclick: go }, t)
      );
  if (!a.email)
    return [
      row('up', a.guest, () =>
        el(
          'li',
          { class: 'acc' },
          el(
            'p',
            {},
            guest()
              ? 'You don’t have an account, so this home is deleted a day after you last open it.'
              : 'You don’t have an account yet, so this only opens in this browser.'
          ),
          el(
            'div',
            { class: 'go' },
            el(
              'button',
              { class: 'btn small', type: 'button', onclick: () => openSign('up') },
              'Create an account'
            ),
            plain_('Sign in', () => openSign('in'))
          )
        )
      ),
    ];
  return [
    row('who', a.email + a.devices, () =>
      el(
        'li',
        { class: 'acc' },
        el('p', {}, el('b', {}, a.email)),
        el(
          'p',
          { class: 'hint' },
          a.devices > 1 ? `Signed in on ${a.devices} devices.` : 'Signed in on this device.'
        )
      )
    ),
    row('word', '', () => btn('Change password', () => openSign('password'))),
    ...(a.devices > 1
      ? [
          row('others', '', () =>
            btn('Sign out everywhere else', () =>
              act('others', async () => {
                await api('account/others', {});
                toast('Signed out everywhere else.');
              })
            )
          ),
        ]
      : []),
    row('out', '', () => btn('Sign out', () => leaveHere())),
  ];
}

let spare_ = '',
  seen_ = null;
function lockRows() {
  if (world || !S.home) return [];
  const a = S.account || {},
    row = (k, sig, make) => [`lock${k}`, [sig, busy], make];
  const flip = (on) =>
    act('only', async () => {
      const r = await api('account/only', { on });
      spare_ = r.code;
      toast(on ? 'Only your password opens your home now.' : 'I can work while you’re away again.');
    });
  return [
    row('how', [a.only, spare_, a.email, S.leave, S.post.to], () =>
      el(
        'li',
        { class: 'acc' },
        el(
          'p',
          {},
          el('b', {}, 'Everything here is encrypted with a secret key I made for your home.'),
          ' ',
          !a.email
            ? 'Create an account and your password opens it on any device.'
            : a.only
              ? S.leave
                ? 'Only your password or your recovery code can open it. The text of your upcoming reminders is kept where I can send it. I can’t read anything else, or check your email, while you’re away.'
                : 'Only your password or your recovery code can open it. I can’t send alerts or read your email while you’re away.'
              : 'Your password opens it. I can open it too, so alerts and email work while you’re away.'
        ),
        spare_
          ? el(
              'div',
              { class: 'spare' },
              el(
                'p',
                {},
                'Your recovery code. Write it down now, because I can’t show it again. Without it, forgetting your password means losing everything here.'
              ),
              el('code', {}, spare_),
              el(
                'div',
                { class: 'go' },
                el(
                  'button',
                  {
                    class: 'btn small',
                    type: 'button',
                    onclick: async () => {
                      try {
                        await navigator.clipboard.writeText(spare_);
                        toast('Copied.');
                      } catch {
                        toast('Select the code and copy it.');
                      }
                    },
                  },
                  'Copy'
                ),
                plain_('I’ve saved it', () => {
                  spare_ = '';
                  draw();
                })
              )
            )
          : '',
        a.email
          ? el(
              'div',
              { class: 'go' },
              a.only
                ? [
                    el(
                      'button',
                      {
                        class: 'act',
                        type: 'button',
                        disabled: !!busy,
                        onclick: () => flip(false),
                      },
                      'Let Marley work while I’m away'
                    ),
                    S.post.to || S.leave
                      ? el(
                          'button',
                          {
                            class: 'act',
                            type: 'button',
                            disabled: !!busy,
                            onclick: () =>
                              act('leave', async () => {
                                await api('account/leave', { on: !S.leave });
                                toast(
                                  S.leave
                                    ? 'Reminders stop while you’re away.'
                                    : 'You’ll still get your reminders by email.'
                                );
                              }),
                          },
                          S.leave ? 'Stop reminders while I’m away' : 'Still email me reminders'
                        )
                      : '',
                  ]
                : el(
                    'button',
                    { class: 'act', type: 'button', disabled: !!busy, onclick: () => flip(true) },
                    'Only let my password open it'
                  )
            )
          : ''
      )
    ),
    ...(S.pinecone.sealed
      ? [
          row('see', [seen_ && seen_.id], () =>
            el(
              'li',
              { class: 'acc' },
              seen_
                ? el(
                    'div',
                    { class: 'proof' },
                    el('h3', {}, 'What you see'),
                    el('p', {}, seen_.yours),
                    el('h3', {}, 'What Pinecone holds'),
                    el('p', { class: 'raw' }, seen_.box + '…'),
                    el('p', { class: 'raw' }, `Each word, as a code: ${seen_.words}`),
                    el(
                      'p',
                      { class: 'raw' },
                      `Its meaning, as scrambled numbers: ${seen_.meaning.join(', ')}…`
                    ),
                    el(
                      'p',
                      { class: 'hint' },
                      `I just got this from Pinecone and unlocked it with your home’s secret key. I made that key when you started, and I use it for you. ${seen_.other ? '' : 'No other key can unlock it. '}Pinecone has ${seen_.count.toLocaleString()} ${seen_.count === 1 ? 'piece' : 'pieces'} of yours, all locked.`
                    ),
                    plain_('Close', () => {
                      seen_ = null;
                      draw();
                    })
                  )
                : el(
                    'button',
                    {
                      class: 'act',
                      type: 'button',
                      disabled: !!busy,
                      onclick: () =>
                        act('sealed', async () => {
                          seen_ = await api('sealed');
                        }),
                    },
                    'See what Pinecone holds'
                  )
            )
          ),
        ]
      : []),
  ];
}
