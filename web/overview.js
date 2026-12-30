'use strict';

(() => {
  const $ = (id) => document.getElementById(id),
    enc = new TextEncoder(),
    sub = window.crypto && crypto.subtle;
  const hex = (b) => [...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, '0')).join('');
  const make = (tag, text, cls) => {
    const n = document.createElement(tag);
    if (text != null) n.textContent = text;
    if (cls) n.className = cls;
    return n;
  };
  const mac = async (raw, text) =>
    new Uint8Array(
      await sub.sign(
        'HMAC',
        await sub.importKey('raw', raw, { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']),
        enc.encode(text)
      )
    );

  const STOP = new Set(
    'a an the to of in on for and or is it this that i my me we our you your do does did have has had what when where who how much many be are was were will can with at by from as if so'.split(
      ' '
    )
  );
  const stem = (w) => (w.length > 4 ? w.replace(/(?:ing|ed|es|s)$/, '') : w);
  const flat = (s) =>
    s
      .toLowerCase()
      .normalize('NFKD')
      .replace(/[^\x00-\x7f]/g, '');
  const split = (s) => flat(s).match(/[a-z0-9]+(?:[-/][a-z0-9]*\d[a-z0-9]*)?/g) || [];
  async function lock(raw, text, id) {
    const box = await sub.importKey('raw', await mac(raw, 'marley/box'), 'AES-GCM', false, [
        'encrypt',
        'decrypt',
      ]),
      name = await mac(raw, 'marley/name'),
      word = await mac(raw, 'marley/word');
    const tag = hex(await mac(name, id)).slice(0, 32),
      n = crypto.getRandomValues(new Uint8Array(12));
    const shut = new Uint8Array(
      await sub.encrypt(
        { name: 'AES-GCM', iv: n, additionalData: enc.encode(tag) },
        box,
        enc.encode('-' + text)
      )
    );
    const all = new Uint8Array(13 + shut.length);
    all[0] = 1;
    all.set(n, 1);
    all.set(shut, 13);
    const words = [];
    for (const w of split(text))
      words.push([w, STOP.has(w) ? '' : 'w' + hex(await mac(word, stem(w))).slice(0, 14)]);
    return { tag, all, words, box: btoa(String.fromCharCode(...all)) };
  }
  async function open(raw, all, tag) {
    const box = await sub.importKey('raw', await mac(raw, 'marley/box'), 'AES-GCM', false, [
      'decrypt',
    ]);
    return new TextDecoder()
      .decode(
        await sub.decrypt(
          { name: 'AES-GCM', iv: all.slice(1, 13), additionalData: enc.encode(tag) },
          box,
          all.slice(13)
        )
      )
      .slice(1);
  }
  const fresh = () => crypto.getRandomValues(new Uint8Array(32));
  let key,
    got,
    turn = 0;
  async function draw() {
    const mine = ++turn,
      made = await lock(key, $('line').value, 'line-1');
    if (mine !== turn) return;
    got = made;
    $('l-id').textContent = got.tag;
    $('l-box').textContent = got.box;
    $('l-said').textContent = '';
    $('l-words').replaceChildren(
      ...got.words.map(([w, t]) => {
        const s = make('span', w, t ? '' : 'no');
        s.append(make('code', t || 'left out'));
        return s;
      })
    );
  }
  const say = (id, text, good) => {
    $(id).textContent = text;
    $(id).className = 'verdict ' + (good ? 'good' : 'bad');
  };

  const sorted = (v) =>
    Array.isArray(v)
      ? v.map(sorted)
      : v && typeof v === 'object'
        ? Object.fromEntries(
            Object.keys(v)
              .sort()
              .map((k) => [k, sorted(v[k])])
          )
        : v;
  const digest = async (e) =>
    hex(
      await sub.digest(
        'SHA-256',
        enc.encode(JSON.stringify([e.prev, e.seq, e.at, e.kind, e.link, sorted(e.body)]))
      )
    );
  const TOLD = [
    ['intended', 'Grandma visits, Jan 8 to 10'],
    ['intended', 'Make the guest bed, Jan 7'],
    ['intended', 'Buy tea and scones'],
    ['undoing', 'Take off the visit'],
    ['undone', 'Undo, put it all back'],
  ];
  let events = [];
  async function write() {
    let prev = '0'.repeat(64);
    events = [];
    for (const [n, [kind, text]] of TOLD.entries()) {
      const e = {
        seq: n + 1,
        at: 1799900000.5 + n * 60,
        kind,
        link: `l-${n + 1}`,
        body: { text },
        prev,
      };
      e.hash = prev = await digest(e);
      events.push(e);
    }
    $('c-rows').replaceChildren(
      ...events.map((e) => {
        const li = make('li'),
          i = make('input');
        i.type = 'text';
        i.value = e.body.text;
        i.maxLength = 90;
        i.setAttribute('aria-label', `Entry ${e.seq}`);
        i.addEventListener('input', () => {
          e.body.text = i.value;
          check();
        });
        li.append(make('span', e.seq), i, make('code'));
        return li;
      })
    );
    check();
  }
  async function check() {
    const real = await Promise.all(events.map(digest)),
      bad = real.findIndex((h, n) => h !== events[n].hash);
    [...$('c-rows').children].forEach((li, n) => {
      li.className = bad < 0 || n < bad ? '' : n === bad ? 'bad' : 'after';
      li.lastChild.textContent = n === bad ? real[n].slice(0, 12) : events[n].hash.slice(0, 12);
    });
    bad < 0
      ? say('c-said', `All ${events.length} entries match their hashes.`, true)
      : say(
          'c-said',
          `Entry ${bad + 1} doesn’t match its hash anymore, so Marley wouldn’t trust it or anything after it.`,
          false
        );
  }

  const NS = 'http://www.w3.org/2000/svg',
    put = (svg, tag, at, text) => {
      const n = document.createElementNS(NS, tag);
      for (const k in at) n.setAttribute(k, at[k]);
      if (text) n.textContent = text;
      svg.append(n);
      return n;
    };
  function trace(svg) {
    const a = 16.7,
      z = 421.3,
      x = (s) => 4 + ((s - a) / (z - a)) * 1032,
      up = 'var(--green)',
      down = 'var(--night)';
    put(svg, 'rect', { x: x(46.2), y: 50, width: x(301) - x(46.2), height: 38, fill: down });
    put(svg, 'rect', { x: x(301.5), y: 50, width: x(420.8) - x(301.5), height: 38, fill: down });
    for (let s = a; s <= 46.2; s += 0.5)
      put(svg, 'rect', { x: x(s), y: 50, width: 0.8, height: 38, fill: up });
    put(svg, 'rect', { x: x(301) - 2, y: 26, width: 5, height: 62, fill: 'var(--red)' });
    put(svg, 'text', { x: 4, y: 116 }, 'Awake, 30 s');
    put(svg, 'text', { x: 4, y: 138, class: 'q' }, '22:19:16');
    put(
      svg,
      'text',
      { x: x(173), y: 75, 'text-anchor': 'middle', style: 'fill:#eff4eb' },
      'Frozen, 254.8 seconds'
    );
    put(
      svg,
      'text',
      { x: x(361), y: 75, 'text-anchor': 'middle', style: 'fill:#eff4eb' },
      'Frozen again'
    );
    put(svg, 'text', { x: x(301) - 12, y: 38, 'text-anchor': 'end' }, 'Awake for half a second');
    put(svg, 'text', { x: x(301), y: 116, 'text-anchor': 'middle' }, 'Alarm set for 22:24:00');
    put(
      svg,
      'text',
      { x: x(301), y: 138, 'text-anchor': 'middle', class: 'q' },
      'job ran at 22:24:01.5'
    );
  }
  const long = (s) =>
    s < 90
      ? `${Math.round(s)} seconds`
      : s < 5400
        ? `${Math.round(s / 60)} minutes`
        : `${(s / 3600).toFixed(1)} hours`;
  async function live() {
    const box = $('live');
    let d;
    try {
      d = await (await fetch('/api/live')).json();
    } catch {
      d = null;
    }
    if (!d || !d.now) return void box.remove();
    const p = d.pinecone,
      out = [];
    if (!d.sprite)
      out.push(
        make(
          'p',
          'You’re looking at a copy of Marley on a laptop, so there’s no sleep log to show. On the Sprite, you’d see it here.'
        )
      );
    else {
      const from = Math.max(d.since, d.now - 86400),
        naps = d.naps.filter((n) => n[1] > from).map(([a, b]) => [Math.max(a, from), b]),
        slept = naps.reduce((s, [a, b]) => s + b - a, 0),
        last = naps[naps.length - 1];
      out.push(
        make(
          'p',
          last
            ? `The Sprite running this page has been asleep for ${long(slept)} of the last ${long(d.now - from)}. It last woke up ${long(d.now - last[1])} ago, after sleeping for ${long(last[1] - last[0])}.`
            : `The Sprite running this page has been awake for ${long(d.now - from)}, which is as far back as its log goes. It goes to sleep when nobody is connected.`
        )
      );
      if (last) {
        const svg = document.createElementNS(NS, 'svg'),
          w = d.now - from;
        svg.setAttribute('viewBox', '0 0 1000 26');
        svg.setAttribute('class', 'sleep');
        svg.setAttribute('aria-hidden', 'true');
        svg.style.marginTop = '12px';
        put(svg, 'rect', { x: 0, y: 0, width: 1000, height: 26, fill: 'var(--green)' });
        for (const [a, b] of naps)
          put(svg, 'rect', {
            x: ((a - from) / w) * 1000,
            y: 0,
            width: Math.max(1, ((b - a) / w) * 1000),
            height: 26,
            fill: 'var(--night)',
          });
        out.push(svg, make('p', 'Green means awake and blue means asleep.'));
      }
    }
    if (p && p.pieces)
      out.push(
        make(
          'p',
          `Pinecone currently stores ${p.pieces.toLocaleString()} encrypted pieces for ${p.homes} home${p.homes === 1 ? '' : 's'}. It took ${p.ms} ms to answer just now.`
        )
      );
    box.replaceChildren(...out);
  }

  window.marleyParts = { lock, open, digest, split, stem, hex };
  document.addEventListener('DOMContentLoaded', () => {
    trace($('trace'));
    live();
    fetch('film.mp4', { headers: { Range: 'bytes=0-0' } }).then(
      (r) => r.ok || document.querySelector('.film').remove(),
      () => {}
    );
    if (!sub) {
      for (const id of ['lock', 'hist'])
        $(id).replaceChildren(
          make(
            'p',
            'This only works on a secure page (https), because it uses the encryption built into your browser.'
          )
        );
      return;
    }
    key = fresh();
    draw();
    write();
    $('line').addEventListener('input', draw);
    $('l-new').addEventListener('click', () => {
      key = fresh();
      draw();
    });
    $('c-back').addEventListener('click', write);
    $('l-open').addEventListener('click', async () =>
      say('l-said', `It says: “${await open(key, got.all, got.tag)}”`, true)
    );
    $('l-wrong').addEventListener('click', async () => {
      try {
        await open(fresh(), got.all, got.tag);
      } catch {
        say('l-said', 'That key doesn’t work, so you can’t read any of it.', false);
      }
    });
  });
})();
