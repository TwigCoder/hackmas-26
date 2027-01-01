'use strict';

function changing(sub, body, look0, fail) {
  let was = null;
  const row = el('div', { class: 'go tweaks' });
  const run = async (b, how) => {
    fail('');
    const all = [...row.children];
    all.forEach((x) => {
      x.disabled = true;
    });
    const t = b.textContent;
    b.textContent = 'Changing';
    try {
      const v = await api('rewrite', { subject: sub.value, body: body.value, change: how });
      was = [sub.value, body.value];
      sub.value = v.subject;
      body.value = v.body;
      look0();
      back.hidden = false;
    } catch (x) {
      fail(x.message);
    }
    b.textContent = t;
    all.forEach((x) => {
      x.disabled = false;
    });
  };
  const back = el(
    'button',
    {
      class: 'act',
      type: 'button',
      hidden: true,
      onclick: () => {
        [sub.value, body.value] = was;
        look0();
        back.hidden = true;
      },
    },
    'Undo that'
  );
  row.append(
    ...[
      ['Shorter', 'Make it shorter'],
      ['Friendlier', 'Make it warmer and friendlier'],
      ['Firmer', 'Make it firmer but still polite'],
      ['Simpler words', 'Use simpler words'],
    ].map(([t, how]) =>
      el(
        'button',
        { class: 'btn small', type: 'button', onclick: (e) => run(e.currentTarget, how) },
        t
      )
    ),
    back
  );
  return row;
}

function thinking(name) {
  const said = {
      ask: [
        'Working out what you need',
        'Still working on it. The AI is busy, so this may take a few more seconds.',
      ],
      find: [
        'Looking through your letters',
        'Still looking. The AI is busy, so this may take a few more seconds.',
      ],
      answer: ['Working on it', 'Still working on it'],
      give: ['Reading it', 'Still reading. Long letters take a little longer.'],
    }[name],
    p = $('thinking');
  if (!said) return () => {};
  const show_ = (t) => {
      p.textContent = t;
      p.hidden = false;
      scrollTo({ top: 0 });
    },
    a = setTimeout(() => show_(said[0]), 450),
    b = setTimeout(() => show_(said[1]), 5000);
  return () => {
    clearTimeout(a);
    clearTimeout(b);
    p.hidden = true;
  };
}

const setAi = (on) =>
  act('ai', async () => {
    await api('ai', { on });
    toast(
      on
        ? 'AI is on. You can turn it off in Settings.'
        : 'AI is off. I’ll read things with my own rules.'
    );
  });
const aiSays = () =>
  `The AI helps me read your letters, understand what you type and write things for you. The words you type, your lists and the text of your letters go to ${{ Gemini: 'Google’s Gemini, which may use them to improve its services', Claude: 'Anthropic', OpenAI: 'OpenAI' }[S.ai.own.end ? 'Gemini' : S.ai.name] || 'the AI you connect'}. Your photos stay on this device.`;

function plugs() {
  const a = S.ai,
    p = S.pinecone.connected,
    row = (name, about, on, url, optional) =>
      el(
        'li',
        {},
        el('div', {}, el('b', {}, name), el('small', {}, about)),
        on
          ? el('span', { class: 'on' }, 'Connected')
          : url
            ? el(
                'a',
                { class: 'btn small', href: url, target: '_blank', rel: 'noopener' },
                `Connect${optional ? '' : ` ${name}`}`
              )
            : el('span', {}, 'Not connected')
      );
  return el(
    'ul',
    { class: 'plugs' },
    a.there
      ? row(a.name, 'This is the AI. It reads letters, makes plans and answers questions.', true)
      : a.options.map((o) => row(o.name, o.about, false, o.url)),
    row(
      'Pinecone',
      `This is my memory. It finds the right line in your letters even if you use different words, and it keeps a backup.${S.pinecone.sealed ? ' It only ever holds locked copies.' : ''}`,
      p,
      a.memory
    ),
    S.home && !world
      ? row(
          'AgentMail',
          'This gives me an email address, so you can forward letters to me.',
          S.post.there,
          S.post.url
        )
      : ''
  );
}
let ownWrong = '';

