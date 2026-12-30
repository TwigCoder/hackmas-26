'use strict';

const Reader = (() => {
  let engine = null,
    telling = () => {};
  function script(src) {
    return new Promise((ok, no) => {
      const s = document.createElement('script');
      s.src = src;
      s.onload = ok;
      s.onerror = () =>
        no(Error('The part that reads photos didn’t load. Check your connection and try again.'));
      document.head.append(s);
    });
  }
  async function eyes() {
    if (!engine)
      engine = (async () => {
        await script('/readers/tesseract.min.js');
        return Tesseract.createWorker('eng', 1, {
          workerPath: '/readers/worker.min.js',
          corePath: '/readers/',
          langPath: '/readers',
          workerBlobURL: false,
          gzip: true,
          logger: (m) => telling(m.status === 'recognizing text' ? 0.15 + 0.85 * m.progress : 0.1),
          errorHandler: () => {},
        });
      })().catch((e) => {
        engine = null;
        throw e instanceof Error
          ? e
          : Error('The part that reads photos didn’t start. Reload the page and try again.');
      });
    return engine;
  }

  function clean(source, w, h, most = 2600) {
    const k = Math.min(
        2.5,
        Math.max(Math.min(1700, most) / Math.max(w, h), Math.min(1, most / Math.max(w, h)))
      ),
      c = document.createElement('canvas');
    c.width = Math.round(w * k);
    c.height = Math.round(h * k);
    const g = c.getContext('2d', { willReadFrequently: true });
    g.fillStyle = '#fff';
    g.fillRect(0, 0, c.width, c.height);
    g.drawImage(source, 0, 0, c.width, c.height);
    const img = g.getImageData(0, 0, c.width, c.height),
      d = img.data,
      n = c.width * c.height,
      W = c.width,
      H = c.height,
      grey = new Uint8ClampedArray(n);
    for (let i = 0; i < n; i++)
      grey[i] = (d[i * 4] * 77 + d[i * 4 + 1] * 150 + d[i * 4 + 2] * 29) >> 8;
    const step = Math.max(24, Math.round(Math.max(W, H) / 48)),
      gw = Math.ceil(W / step),
      gh = Math.ceil(H / step),
      paper = new Float32Array(gw * gh);
    for (let y = 0; y < gh; y++)
      for (let x = 0; x < gw; x++) {
        const seen = [];
        for (let j = y * step; j < Math.min(H, (y + 1) * step); j += 3)
          for (let i = x * step; i < Math.min(W, (x + 1) * step); i += 3)
            seen.push(grey[j * W + i]);
        seen.sort((a, b) => a - b);
        paper[y * gw + x] = Math.max(60, seen[Math.floor(seen.length * 0.85)] || 255);
      }
    for (let y = 0; y < H; y++)
      for (let x = 0; x < W; x++) {
        const fx = Math.min(gw - 1, Math.max(0, x / step - 0.5)),
          fy = Math.min(gh - 1, Math.max(0, y / step - 0.5)),
          x0 = fx | 0,
          y0 = fy | 0,
          x1 = Math.min(gw - 1, x0 + 1),
          y1 = Math.min(gh - 1, y0 + 1),
          a = fx - x0,
          b = fy - y0;
        const p =
            (paper[y0 * gw + x0] * (1 - a) + paper[y0 * gw + x1] * a) * (1 - b) +
            (paper[y1 * gw + x0] * (1 - a) + paper[y1 * gw + x1] * a) * b,
          i = y * W + x,
          v = Math.min(255, (grey[i] * 250) / p);
        d[i * 4] = d[i * 4 + 1] = d[i * 4 + 2] = v;
        d[i * 4 + 3] = 255;
      }
    g.putImageData(img, 0, 0);
    return c;
  }
  async function look(canvas, till) {
    const { data } = await (await eyes()).recognize(canvas, {}, { text: false, blocks: true }),
      out = [];
    let n = 0,
      sum = 0;

    for (const b of data.blocks || [])
      for (const p of b.paragraphs) {
        const lines = p.lines
          .map((l) => {
            const w = l.words.filter(
                (x) =>
                  (x.confidence >= 55 ||
                    (till && x.confidence >= 15 && /^\W*\d{1,5}[.,]\d\d\W*$/.test(x.text)) ||
                    (x.confidence >= 20 &&
                      l.confidence >= 60 &&
                      /^[\p{L}'’-]{3,}[.,;:!?)]*$/u.test(x.text)) ||
                    (x.confidence >= 30 && l.confidence >= 45 && /^\p{L}{4,}$/u.test(x.text))) &&
                  /[\p{L}\p{N}£$€]/u.test(x.text)
              ),
              all = l.words.length,
              good = w.reduce((t, x) => t + x.confidence, 0) / (w.length || 1),
              letters = w.map((x) => x.text).join('').length;
            while (
              w.length > 1 &&
              w.at(-1).confidence < 60 &&
              (/[.!?,]$/.test(w.at(-2).text) || w.at(-2).confidence < 60)
            )
              w.pop();
            if (
              !w.length ||
              (w.length < all * 0.5 && !(till && PRICED.test(w.map((x) => x.text).join(' ')))) ||
              (letters < 6 && good < 80)
            )
              return '';
            w.forEach((x) => {
              n++;
              sum += x.confidence;
            });
            return w.map((x) => x.text).join(' ');
          })
          .filter(Boolean);
        if (lines.length) out.push(lines.join('\n'));
      }
    return {
      text: out.join('\n\n').replace(/[|¦]/g, 'I').trim(),
      sure: n < 3 ? 0 : (sum / n) * Math.min(1, n / 8),
    };
  }

  const TILL =
      /\b(?:sub ?-?total|total|summe|change|r[uü]ckgeld|cash|cashier|visa|debit|qty|gst|vat|mwst|tax|receipt)\b/gi,
    PRICED = /\d[.,]\s?\d\d\b/,
    SUM = /\b(?:total|summe|amount|balance)\b/i;
  const prices = (t) =>
    t
      .split('\n')
      .reduce((n, l) => n + (PRICED.test(l) && /[a-z]{2}/i.test(l) ? (SUM.test(l) ? 4 : 1) : 0), 0);
  async function till(canvas, first) {
    if (new Set((first.text.match(TILL) || []).map((x) => x.toLowerCase())).size < 2) return first;
    const w = await eyes();
    let best = first;
    try {
      for (const mode of ['6', '3', '4']) {
        await w.setParameters({ tessedit_pageseg_mode: mode });
        const r = await look(canvas, true);
        if (prices(r.text) > prices(best.text))
          best = { ...r, sure: Math.max(r.sure, first.sure - 10) };
      }
    } finally {
      await w.setParameters({ tessedit_pageseg_mode: '6' });
    }
    return best;
  }
  async function photo(file) {
    let b;
    try {
      b = await createImageBitmap(file);
    } catch {
      throw Error(
        /hei[cf]/i.test(file.type + file.name)
          ? 'This browser can’t open iPhone photos in that format. Take a screenshot of the photo and use that.'
          : 'That picture couldn’t be opened.'
      );
    }
    const turned = (turn) => {
      if (!turn) return b;
      const c = document.createElement('canvas'),
        side = turn !== 180;
      c.width = side ? b.height : b.width;
      c.height = side ? b.width : b.height;
      const g = c.getContext('2d');
      g.translate(c.width / 2, c.height / 2);
      g.rotate((turn * Math.PI) / 180);
      g.drawImage(b, -b.width / 2, -b.height / 2);
      return c;
    };

    let best = { sure: -1, turn: 0 };
    const say = telling;
    for (const turn of [0, 90, 270, 180]) {
      telling = (p) => say(0.05 + p * 0.1);
      const c = turned(turn),
        glance = await look(clean(c, c.width, c.height, 1200));
      if (glance.sure > best.sure) best = { sure: glance.sure, turn };
      if (best.sure > 68) break;
    }
    telling = say;
    const c = turned(best.turn),
      k = clean(c, c.width, c.height),
      r = await till(k, await look(k));
    return { ...r, seen: true };
  }
  async function pdf(file, most) {
    const lib = await import('/readers/pdf.min.mjs');
    lib.GlobalWorkerOptions.workerSrc = '/readers/pdf.worker.min.mjs';
    let doc;
    try {
      doc = await lib.getDocument({ data: await file.arrayBuffer(), isEvalSupported: false })
        .promise;
    } catch (e) {
      throw Error(
        e.name === 'PasswordException'
          ? 'That PDF is locked with a password. Open it, then copy the words and paste them in.'
          : 'That PDF couldn’t be opened.'
      );
    }
    const pages = Math.min(doc.numPages, most),
      out = [];
    let seen = false,
      sure = 100;
    for (let n = 1; n <= pages; n++) {
      const page = await doc.getPage(n),
        t = (await page.getTextContent()).items;
      let text = '',
        y = null;
      for (const i of t) {
        const at = i.transform ? i.transform[5] : y;
        if (
          y !== null &&
          Math.abs(at - y) > (i.height || 10) * 1.9 &&
          text &&
          !text.endsWith('\n\n')
        )
          text += text.endsWith('\n') ? '\n' : '\n\n';
        text += i.str + (i.hasEOL ? '\n' : '');
        y = at;
      }
      if (text.replace(/\s/g, '').length < 25 && n <= 4) {
        const v = page.getViewport({ scale: 2.2 }),
          c = document.createElement('canvas');
        c.width = v.width;
        c.height = v.height;
        await page.render({ canvasContext: c.getContext('2d'), canvas: c, viewport: v }).promise;
        const r = await look(clean(c, c.width, c.height));
        text = r.text;
        sure = Math.min(sure, r.sure);
        seen = true;
      }
      out.push(text.trim());
      telling(n / pages);
    }
    return { text: out.filter(Boolean).join('\n\n'), sure, seen, more: doc.numPages > pages };
  }
  return {
    can: (f) =>
      /^image\//.test(f.type) ||
      /\.(jpe?g|png|webp|gif|bmp|hei[cf])$/i.test(f.name) ||
      f.type === 'application/pdf' ||
      /\.pdf$/i.test(f.name),
    async read(file, tell, most = 12) {
      telling = tell || (() => {});
      telling(0.02);
      const r = /pdf$/i.test(file.type || file.name) ? await pdf(file, most) : await photo(file);
      if (r.text.replace(/[^a-z0-9]/gi, '').length < 12 || r.sure < 40)
        throw Object.assign(
          Error(
            'I couldn’t make out the words. Try again closer up, in good light, with the page flat.'
          ),
          { unread: true }
        );
      return r;
    },
  };
})();
