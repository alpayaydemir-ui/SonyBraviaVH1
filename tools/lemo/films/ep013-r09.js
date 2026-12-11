// ep013-r09 "The black lava that turns white" — Lemo 21 Chinese Ink Wash (clip mode: footage only;
// the Shorts pipeline adds headline, captions, watermark and end card).
// Xieyi ink on rice paper: blank paper is space, a few strokes are a mountain; ink only, cool grey
// to warm black (far = pale and soft, near = dark and dry); strokes are painted in order with
// flying-white gaps seeded by index (stable on twos); one vermilion seal. The story is told in ink
// tone itself: Lengai's carbonatite flows come out black and fade to white over months.
(() => {
  const { W, H, TAU, clamp, lerp, seg, eo, eio } = L;
  const PAPER = '#EFE9DC', VERM = '#B02E22';
  let paper, S;
  const ink = (v, a = 1) => { if (v < 0) return `rgba(248,245,236,${a})`; const c = Math.round(lerp(150, 22, v)), w = Math.round(lerp(158, 18, v)); return `rgba(${c},${c - 2},${w - 6},${a})`; };

  function makePaper() {
    paper = L.canvas(W, H); const x = paper.getContext('2d'), r = L.rng(8);
    x.fillStyle = PAPER; x.fillRect(0, 0, W, H);
    for (let i = 0; i < 2500; i++) { x.strokeStyle = `rgba(120,100,70,${.02 + r() * .04})`; x.lineWidth = .7; x.beginPath(); const a = r() * W, b = r() * H, l = 6 + r() * 30, an = r() * TAU; x.moveTo(a, b); x.quadraticCurveTo(a + Math.cos(an + .5) * l * .5, b + Math.sin(an + .5) * l * .5, a + Math.cos(an) * l, b + Math.sin(an) * l); x.stroke(); }
  }
  // one stroke: a pressure ribbon plus dry-brush bristle tracks; gaps along normalized arc length
  function stroke(g, pts, w, v, p, seed, a = 1, dry = .5) {
    if (p <= 0) return; const r = L.rng(seed), n = 30, P = [];
    for (let i = 0; i <= n; i++) { const f = i / n * (pts.length - 1), k = Math.min(pts.length - 2, Math.floor(f)), u = f - k; P.push([lerp(pts[k][0], pts[k + 1][0], u), lerp(pts[k][1], pts[k + 1][1], u)]); }
    const m = Math.max(2, Math.ceil((n + 1) * clamp(p))), Q = P.slice(0, m), L1 = [], L2 = [];
    Q.forEach((q, i) => { const b = Q[Math.min(Q.length - 1, i + 1)], c = Q[Math.max(0, i - 1)], dx = b[0] - c[0], dy = b[1] - c[1], d = Math.hypot(dx, dy) || 1; const ww = w * (.25 + .75 * Math.sin(Math.min(1, (i + 1) / (n + 1)) * Math.PI) ** .5) * (1 - dry * .5 * (i / n)); L1.push([q[0] - dy / d * ww / 2, q[1] + dx / d * ww / 2]); L2.push([q[0] + dy / d * ww / 2, q[1] - dx / d * ww / 2]); });
    g.fillStyle = ink(v, a * (1 - dry * .55)); g.beginPath(); [...L1, ...L2.reverse()].forEach(([x, y], i) => i ? g.lineTo(x, y) : g.moveTo(x, y)); g.closePath(); g.fill();
    g.strokeStyle = ink(v, a * .9); const nb = 6;
    for (let k = 0; k < nb; k++) {
      const o = (r() - .5) * w * .85, gap0 = .45 + r() * .4; g.lineWidth = Math.max(1, w * (.04 + r() * .06)); g.beginPath(); let on = false;
      Q.forEach((q, i) => { const f = i / n; if (f > gap0 && r() < dry * .9) { on = false; return; } const b = Q[Math.min(Q.length - 1, i + 1)], c = Q[Math.max(0, i - 1)], dx = b[0] - c[0], dy = b[1] - c[1], d = Math.hypot(dx, dy) || 1; const x = q[0] - dy / d * o, y = q[1] + dx / d * o; on ? g.lineTo(x, y) : g.moveTo(x, y); on = true; });
      g.stroke();
    }
  }
  // a mountain painted as a few strokes: ridge lines from the peak down, then texture strokes (cun)
  function mountain(g, cx, base, hw, h, v, p, seed, soft = 0) {
    if (p <= 0) return; if (soft) g.filter = `blur(${soft}px)`;
    const r = L.rng(seed), pk = [cx, base - h];
    stroke(g, [pk, [cx - hw * .35, base - h * .55], [cx - hw * .7, base - h * .18], [cx - hw, base]], 48, v, seg(p, 0, .35), seed, 1, .35);
    stroke(g, [pk, [cx + hw * .3, base - h * .6], [cx + hw * .65, base - h * .2], [cx + hw, base]], 40, v, seg(p, .15, .5), seed + 1, 1, .45);
    for (let i = 0; i < 9; i++) { const u = (r() - .5) * 1.4, y0 = base - h * (.1 + r() * .7), x0 = cx + u * hw * (1 - (base - y0) / h); stroke(g, [[x0, y0], [x0 + (r() - .5) * 40, y0 + 60 + r() * 80]], 22 + r() * 22, v * .8, seg(p, .45 + i * .05, .65 + i * .05), seed + 10 + i, .7, .7); }
    g.filter = 'none';
  }
  function flows(g, cx, top, v, a, p, seed, n = 6, len = 520) { // runny lava: thin flowing strokes down the cone
    const r = L.rng(seed);
    for (let i = 0; i < n; i++) { const dx = (i - (n - 1) / 2) * 36, x0 = cx + dx * .3, pts = [[x0, top]]; for (let k = 1; k <= 6; k++) pts.push([x0 + dx * k * .5 + Math.sin(k + i) * 10, top + k * len / 6 * (.8 + r() * .3)]); stroke(g, pts, 12 + r() * 6, v, seg(p, i * .06, i * .06 + .6), seed + i, a, .15); }
  }
  function seal(g, s, x, y, p) { // vermilion seal: carved Latin letters in a square
    if (p <= 0) return; g.save(); g.translate(x, y); g.rotate(-.03); g.globalAlpha = clamp(p * 3) * .9; g.fillStyle = VERM; g.fillRect(-56, -56, 112, 112);
    g.fillStyle = PAPER; L.font(g, 19, 'Fell'); g.textAlign = 'center'; g.textBaseline = 'middle'; s.split(' ').forEach((w, i, a) => g.fillText(w, 0, (i - (a.length - 1) / 2) * 24)); g.restore();
  }
  function note(g, s, x, y, size, p, v = 1) { // small brush-ink text, written on
    if (p <= 0) return; L.font(g, size, 'Fell'); g.textAlign = 'left'; g.textBaseline = 'alphabetic'; const w = g.measureText(s).width;
    g.save(); g.beginPath(); g.rect(x - 4, y - size, (w + 8) * clamp(p), size * 1.4); g.clip(); g.fillStyle = ink(v, .9); g.fillText(s, x, y); g.restore();
  }
  function mist(g, y0, a) { const gr = g.createLinearGradient(0, y0 - 140, 0, y0 + 140); gr.addColorStop(0, 'rgba(239,233,220,0)'); gr.addColorStop(.5, `rgba(239,233,220,${a})`); gr.addColorStop(1, 'rgba(239,233,220,0)'); g.fillStyle = gr; g.fillRect(0, y0 - 140, W, 280); }

  L.film({
    fonts: [['Fell', 'fell.ttf']],
    setup() {
      makePaper();
      const sg = L.D.segments, T = p => L.T(p, sg.item[0] - .1);
      S = { T: { most: T('Most lava'), kil: T('Lava from'), tz: T('But in'), only: T("It's the only"), carb: T('carbonatite'), cool: T("And it's"), num: T('500'), black: T('Even stranger'), months: T('Then, over'), fades: T('A black'), cta: sg.cta[0] } };
    },
    draw(g, t) {
      const T = S.T; g.drawImage(paper, 0, 0);
      if (t < T.most) {
        mountain(g, 540, 1180, 380, 560, .9, seg(t, .1, 2), 1);
        flows(g, 540, 640, 1, 1, seg(t, 1.8, 3.6), 30, 3, 420);
      } else if (t < T.tz) {
        // a broad, low shield volcano (Kilauea): far and pale; its lava runs in dark ribbons
        mountain(g, 520, 1120, 460, 230, .45, seg(t, T.most, T.most + 1.6), 4, 1.2);
        flows(g, 520, 900, .95, 1, seg(t, T.kil, T.kil + 2), 40, 5, 260);
        note(g, 'Kīlauea, Hawaiʻi', 120, 640, 48, seg(t, T.kil, T.kil + 1));
        note(g, '≈ 1,160 °C', 120, 720, 76, seg(t, T.kil + 1.8, T.kil + 2.8), 1);
      } else if (t < T.cool) {
        // Ol Doinyo Lengai: a steep cone, near and dark; mist at its foot; the carbonatite runs thin
        mountain(g, 980, 1080, 380, 300, .3, seg(t, T.tz, T.tz + 1.2), 7, 2);
        mountain(g, 500, 1220, 360, 640, .95, seg(t, T.tz + .3, T.tz + 2.2), 9);
        mist(g, 1150, .9);
        note(g, 'Ol Doinyo Lengai', 110, 420, 54, seg(t, T.tz + 1.5, T.tz + 2.5)); note(g, 'Tanzania', 112, 480, 40, seg(t, T.tz + 2, T.tz + 2.8), .7);
        if (t > T.only) flows(g, 500, 600, 1, 1, seg(t, T.carb - .4, T.carb + 2.4), 50, 7, 520);
        note(g, 'carbonatite', 600, 700, 46, seg(t, T.carb, T.carb + 1), .9);
        seal(g, 'OL DOINYO LENGAI', 860, 540, seg(t, T.tz + 2.4, T.tz + 2.8));
      } else if (t < T.black) {
        // two strokes as amounts: 1,160 °C vs 500–600 °C (heights to scale)
        const base = 1200, k = .55;
        stroke(g, [[330, base], [334, base - 1160 * k]], 70, .9, seg(t, T.cool, T.cool + .8), 61, 1, .3);
        stroke(g, [[700, base], [703, base - 600 * k]], 70, .5, seg(t, T.num - .4, T.num + .4), 62, 1, .3);
        stroke(g, [[700, base - 500 * k], [703, base - 600 * k]], 70, .2, seg(t, T.num, T.num + .6), 63, .5, .6);
        note(g, '1,160 °C', 270, base - 1160 * k - 30, 50, seg(t, T.cool + .6, T.cool + 1.4));
        note(g, '500–600 °C', 610, base - 600 * k - 30, 50, seg(t, T.num + .3, T.num + 1.2));
        note(g, 'the coolest lava on Earth', 270, base + 70, 42, seg(t, T.num + 1, T.num + 2.2), .8);
      } else {
        // it comes out black, then over months fades to white: the same flows, ink lifting out
        const fade = eio(seg(t, T.months, T.fades + .8));
        g.filter = 'blur(6px)'; g.fillStyle = ink(.35, .55); g.beginPath(); g.moveTo(500, 590); g.lineTo(150, 1220); g.lineTo(850, 1220); g.closePath(); g.fill(); g.filter = 'none';
        mountain(g, 500, 1220, 360, 640, .95, 1, 9);
        flows(g, 500, 600, 1, 1 - fade, seg(t, T.black, T.black + 1.6), 50, 7, 520);
        if (fade > 0) flows(g, 500, 600, -1, fade, 1, 50, 7, 520);
        note(g, 'black at first', 120, 420, 50, seg(t, T.black + .6, T.black + 1.6));
        note(g, '… white within months', 120, 490, 50, seg(t, T.months + .5, T.months + 1.8), .7);
        seal(g, 'OL DOINYO LENGAI', 860, 540, 1);
        if (t > T.cta) { g.globalAlpha = eio(seg(t, T.cta + 2, T.cta + 5)) * .8; g.fillStyle = PAPER; g.fillRect(0, 0, W, H); g.globalAlpha = 1; }
      }
    },
  });
})();