function ownKey() {
  const end = S.ai.own.end,
    i = el('input', {
      type: 'password',
      id: 'ownkey',
      autocomplete: 'off',
      spellcheck: 'false',
      maxlength: '140',
      'aria-describedby': 'ownhint',
    });
  const send = (key) =>
    act('ownkey', async () => {
      ownWrong = '';
      try {
        const r = await api('ai/own', { key });
        toast(r.end ? 'Your key works. I’ll use it from now on.' : 'Your key is deleted.');
      } catch (e) {
        ownWrong = e.message;
      }
    });
  return el(
    'div',
    {},
    el('h3', {}, 'Your own Gemini key'),
    end
      ? el(
          'p',
          { class: 'addr' },
          el('b', {}, `Ends in ${end}`),
          el(
            'button',
            { class: 'act', type: 'button', disabled: !!busy, onclick: () => send('') },
            'Delete it'
          )
        )
      : el(
          'form',
          {
            onsubmit: (e) => {
              e.preventDefault();
              i.value.trim() ? send(i.value.trim()) : i.focus();
            },
          },
          el('label', { for: 'ownkey', class: 'hid' }, 'Your own Gemini key'),
          el(
            'div',
            { class: 'inline' },
            i,
            el('button', { class: 'btn small', disabled: !!busy }, 'Save')
          )
        ),
    ownWrong ? el('p', { class: 'flag', role: 'alert' }, ownWrong) : '',
    el(
      'p',
      { class: 'hint', id: 'ownhint' },
      end
        ? 'It’s encrypted, and never shown again. If it stops working I’ll tell you.'
        : [
            'Everyone here shares one free allowance. With your own key you don’t have to. ',
            el(
              'a',
              { href: 'https://aistudio.google.com/apikey', target: '_blank', rel: 'noopener' },
              'Get a free one from Google'
            ),
            '.',
          ]
    )
  );
}
function drawAi() {
  const a = S.ai,
    first = a.there && !a.chosen && !world && view === 'today';
  keyed(
    $('aiAsk'),
    first
      ? [
          [
            'a',
            busy,
            () =>
              el(
                'article',
                { class: 'card' },
                el('div', { class: 'top' }, el('h2', {}, 'Turn on AI?'), el('p', {}, aiSays())),
                el(
                  'div',
                  { class: 'feet' },
                  el(
                    'button',
                    {
                      class: 'btn main',
                      type: 'button',
                      disabled: !!busy,
                      onclick: () => setAi(true),
                    },
                    'Turn it on'
                  ),
                  el(
                    'button',
                    { class: 'btn', type: 'button', disabled: !!busy, onclick: () => setAi(false) },
                    'Not now'
                  )
                )
              ),
          ],
        ]
      : []
  );
  keyed($('ownSet'), world || !S.home ? [] : [['o', [a.own.end, ownWrong, busy], ownKey]]);
  keyed($('aiSet'), [
    [
      's',
      [a.there, a.name, a.on, a.left, a.trouble, busy, S.pinecone.connected, S.post.there],
      () =>
        el(
          'div',
          {},
          plugs(),
          el(
            'p',
            { class: 'lead' },
            a.there
              ? aiSays()
              : `No AI is connected, so I’m using my own simple rules.${S.home && !world ? ' Add a Gemini key below and I can do a lot more.' : ''}`
          ),
          a.on && a.trouble
            ? el(
                'p',
                { class: 'hint' },
                'It didn’t answer last time, so I used my own rules. I’ll keep trying.'
              )
            : a.on && a.left < 10
              ? el(
                  'p',
                  { class: 'hint' },
                  a.left
                    ? `${cap(words(a.left, 'more use'))} today, then I’ll use my own rules until tomorrow.${a.own.end ? '' : ' Your own free key gives you more.'}`
                    : `That’s all for today. I’ll use my own rules until tomorrow${a.own.end ? '' : ', or until you add your own free key below'}.`
                )
              : '',
          a.there
            ? el(
                'button',
                { class: 'btn', type: 'button', disabled: !!busy, onclick: () => setAi(!a.on) },
                a.on ? 'Turn AI off' : 'Turn AI on'
              )
            : el(
                'button',
                {
                  class: 'btn',
                  type: 'button',
                  disabled: !!busy,
                  onclick: () =>
                    act('ai', async () => {
                      S = await api('connect', {});
                      toast(S.ai.there ? `${S.ai.name} is connected.` : 'Nothing’s connected yet.');
                    }),
                },
                'Check again'
              )
        ),
    ],
  ]);
}

