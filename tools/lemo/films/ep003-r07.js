// ep003-r07 "The barreleye fish has a see-through head" — Lemo 91 Security X-ray (clip mode: footage
// only; the Shorts pipeline adds headline, captions, watermark and end card).
// Seen through a screening console: a specimen tray rides the belt through a line scanner and appears
// only as its dual-energy image (organic orange; bone, a calcium mineral, reads green as "mixed");
// thin walls glow at their edges; overlaps add. Plain console chrome (lane, belt, clock, counter,
// legend); operator boxes, labels and one verdict stamp.
(() => {
  const { W, H, TAU, clamp, lerp, seg, eo, eio } = L;
  const BELT = '#080F1A', CONSOLE = '#050A12', ORG = [255, 133, 26], MIX = [115, 235, 51], AMB = 'rgb(255,178,58)', CLR = 'rgb(96,232,140)', PALE = '#9CC3E6', TXT = '#E8EEF4', DIM = '#7C8DA3';
  const VX0 = 40, VY0 = 360, VX1 = 940, VY1 = 1220, SCAN = 900;
  let S;
  const rgba = (c, a) => `rgba(${c[0]},${c[1]},${c[2]},${a})`;

  function matter(g, build, c, thick = 1, edge = 1) { // fill by path length, edges glow
    build(); g.fillStyle = rgba(c, .16 * thick); g.fill();
    if (edge) { g.strokeStyle = rgba(c, .85 * edge); g.lineWidth = 3; g.stroke(); }
  }
  // the barreleye, facing right; o: {eye: angle (-PI/2 up .. 0 forward), broken}
  function fish(g, o) {
    g.globalCompositeOperation = 'lighter';
    // body: a long barrel, tail fin, fins (soft tissue, organic)
    matter(g, () => { g.beginPath(); g.moveTo(300, -20); g.bezierCurveTo(300, -90, 150, -100, 0, -92); g.bezierCurveTo(-180, -84, -300, -60, -360, -20); g.lineTo(-360, 20); g.bezierCurveTo(-300, 60, -180, 92, 0, 96); g.bezierCurveTo(160, 100, 300, 70, 300, -20); g.closePath(); }, ORG, 2.2);
    matter(g, () => { g.beginPath(); g.moveTo(-350, 0); g.lineTo(-470, -90); g.quadraticCurveTo(-440, 0, -470, 90); g.closePath(); }, ORG, 1.2);
    matter(g, () => { g.beginPath(); g.moveTo(-60, 90); g.quadraticCurveTo(-20, 170, 60, 160); g.quadraticCurveTo(40, 120, 40, 92); g.closePath(); }, ORG, .9);
    matter(g, () => { g.beginPath(); g.moveTo(-120, -86); g.quadraticCurveTo(-90, -150, -20, -150); g.quadraticCurveTo(-30, -110, -20, -92); g.closePath(); }, ORG, .9);
    // inner organs a little denser
    matter(g, () => { g.beginPath(); g.ellipse(-20, 20, 120, 50, 0, 0, TAU); }, ORG, 1.4, .35);
    // skeleton: bone mineral reads as "mixed" (green)
    g.strokeStyle = rgba(MIX, .9); g.lineWidth = 6; g.beginPath(); g.moveTo(-350, 0); g.quadraticCurveTo(-50, -10, 170, -10); g.stroke();
    g.lineWidth = 3; for (let x = -320; x < 140; x += 26) { g.beginPath(); g.moveTo(x, -6); g.lineTo(x - 14, -60); g.moveTo(x, 4); g.lineTo(x - 14, 60); g.stroke(); }
    matter(g, () => { g.beginPath(); g.moveTo(150, -40); g.quadraticCurveTo(260, -60, 300, -10); g.quadraticCurveTo(250, 40, 150, 40); g.closePath(); }, MIX, .8, .7);
    // the shield: a clear, fluid-filled dome over the head; thin walls glow, the fluid is faint
    if (!o.broken) matter(g, () => { g.beginPath(); g.moveTo(100, -88); g.bezierCurveTo(110, -260, 300, -250, 296, -40); g.closePath(); }, ORG, .45, .7);
    else { g.strokeStyle = rgba(ORG, .6); g.lineWidth = 3; for (const [a, b, c, d] of [[100, -88, 130, -170], [160, -210, 210, -230], [250, -200, 290, -130]]) { g.beginPath(); g.moveTo(a, b); g.lineTo(c, d); g.stroke(); } }
    // the tubular eye (both eyes overlap in side view) pivoting at its base; the lens on top
    const a = o.eye ?? -Math.PI / 2, bx = 200, by = -70, L1 = 110, ex = bx + Math.cos(a) * L1, ey = by + Math.sin(a) * L1;
    g.save(); g.translate(bx, by); g.rotate(a + Math.PI / 2);
    matter(g, () => { g.beginPath(); g.roundRect(-22, -L1, 44, L1 + 10, 14); }, ORG, 2.8, .9);
    g.restore();
    matter(g, () => { g.beginPath(); g.arc(ex, ey, 22, 0, TAU); }, ORG, 3.4, 1);
    // nostrils at the snout (the "eyes" people think they see)
    matter(g, () => { g.beginPath(); g.arc(272, -36, 11, 0, TAU); }, ORG, 2.4, .6);
    g.globalCompositeOperation = 'source-over';
    return [ex, ey];
  }
  function chrome(g, t) {
    g.fillStyle = CONSOLE; g.fillRect(0, 280, W, 1020);
    g.fillStyle = BELT; g.fillRect(VX0, VY0, VX1 - VX0, VY1 - VY0);
    g.strokeStyle = '#1C2A3C'; g.lineWidth = 2; g.strokeRect(VX0, VY0, VX1 - VX0, VY1 - VY0);
    L.font(g, 22, 'Mono', '500'); g.fillStyle = DIM; g.textAlign = 'left'; g.textBaseline = 'middle';
    const clock = 3 * 3600 + 12 * 60 + 40 + Math.floor(t);
    g.fillText(`LANE 3   BELT ${S.belt > .01 ? '0.20' : '0.00'} m/s   TRAY ${String(S.count).padStart(4, '0')}`, VX0, 322);
    L.font(g, 34, 'Mono', '500'); g.fillStyle = TXT; g.textAlign = 'right';
    g.fillText(`${String(Math.floor(clock / 3600)).padStart(2, '0')}:${String(Math.floor(clock / 60) % 60).padStart(2, '0')}:${String(clock % 60).padStart(2, '0')}`, VX1, 322);
    // legend
    const lg = [['ORGANIC', ORG], ['MIXED', MIX], ['METAL', [46, 122, 255]]]; L.font(g, 20, 'Mono', '500'); g.textAlign = 'left';
    lg.forEach(([n, c], i) => { g.fillStyle = rgba(c, 1); g.fillRect(VX0 + i * 220, 1250, 24, 24); g.fillStyle = DIM; g.fillText(n, VX0 + 34 + i * 220, 1263); });
    g.fillStyle = PALE; g.textAlign = 'right'; g.fillText(S.belt > .01 ? 'SCANNING' : 'HOLD', VX1, 1263);
  }
  function opLabel(g, title, sub, ax, ay, lx, ly, p, col = TXT) {
    if (p <= 0) return; const e = eo(clamp(p * 3));
    g.strokeStyle = col; g.lineWidth = 2; g.beginPath(); g.moveTo(ax, ay); g.lineTo(lerp(ax, lx, e), lerp(ay, ly, e)); g.stroke();
    g.fillStyle = col; g.beginPath(); g.arc(ax, ay, 5, 0, TAU); g.fill();
    if (p < .3) return;
    L.font(g, 40, 'Sans', '800'); const w = Math.max(g.measureText(title).width, (L.font(g, 20, 'Mono', '500'), g.measureText(sub).width)) + 36;
    const x0 = lx > 520 ? lx - w : lx; g.fillStyle = 'rgba(5,10,18,.85)'; g.fillRect(x0, ly - 40, w, 96); g.fillStyle = col; g.fillRect(x0, ly - 40, 4, 96);
    L.font(g, 40, 'Sans', '800'); g.fillStyle = col; g.textAlign = 'left'; g.fillText(title, x0 + 18, ly - 4); L.font(g, 20, 'Mono', '500'); g.fillStyle = DIM; g.fillText(sub, x0 + 18, ly + 34);
  }
  function opBox(g, x0, y0, x1, y1, p, col = AMB, tag = 'REVIEW') { // dragged open from a corner
    if (p <= 0) return; const e = eo(clamp(p * 3.5)); g.strokeStyle = col; g.lineWidth = 3; g.setLineDash([14, 8]); g.strokeRect(x0, y0, (x1 - x0) * e, (y1 - y0) * e); g.setLineDash([]);
    if (e > .95) { L.font(g, 20, 'Mono', '600'); g.fillStyle = col; g.fillRect(x0, y0 - 30, 110, 30); g.fillStyle = BELT; g.textAlign = 'left'; g.fillText(tag, x0 + 8, y0 - 14); }
  }
  function stamp(g, word, sub, x, y, p, col) {
    if (p <= 0) return; const k = L.back(clamp(p * 2.5), 2); g.save(); g.translate(x, y); g.rotate(-.08); g.scale(1.5 - .5 * k, 1.5 - .5 * k); g.globalAlpha = clamp(p * 4);
    g.strokeStyle = col; g.lineWidth = 6; g.strokeRect(-190, -60, 380, 120); g.beginPath(); g.moveTo(-160, 0); g.lineTo(-135, 26); g.lineTo(-95, -26); g.stroke();
    L.font(g, 52, 'Sans', '800'); g.fillStyle = col; g.textAlign = 'left'; g.textBaseline = 'middle'; g.fillText(word, -75, -8); L.font(g, 18, 'Mono', '500'); g.fillText(sub, -75, 34); g.restore();
  }

  L.film({
    fonts: [['Sans', 'inter.ttf', { weight: '100 900' }], ['Mono', 'plexmono.ttf']],
    setup() {
      const sg = L.D.segments, T = p => L.T(p, sg.item[0] - .1);
      S = { count: 1287, belt: 0, T: { meet: T('Meet'), top: T('The top'), inside: T('Inside'), tubes: T('two tubes'), sci: T('Scientists'), fragile: T('but the fragile'), y09: T('In 2009'), rot: T('rotate'), up: T('They point'), swing: T('then swing'), cta: sg.cta[0] } };
    },
    draw(g, t) {
      const T = S.T; g.fillStyle = CONSOLE; g.fillRect(0, 0, W, H);
      // tray 1 (intact fish) arrives and stops; at "Scientists" it leaves and a netted specimen passes; at 2009 tray 1 is back (rescan)
      let off, broken = false;
      const arrive = (t0, d = 1.6) => { const k = seg(t, t0, t0 + d); return lerp(1500, 0, 1 - Math.pow(1 - k, 2.4)); };
      if (t < T.sci) off = Math.min(arrive(.2, 3.2), 0 + 0), off = arrive(.2, 3.2);
      else if (t < T.y09) { const k = seg(t, T.sci, T.sci + 2); off = k < 1 ? lerp(0, -1500, eio(k)) : 0; if (k >= 1) { broken = true; off = arrive(T.sci + 2, 1.6); } }
      else off = arrive(T.y09, 1.4);
      if (t > T.cta) off = lerp(0, -1500, eio(seg(t, T.cta + .5, T.cta + 3)));
      S.belt = Math.abs(off) > 1 && Math.abs(off) < 1499 ? 1 : 0; S.count = 1287 + (t > T.sci + 2 ? 1 : 0) + (t > T.y09 ? 1 : 0);
      chrome(g, t);
      // zoom on the head while the dome is discussed and when the eyes move
      const zin = seg(t, T.inside - .3, T.inside + .6) * (1 - seg(t, T.sci - .4, T.sci)) + seg(t, T.rot - .6, T.rot + .3) * (1 - seg(t, T.cta, T.cta + .6));
      const z = lerp(.95, 1.9, eio(zin)), fx = lerp(440, 180, eio(zin)), fy = lerp(830, 1010, eio(zin));
      g.save(); g.beginPath(); g.rect(VX0, VY0, Math.min(VX1, SCAN) - VX0, VY1 - VY0); g.clip();
      g.translate(fx + off * z, fy); g.scale(z, z);
      // eye: up while hunting; swings forward on "then swing"; rotates once on "rotate"
      let eye = -Math.PI / 2; if (t > T.rot && t < T.up) eye = -Math.PI / 2 + .9 * Math.sin(seg(t, T.rot, T.up) * Math.PI * 2) * .5 + .45 * Math.sin(seg(t, T.rot, T.up) * Math.PI);
      if (t > T.swing) eye = lerp(-Math.PI / 2, -.12, eio(seg(t, T.swing, T.swing + 1)));
      const [ex, ey] = fish(g, { eye, broken });
      // food drifting above (a small jelly, organic, faint), and the eye's line of sight
      if (t > T.up && t < T.cta) {
        const fk = seg(t, T.up, T.swing + 1.2), jx = lerp(230, 420, fk), jy = lerp(-300, -60, eio(seg(t, T.swing - .2, T.swing + 1.4)));
        g.globalCompositeOperation = 'lighter'; matter(g, () => { g.beginPath(); g.ellipse(jx, jy, 34, 20, 0, Math.PI, 0); g.closePath(); }, ORG, 1, .8);
        g.strokeStyle = rgba(ORG, .5); g.lineWidth = 2; for (let k = -2; k <= 2; k++) { g.beginPath(); g.moveTo(jx + k * 10, jy); g.quadraticCurveTo(jx + k * 12 + Math.sin(t * 3 + k) * 6, jy + 30, jx + k * 10, jy + 60); g.stroke(); }
        g.globalCompositeOperation = 'source-over'; g.strokeStyle = PALE; g.setLineDash([10, 10]); g.lineWidth = 2 / z; g.beginPath(); g.moveTo(ex, ey); g.lineTo(jx, jy + 10); g.stroke(); g.setLineDash([]);
      }
      g.restore();
      // the scan line (fixed), with a faint curtain glow
      g.fillStyle = 'rgba(156,195,230,.15)'; g.fillRect(SCAN, VY0, 6, VY1 - VY0); g.fillStyle = PALE; g.fillRect(SCAN, VY0, 2, VY1 - VY0);
      // operator layer (screen space)
      const P = (a, b) => seg(t, a, b);
      if (t > T.meet && t < T.top) opLabel(g, 'BARRELEYE', 'Macropinna microstoma', 640, 700, 120, 470, P(T.meet, T.meet + 1));
      if (t > T.top && t < T.inside) opBox(g, 520, 560, 770, 900, P(T.top, T.top + .6), AMB, 'REVIEW');
      if (t > T.inside && t < T.sci) {
        opLabel(g, 'CLEAR SHIELD', 'fluid-filled dome', 500, 620, 120, 450, P(T.inside + .3, T.inside + 1.2));
        opLabel(g, 'TUBULAR EYES', 'green lenses', 560, 790, 120, 1150, P(T.tubes, T.tubes + 1));
      }
      if (t > T.sci + .2 && t < T.y09) {
        L.font(g, 34, 'Mono', '600'); g.fillStyle = TXT; g.textAlign = 'left'; g.fillText('FIRST DESCRIBED 1939', VX0 + 20, VY0 + 40);
        if (broken) opLabel(g, 'SHIELD LOST', 'hauled up in nets', 620, 640, 120, 470, P(T.fragile + .8, T.fragile + 1.6), 'rgb(255,74,64)');
      }
      if (t > T.y09 && t < T.cta) { L.font(g, 34, 'Mono', '600'); g.fillStyle = TXT; g.textAlign = 'left'; g.fillText('2009 · MBARI', VX0 + 20, VY0 + 40); }
      if (t > T.rot && t < T.up) opLabel(g, 'EYES ROTATE', 'inside the dome', 560, 700, 120, 540, P(T.rot, T.rot + .8), PALE);
      if (t > T.swing + 1.2 && t < T.cta) stamp(g, 'CLEARED', 'eyes up · then forward', 300, 480, P(T.swing + 1.2, T.swing + 2), CLR);
    },
  });
})();