async function tellOthers(e, day) {
  const d = day || e.start.slice(0, 10),
    text = `${e.title}\n${fullDay(d)}${e.allday ? '' : `, ${clock(e.start.slice(11))} to ${clock(e.end.slice(11))}`}${e.place ? `\n${e.place}` : ''}`;
  try {
    if (navigator.share && matchMedia('(pointer:coarse)').matches)
      await navigator.share({ title: e.title, text });
    else {
      await navigator.clipboard.writeText(text);
      toast('Copied, ready to paste into a message.');
    }
  } catch {}
}

let townPick = null,
  townWrong = '';
function drawTown() {
  const t = S.town,
    find_ = (name, pick) =>
      act('town', async () => {
        townWrong = '';
        try {
          const r = await api('town', { name, pick });
          townPick = r.choose ? { name, list: r.choose } : null;
          if (r.town) toast(`I’ll watch the weather in ${r.town.name}.`);
        } catch (e) {
          townWrong = e.message;
        }
      });
  if (world) return keyed($('townSet'), []);
  keyed($('townSet'), [
    [
      't',
      [t, townPick, townWrong, busy],
      () => {
        const i = el('input', {
          type: 'text',
          id: 'town',
          autocomplete: 'address-level2',
          maxlength: '80',
          placeholder: S.you.us ? 'Austin, Texas' : 'Leeds',
        });
        return el(
          'div',
          {},
          el('h3', {}, 'Your town'),
          t
            ? el(
                'p',
                { class: 'addr' },
                el('b', {}, [t.name, t.area].filter(Boolean).join(', ')),
                el(
                  'button',
                  {
                    class: 'act',
                    type: 'button',
                    disabled: !!busy,
                    onclick: () => act('town', () => api('town', { name: '' })),
                  },
                  'Change'
                )
              )
            : el(
                'form',
                {
                  onsubmit: (e) => {
                    e.preventDefault();
                    i.value.trim() ? find_(i.value.trim()) : i.focus();
                  },
                },
                el('label', { for: 'town', class: 'hid' }, 'Your town'),
                el(
                  'div',
                  { class: 'inline' },
                  i,
                  el('button', { class: 'btn small', disabled: !!busy }, 'Save')
                )
              ),
          townPick && !t
            ? el(
                'div',
                { class: 'go', role: 'group', 'aria-label': 'Which one?' },
                el('span', {}, 'Which one?'),
                townPick.list.map((p, n) =>
                  el(
                    'button',
                    {
                      class: 'btn small',
                      type: 'button',
                      disabled: !!busy,
                      onclick: () => find_(townPick.name, n),
                    },
                    [p.name, p.area].filter(Boolean).join(', ')
                  )
                )
              )
            : '',
          townWrong ? el('p', { class: 'flag', role: 'alert' }, townWrong) : '',
          el(
            'p',
            { class: 'hint' },
            'I use this to check the weather for your plans. Nothing but the town is sent. Weather by ',
            el(
              'a',
              { href: 'https://open-meteo.com/', target: '_blank', rel: 'noopener' },
              'Open-Meteo'
            ),
            '.'
          )
        );
      },
    ],
  ]);
}

const Hearing = window.SpeechRecognition || window.webkitSpeechRecognition;
let ear = null;
const said_ = (t) => {
  t = t.trim();
  $('q').value = '';
  if (t) {
    const c = cap(t);
    asking(c) ? find(c) : ask({ goal: c });
  }
};
const canRecord = () => !!(S && S.hears && window.MediaRecorder && navigator.mediaDevices);
let own = false;
const deaf = () => own || store.get('mic-own') === '1' || !Hearing;

async function wav(blob) {
  const C = window.AudioContext || window.webkitAudioContext,
    c = new C(),
    b = await c.decodeAudioData(await blob.arrayBuffer());
  c.close();
  const o = new OfflineAudioContext(1, Math.max(1, Math.ceil(b.duration * 16000)), 16000),
    n = o.createBufferSource();
  n.buffer = b;
  n.connect(o.destination);
  n.start();
  const x = (await o.startRendering()).getChannelData(0);
  const v = new DataView(new ArrayBuffer(44 + x.length * 2)),
    put = (at, t) => [...t].forEach((l, i) => v.setUint8(at + i, l.charCodeAt(0)));
  put(0, 'RIFF');
  v.setUint32(4, 36 + x.length * 2, true);
  put(8, 'WAVEfmt ');
  v.setUint32(16, 16, true);
  v.setUint16(20, 1, true);
  v.setUint16(22, 1, true);
  v.setUint32(24, 16000, true);
  v.setUint32(28, 32000, true);
  v.setUint16(32, 2, true);
  v.setUint16(34, 16, true);
  put(36, 'data');
  v.setUint32(40, x.length * 2, true);
  let loud = 0;
  for (let i = 0; i < x.length; i++) {
    const y = Math.max(-1, Math.min(1, x[i]));
    loud = Math.max(loud, Math.abs(y));
    v.setInt16(44 + i * 2, y * 32767, true);
  }
  let t = '';
  const u = new Uint8Array(v.buffer);
  for (let i = 0; i < u.length; i += 32768) t += String.fromCharCode(...u.subarray(i, i + 32768));
  return { sound: btoa(t), loud, long: b.duration };
}
async function record() {
  let mic;
  const done = () => {
    ear = null;
    $('mic').setAttribute('aria-pressed', 'false');
    $('q').placeholder = holder;
  };
  ear = { stop() {} };
  $('mic').setAttribute('aria-pressed', 'true');
  try {
    mic = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch (e) {
    done();
    return toast(
      e.name === 'NotFoundError'
        ? 'I couldn’t find a microphone.'
        : 'I can’t hear you until you allow the microphone in your browser.'
    );
  }
  if (!store.get('mic-told2')) {
    store.set('mic-told2', '1');
    toast('Gemini writes down what you say. The sound isn’t kept here.');
  }
  const bits = [],
    r = new MediaRecorder(mic);
  r.ondataavailable = (e) => e.data.size && bits.push(e.data);
  r.onstop = async () => {
    clearTimeout(limit);
    mic.getTracks().forEach((t) => t.stop());
    $('q').placeholder = 'Writing it down';
    try {
      const w = await wav(new Blob(bits, { type: r.mimeType }));
      if (w.long < 0.4 || w.loud < 0.01) {
        done();
        return toast('I didn’t hear anything. Try again.');
      }
      const { said } = await api('hear', { sound: w.sound });
      done();
      said ? said_(said) : toast('I didn’t catch that. Try again.');
    } catch (e) {
      done();
      toast(/decode/i.test(e.name + e.message) ? 'That didn’t record. Try again.' : e.message);
    }
  };
  const limit = setTimeout(() => r.state !== 'inactive' && r.stop(), 40000);
  r.start();
  $('q').value = '';
  $('q').placeholder = 'Tap again when you’re done';
  ear = { stop: () => r.state !== 'inactive' && r.stop() };
}
function listen() {
  if (ear) return ear.stop();
  if (deaf())
    return canRecord()
      ? record()
      : toast('This browser can’t listen on its own. Turn on Gemini in Settings, or type it.');
  let said = '',
    went = '';
  ear = new Hearing();
  ear.lang = navigator.language;
  ear.interimResults = true;
  $('mic').setAttribute('aria-pressed', 'true');
  $('q').value = '';
  $('q').placeholder = 'Listening';
  if (!store.get('mic-told')) {
    store.set('mic-told', '1');
    toast(
      'Your browser turns speech into words, and may send the sound to the company that makes it.'
    );
  }
  ear.onresult = (e) => {
    said = [...e.results].map((r) => r[0].transcript).join('');
    $('q').value = said;
  };
  ear.onerror = (e) => {
    if (
      /network|service-not-allowed|language-not-supported/.test(e.error) &&
      navigator.onLine &&
      canRecord()
    ) {
      own = true;
      if (e.error !== 'network') store.set('mic-own', '1');
      went = 'Your browser couldn’t listen, so I will. Press the microphone and say it again.';
      return;
    }
    went =
      {
        'not-allowed': 'I can’t hear you until you allow the microphone in your browser.',
        'no-speech': 'I didn’t hear anything. Try again.',
        network: 'Your browser needs a connection to hear you.',
      }[e.error] || (e.error === 'aborted' ? '' : 'That didn’t work. Try typing it.');
  };
  ear.onend = () => {
    ear = null;
    $('mic').setAttribute('aria-pressed', 'false');
    $('q').placeholder = holder;
    if (went && !said.trim()) {
      $('q').value = '';
      return toast(went);
    }
    said_(said);
  };
  try {
    ear.start();
  } catch {
    ear.onend();
  }
}
if (Hearing || (window.MediaRecorder && navigator.mediaDevices)) {
  $('mic').hidden = false;
  $('ask').classList.add('hears');
  $('mic').onclick = listen;
}

const KEPT = 'kept-state',
  TODO = 'to-send';
let offline = false,
  queued = (() => {
    try {
      return JSON.parse(store.get(TODO) || '[]');
    } catch {
      return [];
    }
  })();
const saveQueue = () => store.set(TODO, JSON.stringify(queued));
let keptAt = 0,
  keptHead = '';
function keepState() {
  const head = JSON.stringify(S.head);
  if (world || (head === keptHead && Date.now() - keptAt < 60000)) return;
  keptAt = Date.now();
  keptHead = head;
  store.set(
    KEPT,
    JSON.stringify({ me, at: keptAt, s: { ...S, links: [], proposals: [], tour: null } })
  );
}
function forgetKept() {
  store.set(KEPT, '');
  queued = [];
  saveQueue();
}
function apply(s, q) {
  const kind = q.target.replace(/^desk:/, '').split('/')[0],
    list = s.desk[kind];
  if (!list) return;
  if (q.op === 'create') {
    if (!list.some((x) => x.ref === q.ref))
      list.push({
        got: false,
        done: false,
        paid: false,
        due: '',
        time: '',
        every: '',
        notes: '',
        for: '',
        text: '',
        amount: 0,
        currency: s.money.symbol,
        ...q.fields,
        ref: q.ref,
      });
  } else {
    const i = list.findIndex((x) => x.ref === q.target);
    if (i >= 0) q.op === 'remove' ? list.splice(i, 1) : Object.assign(list[i], q.fields);
  }
}

function wait_(path, body) {
  if (!S || world) return;
  if (path === 'propose' && body.goal && !asking(body.goal)) {
    const t = cap(body.goal.replace(/^to-do: /, ''));
    path = 'do';
    body = {
      goal: body.goal,
      op: 'create',
      target: 'desk:task',
      fields: { title: t.slice(0, 200) },
    };
  } else if (path !== 'do' || !/^desk:/.test(body.target) || /^desk:\w+\/off-/.test(body.target))
    return;
  const q = {
    ...body,
    ref: `desk:${body.target.replace(/^desk:/, '').split('/')[0]}/off-${Date.now()}-${queued.length}`,
  };
  queued.push(q);
  saveQueue();
  apply(S, q);
  setOffline(true);
  return {
    link: '',
    links: [],
    waiting: true,
    status: 'empty',
    id: '',
    changes: [],
    said: 'Saved on this phone. I’ll sort it out when you’re back online.',
  };
}
function setOffline(on) {
  offline = on;
  const n = queued.length;
  $('offline').hidden = !on && !n;
  $('offline').textContent = on
    ? `No connection. This is what you had last time${n ? `, and ${words(n, 'change')} will be saved when you’re back` : ''}.`
    : n
      ? 'Saving what you did while you were offline.'
      : '';
}
let sending = false;
async function sendQueue() {
  if (sending || !queued.length) return setOffline(false);
  sending = true;
  let lost_ = 0;
  try {
    while (queued.length) {
      const { ref, goal, ...q } = queued[0],
        send = (path, body) =>
          fetch('/api/' + path, { method: 'POST', headers: heads(), body: JSON.stringify(body) });
      let r = null;
      if (goal) {
        r = await send('propose', { goal });
        if (r.status === 429 || r.status >= 500) break;
        const p = r.ok ? await r.json() : {};
        if (p.sure && !S.stopped)
          r = await send('commit', { id: p.id, chosen: p.changes.map((c) => c.n), seal: p.seal });
        else if (!(
          p.status === 'done' ||
          (p.status === 'waiting' && p.id) ||
          (p.status === 'empty' && p.said)
        ))
          r = null;
      }
      if (!r || (!r.ok && goal)) r = await send('do', q);
      if (r.status === 429 || r.status >= 500) break;
      if (!r.ok) lost_++;
      queued.shift();
      saveQueue();
    }
  } catch {
    return setOffline(true);
  } finally {
    sending = false;
  }
  setOffline(false);
  if (!queued.length)
    toast(
      lost_
        ? `Back online. ${cap(words(lost_, 'change'))} didn’t fit any more, because something else had changed.`
        : 'Back online, and everything’s saved.'
    );
  refresh();
}
function openKept() {
  try {
    const k = JSON.parse(store.get(KEPT) || 'null');
    if (!k || k.me !== me || world) return false;
    S = { ahead: [], sky: [], town: null, post: {}, first: true, ...k.s };
    S.now = new Date().toISOString();
    queued.forEach((q) => apply(S, q));
    W = W || {};
    setOffline(true);
    draw();
    return true;
  } catch {
    return false;
  }
}
addEventListener('online', () => refresh());

const apple =
    /iPhone|iPad/.test(navigator.userAgent) ||
    (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1),
  installed = matchMedia('(display-mode: standalone)').matches || navigator.standalone;

if (apple) document.querySelector('link[rel=manifest]').href = 'apple.webmanifest';
let canInstall = null;
addEventListener('beforeinstallprompt', (e) => {
  e.preventDefault();
  canInstall = e;
  if (S) draw();
});
addEventListener('appinstalled', () => {
  canInstall = null;
  if (S) draw();
});
if ('serviceWorker' in navigator && isSecureContext)
  navigator.serviceWorker.register('sw.js').catch(() => {});
function drawInstall() {
  const way =
    installed || world
      ? ''
      : apple
        ? 'apple'
        : canInstall
          ? 'ask'
          : /Android/.test(navigator.userAgent)
            ? 'menu'
            : '';
  $('installBox').hidden = !way;
  keyed(
    $('install'),
    way
      ? [
          [
            'i',
            [way, busy],
            () =>
              el(
                'div',
                {},
                el(
                  'p',
                  { class: 'lead' },
                  'It opens like any other app, and your lists work without a signal.'
                ),
                way === 'ask'
                  ? el(
                      'button',
                      {
                        class: 'btn',
                        type: 'button',
                        onclick: async () => {
                          const e = canInstall;
                          canInstall = null;
                          await e.prompt();
                          draw();
                        },
                      },
                      'Install Marley'
                    )
                  : way === 'apple'
                    ? el(
                        'ol',
                        { class: 'steps' },
                        signedIn()
                          ? ''
                          : el('li', {}, 'Press the button below, so the app opens your account.'),
                        el('li', {}, 'Tap Share in Safari, then Add to Home Screen.'),
                        signedIn()
                          ? el('li', {}, 'Open Marley from your Home Screen and sign in.')
                          : el(
                              'button',
                              {
                                class: 'btn',
                                type: 'button',
                                onclick: () => {
                                  history.replaceState(null, '', `${location.pathname}#home=${me}`);
                                  toast('Ready. Now tap Share, then Add to Home Screen.');
                                },
                              },
                              'Get ready'
                            )
                      )
                    : el('p', {}, 'Open your browser’s menu and choose Add to Home screen.')
              ),
          ],
        ]
      : []
  );
}

async function shared() {
  if (!/[?&]shared\b/.test(location.search)) return;
  history.replaceState(null, '', location.pathname);
  try {
    const c = await caches.open('marley-shared'),
      files = [];
    let text = '';
    for (const k of await c.keys()) {
      const r = await c.match(k),
        name = decodeURIComponent(r.headers.get('X-Name') || '');
      if (name)
        files.push(new File([await r.blob()], name, { type: r.headers.get('Content-Type') }));
      else text = await r.text();
    }
    await caches.delete('marley-shared');
    if (files.length) giveFiles(files);
    else if (text.trim())
      text.length > 160 || text.trim().includes('\n') ? giveText(text) : ask({ goal: text.trim() });
  } catch {
    trouble('That didn’t come through. Try adding it here instead.');
  }
}
