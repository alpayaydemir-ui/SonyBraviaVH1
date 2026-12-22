// Funny American Idioms — the pictures. Sprites are drawn around (0,0), about 400 px big;
// each episode gets big titles per narration segment and a drawing per segment.
// All characters are animals, objects or plain coloured figures (nobody identifiable).
'use strict';
const bob = (f = 3, a = 14, ph = 0) => Math.sin(T * f + ph) * a;
const eye = (x, y, r = 22, lookx = 0) => { E(x, y, r, r, '#ffffff'); E(x + lookx * r * .4, y, r * .5, r * .5, '#1a1420', 0, { noline: true }); };
const smile = (x, y, r, w = 9) => L(Array.from({ length: 9 }, (_, i) => { const a = .35 + i / 8 * 2.44; return [x + Math.cos(a) * r, y + Math.sin(a) * r * .7]; }), w);
const star = (x, y, r, fill, rot = 0) => P(Array.from({ length: 10 }, (_, i) => { const a = i / 10 * TAU - Math.PI / 2 + rot, q = i % 2 ? r * .45 : r; return [x + Math.cos(a) * q, y + Math.sin(a) * q]; }), fill);

// ——— sprites ———
function pig(wings = true) {
  if (wings) for (const s of [-1, 1]) at(s * 100, -110, 1, () => { E(s * 70, -30, 100, 44, '#ffffff', s * -.5); E(s * 60, 16, 76, 34, '#f1f1f8', s * -.2); }, s * Math.sin(T * 11) * .4);
  for (const x of [-105, -45, 45, 105]) R(x - 22, 70, 44, 90, 14, '#f28ca6');
  L([[-190, 0], [-225, -20], [-215, -55], [-245, -55]], 14, '#f28ca6');
  E(0, 0, 195, 130, '#ffa9bd');
  P([[70, -130], [95, -200], [140, -135]], '#f28ca6'); P([[160, -135], [215, -185], [220, -100]], '#f28ca6');
  E(140, -45, 108, 102, '#ffa9bd'); eye(110, -82, 24, 1); eye(182, -82, 24, 1); E(158, -22, 58, 44, '#f28ca6'); E(140, -22, 9, 16, '#8c3550'); E(178, -22, 9, 16, '#8c3550');
}
function cat(pj = true) {
  L([[120, 110], [210, 90], [225, 10 + bob(3, 14)], [190, -30]], 38, '#f29a3f');
  E(0, 80, 135, 140, pj ? '#6f9cff' : '#f29a3f');
  if (pj) { for (let i = 0; i < 9; i++) star(-85 + (i % 3) * 82, 20 + ((i / 3) | 0) * 65, 17, '#fff06a'); L([[0, -40], [0, 200]], 7, '#ffffff'); for (let i = 0; i < 3; i++) E(0, 10 + i * 60, 10, 10, '#ffffff'); }
  for (const s of [-1, 1]) { E(s * 65, 205, 52, 28, '#ffd9a8'); P([[s * 40, -200], [s * 118, -260], [s * 120, -150]], '#f29a3f'); }
  E(0, -110, 128, 108, '#f29a3f'); eye(-48, -125, 27); eye(48, -125, 27); P([[-16, -82], [16, -82], [0, -62]], '#e8607a'); smile(-18, -58, 18, 6); smile(18, -58, 18, 6);
  for (const s of [-1, 1]) for (const dy of [-12, 12]) L([[s * 55, -70 + dy * .5], [s * 160, -78 + dy * 2]], 5);
}
function nightcap(x, y) { P([[x - 90, y], [x + 90, y], [x + 150, y - 90], [x + 40, y - 70]], '#6f9cff'); E(x + 155, y - 90, 24, 24, '#ffffff'); }
function pickleJar(inside = true) {
  R(-190, -200, 380, 440, 90, '#cdeecd'); R(-150, -265, 300, 70, 18, '#e0a22a');
  for (const [x, y, r] of [[-105, 60, -.3], [112, 40, .25], [80, 150, 1.4]]) at(x, y, .55, () => pickle(), r);
  if (inside) { at(0, 70 + bob(2, 10), .95, () => pickle(true)); }
  L([[-150, -130], [-150, 150]], 22, 'rgba(255,255,255,.75)');
}
function pickle(face) {
  E(0, 0, 78, 170, '#6fae3a'); for (let i = 0; i < 10; i++) E(-40 + hash(i) * 80, -130 + i * 28, 9, 9, '#558a27', 0, { noline: true });
  if (face) { eye(-30, -60, 24, bob(2, 1)); eye(30, -60, 24, bob(2, 1)); E(0, 5, 24, 30, '#24361a'); }
}
function frog(open = true) {
  for (const s of [-1, 1]) { E(s * 150, 90, 80, 45, '#47a83f', s * .5); E(s * 75, -95, 60, 60, '#5fc552'); eye(s * 75, -100, 34); }
  E(0, 20, 160, 115, '#5fc552'); E(0, 60, 100, 62, '#c8ef9a');
  if (open) E(0, 5, 72, 14 + Math.abs(Math.sin(T * 9)) * 30, '#7c2440'); else smile(0, -15, 70);
  for (const s of [-1, 1]) E(s * 70, 130, 48, 20, '#47a83f');
}
function elephant() {
  for (const x of [-140, -55, 45, 125]) R(x - 36, 60, 72, 130, 20, '#8e9bb0');
  L([[-200, -40], [-240, 40 + bob(4, 10)]], 14, '#8e9bb0');
  E(-10, -10, 210, 140, '#a9b5c9'); E(170, -70, 118, 108, '#a9b5c9');
  L([[255, -50], [300, 10], [295, 90 + bob(2, 10)], [335, 100 + bob(2, 10)]], 52, '#a9b5c9');
  E(105, -75, 68, 98, '#8e9bb0', .25); eye(205, -95, 22, -1); E(215, -38, 24, 14, '#f0a3b0', 0, { noline: true });
}
function sofa() { R(-300, -110, 600, 190, 50, '#d9534f'); R(-330, -30, 90, 150, 36, '#b93e3a'); R(240, -30, 90, 150, 36, '#b93e3a'); R(-260, 30, 520, 90, 28, '#e86a5f'); for (const x of [-270, 250]) R(x, 115, 26, 40, 6, '#5b3a22'); }
function person(col = '#2bb6a3', mood = 'happy', arms = 0) {
  for (const s of [-1, 1]) R(s * 45 - 22, 110, 44, 130, 18, '#3b3566');
  for (const s of [-1, 1]) L([[s * 70, -20], [s * 135, arms ? -130 + bob(8, 16, s) : 70]], 34, col);
  R(-85, -60, 170, 200, 65, col); E(0, -145, 92, 90, '#ffd95c'); eye(-32, -160, 17); eye(32, -160, 17);
  if (mood === 'o') E(0, -108, 22, 28, '#5a2030'); else if (mood === 'flat') L([[-32, -105], [32, -105]], 9);
  else if (mood === 'mad') { L([[-34, -96], [0, -112], [34, -96]], 9); L([[-58, -198], [-14, -178]], 11); L([[58, -198], [14, -178]], 11); } else smile(0, -122, 40);
}
function bee(knees = true) {
  for (const s of [-1, 1]) at(s * 30, -90, 1, () => E(s * 55, -55, 65, 105, '#e8f7ff', s * .55), s * Math.sin(T * 26) * .2);
  if (knees) for (const s of [-1, 1]) { L([[s * 60, 80], [s * 105, 140], [s * 70, 205]], 20, '#2a2233'); E(s * 105, 140, 24, 24, '#ffb000'); }
  E(0, 10, 150, 110, '#ffd23a'); for (const x of [-60, 20]) P([[x, -88], [x + 42, -92], [x + 42, 112], [x, 108]], '#2a2233');
  E(105, -35, 80, 78, '#ffd23a'); eye(82, -55, 22, 1); eye(140, -55, 22, 1); smile(110, -30, 35);
  for (const s of [-1, 1]) { L([[105 + s * 30, -105], [105 + s * 62, -170]], 9); E(105 + s * 62, -170, 15, 15, '#2a2233'); }
}
function chair(broken = 1) {
  R(-130, -240, 36, 270, 12, '#a8672f'); R(94, -240, 36, 270, 12, '#a8672f'); R(-130, -240, 260, 60, 18, '#c58142'); R(-130, -130, 260, 40, 14, '#c58142');
  R(-165, 0, 330, 55, 18, '#d9954f'); R(-140, 50, 40, 190, 10, '#a8672f');
  if (broken) { P([[100, 50], [142, 50], [146, 105], [124, 88], [108, 120]], '#a8672f'); at(160 + bob(9, 3), 205, 1, () => P([[-20, -55], [-6, -75], [8, -50], [22, -70], [22, 65], [-20, 65]], '#a8672f'), 1.2); star(150, 120, 38 + bob(12, 8), '#ffe14d', T * 2); }
  else R(100, 50, 40, 190, 10, '#a8672f');
  eye(-40, -210, 20); eye(40, -210, 20); E(0, -108, 18, broken ? 20 : 5, '#5a2030');
}
function pie(face = true) {
  P([[-240, 0], [240, 0], [180, 150], [-180, 150]], '#c9d3df'); E(0, 0, 250, 80, '#e9a94a'); E(0, -12, 205, 58, '#f4c56a');
  for (let i = -2; i <= 2; i++) { L([[i * 70 - 60, -40], [i * 70 + 60, 18]], 18, '#d88f35'); L([[i * 70 + 60, -40], [i * 70 - 60, 18]], 18, '#d88f35'); }
  if (face) { eye(-60, 70, 22); eye(60, 70, 22); smile(0, 85, 40); }
  for (let i = -1; i <= 1; i++) L(Array.from({ length: 9 }, (_, j) => [i * 100 + Math.sin(j + T * 4 + i) * 18, -90 - j * 18]), 9, '#ffffff');
}
function cloud(col = '#dfe6f2', face = 'happy') {
  for (const [x, y, r] of [[-120, 20, 85], [0, -30, 130], [130, 20, 90]]) E(x, y, r, r, col);
  R(-190, 20, 390, 85, 42, col, { noline: false });
  eye(-45, 10, 22); eye(45, 10, 22); if (face === 'happy') smile(0, 30, 38); else if (face === 'sad') L([[-35, 66], [0, 46], [35, 66]], 9); else E(0, 56, 22, 26, '#3a2a48');
}
function bolt() { P([[10, -130], [-70, 20], [-10, 15], [-40, 140], [80, -30], [15, -25], [60, -130]], '#ffd21f'); }
function moon(col = '#4f86ff', face = true) { E(0, 0, 210, 210, col); for (const [x, y, r] of [[-90, -100, 38], [110, 40, 50], [-60, 110, 30]]) E(x, y, r, r, 'rgba(0,0,40,.18)', 0, { noline: true }); if (face) { eye(-60, -20, 30, bob(2, 1)); eye(60, -20, 30, bob(2, 1)); smile(0, 30, 65); } }
function fish(col = '#e4573d', shades = true) {
  P([[140, 0], [270, -100 + bob(7, 16)], [235, 0], [270, 100 + bob(7, 16)]], col); E(0, 0, 200, 105, col); E(30, 45, 110, 45, '#f59a7a', 0, { noline: true });
  P([[-20, -100], [80, -150], [90, -90]], col);
  if (shades) { R(-160, -55, 80, 46, 16, '#141018'); R(-66, -55, 80, 46, 16, '#141018'); L([[-80, -40], [-66, -40]], 9); } else eye(-110, -30, 26, -1);
  smile(-135, 15, 32);
}
function goose() {
  for (const s of [-1, 1]) L([[s * 40, 90], [s * 40 + bob(12, 40, s), 190], [s * 40 + bob(12, 40, s) - 40, 200]], 18, '#f39b1f');
  E(30, 30, 165, 100, '#ffffff'); P([[150, -20], [265, -60], [180, 60]], '#ffffff'); E(50, 20 + bob(14, 12), 95, 50, '#dbe2ec', -.2);
  L([[-90, 0], [-130, -90], [-120, -170]], 66, '#ffffff'); E(-128, -185, 62, 56, '#ffffff'); P([[-180, -200], [-265, -175], [-180, -160]], '#f39b1f'); eye(-138, -198, 17, -1);
}
function loaf(face) { E(0, 0, 90, 55, '#d8943f'); for (const x of [-35, 5, 45]) L([[x - 14, -38], [x + 8, -8]], 9, '#f3c67f'); if (face) { eye(-28, 10, 13); eye(28, 10, 13); smile(0, 20, 18, 6); } }
function dog(asleep = true) {
  L([[150, 30], [235, asleep ? 60 : bob(14, 60) - 40]], 30, '#b8773c'); E(30, 40, 170, 100, '#d9974f'); E(-120, 40, 100, 92, '#d9974f');
  E(-200, 5, 34, 74, '#8d5526', .45); E(-52, -5, 34, 74, '#8d5526', -.45);
  if (asleep) { for (const x of [-155, -90]) smile(x, 14, 22, 8); } else { eye(-155, 15, 30); eye(-90, 15, 30); }
  E(-122, 68, 34, 24, '#2b1a12'); E(-20, 130, 75, 28, '#d9974f'); E(130, 130, 65, 28, '#d9974f');
}
function zzz(x, y) { for (let i = 0; i < 3; i++) { const k = (T * .5 + i / 3) % 1; g.save(); g.globalAlpha = 1 - k; TX('Z', x + k * 90, y - k * 170, 50 + k * 50, LOOK.text); g.restore(); } }
function wheel(x, y, r) { E(x, y, r, r, '#f6c445'); for (let i = 0; i < 4; i++) L([[x + Math.cos(T * 3 + i * .79) * r * .85, y + Math.sin(T * 3 + i * .79) * r * .85], [x - Math.cos(T * 3 + i * .79) * r * .85, y - Math.sin(T * 3 + i * .79) * r * .85]], 9, '#8a3b1f'); E(x, y, 16, 16, '#8a3b1f'); }
function drum() { R(-90, -60, 180, 120, 20, '#e8456b'); E(0, -60, 90, 30, '#fff3d9'); L([[-70, -30], [-30, 40], [10, -30], [50, 40], [80, -20]], 8, '#ffffff'); }
function trumpet() { R(-90, -16, 140, 32, 14, '#f6c445'); P([[40, -16], [130, -70], [130, 70], [40, 16]], '#f6c445'); for (const x of [-40, -10, 20]) R(x, -42, 16, 30, 5, '#d79a1e'); }
function note_(x, y, c) { E(x, y, 24, 18, c, -.4); L([[x + 20, y - 4], [x + 20, y - 90], [x + 55, y - 65]], 10, c); }
function wagon() { R(-300, -60, 600, 170, 30, '#e2402f'); R(-270, -30, 540, 40, 14, '#ffd23a'); wheel(-180, 130, 85); wheel(180, 130, 85); TX('BAND', 0, 68, 62, '#ffffff'); }
function axeHead() { P([[-150, -90], [40, -55], [100, -55], [100, 55], [40, 55], [-150, 90], [-185, 0]], '#aeb8c6'); R(20, -30, 44, 60, 8, '#6b7382'); L([[-160, -60], [-175, 0], [-160, 60]], 10, '#ffffff'); }
function handle() { R(-28, -200, 56, 420, 22, '#c58142'); R(-36, 150, 72, 80, 20, '#a8672f'); }
function clapper(k) { R(-220, -60, 440, 260, 20, '#24202e'); for (let i = 0; i < 3; i++) L([[-180, 30 + i * 55], [180, 30 + i * 55]], 6, '#ffffff');
  at(-220, -70, 1, () => { R(0, -60, 440, 60, 8, '#ffffff'); for (let i = 0; i < 5; i++) P([[20 + i * 90, -60], [65 + i * 90, -60], [35 + i * 90, 0], [-10 + i * 90, 0]], '#24202e'); }, -.45 * (1 - k)); }
function car(col) { R(-190, -30, 380, 100, 40, col); R(-110, -100, 200, 90, 40, col); R(-85, -80, 70, 55, 14, '#bfe8ff'); R(5, -80, 70, 55, 14, '#bfe8ff'); wheel(-110, 75, 48); wheel(110, 75, 48); }
function ticket(label) { g.save(); R(-230, -115, 460, 230, 28, '#ffe58a'); for (const s of [-1, 1]) E(s * 230, 0, 34, 34, LOOK.bg[0], 0, { look: 'pictogram' }); L([[-150, -90], [-150, 90]], 5, '#8a5a12'); TX('RAIN', 40, -40, 80, '#8a3b12'); TX(label || 'CHECK', 40, 50, 80, '#8a3b12'); g.restore(); }
function umbrella() { L([[0, -40], [0, 190], [-20, 215], [-45, 195]], 16, '#5b3a22'); P([[-220, -30], [-160, -140], [0, -190], [160, -140], [220, -30], [110, -55], [0, -30], [-110, -55]], '#e8456b'); }
function rain(x0, x1, y0, y1, n = 26) { for (let i = 0; i < n; i++) { const x = x0 + hash(i) * (x1 - x0), y = y0 + ((hash(i + 40) * (y1 - y0) + T * 520) % (y1 - y0)); L([[x, y], [x - 8, y + 30]], 9, LOOK.name === 'pictogram' ? '#2f6fd1' : '#62b6ff'); } }
function bush() { for (const [x, y, r] of [[-130, 40, 100], [0, -30, 140], [130, 40, 105], [-50, 70, 100], [60, 75, 100]]) E(x + bob(16, 5, x), y, r, r, '#3fa34d'); for (let i = 0; i < 9; i++) E(-160 + hash(i) * 320, -90 + hash(i + 9) * 190, 13, 13, '#e8456b'); }
function bird(col) { E(0, 0, 55, 42, col); E(40, -25, 30, 28, col); P([[66, -30], [96, -18], [66, -12]], '#f39b1f'); eye(48, -32, 9); P([[-10, -5], [-80, -40 + Math.sin(T * 20) * 45], [15, 10]], col); }
function book(label, sub) { R(-260, -180, 520, 360, 24, '#8b3f2b'); R(-235, -160, 225, 320, 10, '#fff6dc'); R(10, -160, 225, 320, 10, '#fff6dc'); TX(label, 122, -40, fit(label, 190, 92, 1).s, '#3a1c10'); TX(sub || '', 122, 60, 40, '#3a1c10'); for (let i = 0; i < 6; i++) L([[-205, -110 + i * 46], [-45, -110 + i * 46]], 9, '#b9a684'); }
function paper(head, label) { R(-240, -220, 480, 440, 14, '#f5efe0'); TX(head, 0, -155, fit(head, 420, 66, 1).s, '#222'); L([[-200, -105], [200, -105]], 8, '#222'); TX(label, 0, -35, fit(label, 420, 90, 1).s, '#c4321f'); for (let i = 0; i < 4; i++) L([[-190, 40 + i * 42], [190, 40 + i * 42]], 9, '#b3ab99'); }
function question(x, y, s = 150) { TX('?', x + bob(3, 8, x), y + bob(4, 12, y), s, LOOK.accent, LOOK.ink); }
function broom(sw) { at(0, 0, 1, () => { R(-12, -220, 24, 300, 10, '#c58142'); P([[-55, 70], [55, 70], [85, 190], [-85, 190]], '#e9c14a'); }, sw); }
const Y = 900;                                    // picture centre
// two speech bubbles trading lines: a appears first, b when the voice reaches `word`
const talk = (i, a, word, b, ya = 640, yb = 640) => { bubble(a, 300, ya, clamp(i.lt * 2), 1, 380); bubble(b, 720, yb + 130, i.said(word), -1, 380); };

const EPISODES = {
  ep150: { title: { hook: 'PIGS CAN FLY?!', meaning: '= NEVER!', origin: 'SINCE 1616', example: 'CLEARED FOR TAKEOFF', cta: 'WHEN PIGS FLY, I WILL...' }, draw: {
    hook: () => { at(CX + bob(1.4, 90), Y + bob(3, 45), 1.35, () => pig()); at(170, 620, .4, () => cloud()); at(860, 1100, .45, () => cloud()); },
    meaning: i => { at(CX, Y + 40, 1.1, () => pig(false)); stamp('NEVER', CX, 650, i.said('never')); },
    origin: i => { at(CX + 280 - (i.lt * 120) % 700, 690 + bob(3, 25), .55, () => pig(), 0); at(CX - 20, 990, 1, () => book('1616', 'proverbs')); stamp('TAIL FIRST!', 700, 1150, i.said('tails')); },
    example: i => { at(230, 960, .9, () => person('#2bb6a3')); at(700, 1010 - i.said('cleared') * 260 + bob(3, 20), .8, () => pig()); bubble('Clean your room?', 300, 620, clamp(i.lt * 2), -.5, 380); bubble('Sure... one day.', 650, 700, i.said('sure'), .2, 340); },
  } },
  ep151: { title: { hook: 'A CAT IN PAJAMAS?!', meaning: 'EXCELLENT!', origin: '1920s SLANG', example: "THE CAT'S PAJAMAS", cta: 'NEW ANIMAL COMPLIMENT?' }, draw: {
    hook: () => { at(CX, Y + 30 + bob(2, 10), 1.45, () => { cat(); nightcap(0, -190); }); star(160, 700, 55, '#ffd23a', T); star(850, 790, 40, '#ffd23a', -T); },
    meaning: i => { at(CX, Y + 80, 1.15, () => cat()); for (let k = 0; k < 6; k++) star(CX + Math.cos(k + T) * 370, Y + Math.sin(k + T) * 300, 48, '#ffd23a', T); stamp('A+', 780, 700, i.said('excellent')); },
    origin: i => { at(CX - 90, 900, 1, () => paper('THE NEWS', '1918')); at(760, 1040, .65, () => cat()); at(200, 620, .5, () => bee(), bob(2, .1)); },
    example: i => { at(300, 1000, 1, () => pie(false)); at(730, 980, .85, () => cat()); zzz(800, 760); bubble("Grandma's cake?\nTHE BEST!", 420, 620, clamp(i.lt * 2), 1); },
  } },
  ep152: { title: { hook: 'STUCK IN A PICKLE JAR!', meaning: 'A TRICKY SPOT', origin: '"IN A PICKLE"', example: 'AWKWARD WAVE', cta: 'YOUR BIGGEST PICKLE?' }, draw: {
    hook: () => { at(CX, Y + 40, 1.3, () => pickleJar()); bubble('HELP!', 800, 620, clamp(T * 2 - .4), -1); },
    meaning: i => { at(CX, Y + 60, 1.1, () => pickleJar()); question(170, 700); question(840, 760); question(830, 1080, 110); },
    origin: i => { at(280, 960, 1.1, () => pickle(true)); at(690, 900, .85, () => book('1610', 'The Tempest')); bubble('pekel = tangy', 480, 640, i.said('tangy'), -.8, 480); },
    example: i => { at(220, 960, .95, () => person('#6f9cff', 'happy', 1)); at(560, 990, .8, () => person('#e8456b', 'flat')); at(830, 960, .9, () => person('#2bb6a3', 'happy', 1)); stamp('NOT YOU', 250, 640, i.said('behind')); at(560, 700, .4, () => pickle(true)); },
  } },
  ep153: { title: { hook: 'A FROG IN YOUR THROAT?!', meaning: 'SCRATCHY VOICE', origin: 'AMERICAN, 1800s', example: 'BIG SPEECH...', cta: 'YOUR BEST RIBBIT?' }, draw: {
    hook: () => { at(CX, Y - 30, 1.5, () => person('#e8894a', 'o')); at(CX, 1030 + bob(6, 10), .62, () => frog()); bubble('RIBBIT!', 790, 640, clamp(T * 2 - .5), -1); },
    meaning: i => { at(CX, Y + 80, 1.2, () => frog()); note_(180, 700 + bob(3, 20), '#ffe27a'); note_(820, 760 + bob(3, 20, 2), '#ffe27a'); bubble('h-hello?', 760, 620, i.said('scratchy'), -1); },
    origin: i => { at(CX - 50, 900, 1.05, () => book('1847', "boys' book")); at(790, 1070, .55, () => frog(false)); stamp('NO REAL FROGS', CX, 1190, i.said('real')); },
    example: i => { R(120, 1040, 330, 180, 24, '#a8672f'); at(285, 910, .85, () => person('#6f9cff', 'o')); at(720, 1000, .7, () => frog()); bubble('RIBBIT!', 640, 640, i.said('ribbit'), -1); bubble('*clap clap*', 760, 780, i.said('bow'), .5); },
  } },
  ep154: { title: { hook: 'THERE IS AN ELEPHANT HERE', meaning: 'THE OBVIOUS PROBLEM', origin: 'AMERICAN, 1950s+', example: 'GREAT TEAMWORK!', cta: 'YOUR ELEPHANT?' }, draw: {
    hook: i => { at(CX, 1030, 1.25, () => sofa()); at(CX - 20, 850 + bob(2, 6), 1.05, () => elephant()); at(150, 1070, .48, () => person('#2bb6a3', 'flat')); bubble('Nice weather.', 260, 640, clamp(T * 2 - .8), -.3); },
    meaning: i => { at(CX, Y + 30, 1.15, () => elephant()); at(160, 1080, .55, () => person('#e8456b', 'flat')); at(880, 1080, .55, () => person('#6f9cff', 'flat')); stamp('IGNORED', CX, 650, i.said('avoids')); },
    origin: i => { at(CX, 880, 1.05, () => paper('SINCE THE', '1950s')); at(180, 1090, .4, () => elephant()); question(850, 700, 200); },
    example: i => { at(170, 1000, .7, () => person('#2bb6a3')); at(420, 1000, .7, () => person('#e8456b')); at(670, 1000, .7, () => person('#6f9cff')); at(880, 1030, .65, () => person('#8b6bd9', 'flat')); zzz(900, 860); bubble('Great teamwork!', 420, 650, i.said('everyone'), 0); },
  } },
  ep155: { title: { hook: 'DO BEES HAVE KNEES?', meaning: 'THE VERY BEST!', origin: 'PURE NONSENSE', example: "THIS PIZZA IS...", cta: 'TACOS OR PIZZA?' }, draw: {
    hook: i => { at(CX, Y - 10 + bob(3, 30), 1.45, () => bee()); question(150, 720); question(860, 1100, 120); },
    meaning: i => { at(CX, Y + 60 + bob(3, 20), 1.1, () => bee()); at(CX, 640, 1, () => star(0, 0, 90, '#ffd23a', T)); stamp('#1', 800, 760, i.said('best')); },
    origin: i => { at(CX, 1000, 1, () => { R(-250, -40, 500, 220, 24, '#c58142'); TX('NOT IN STOCK', 0, 30, 52, '#ffffff', '#3a1c10'); }); at(300, 760, .75, () => person('#2bb6a3', 'o')); bubble('One bee knee, please!', 700, 690, i.said('fetch'), -1); stamp('1920s PRAISE', CX, 1185, i.said('praise')); },
    example: i => { P([[CX - 260, 790], [CX + 190, 850], [CX - 120, 1180]], '#f4c04e'); L([[CX - 260, 790], [CX + 190, 850]], 44, '#c47a2c'); for (const [x, y] of [[-140, 860], [30, 900], [-90, 1000]]) E(CX + x, y, 40, 40, '#d0402f'); at(790, 760 + bob(3, 25), .65, () => bee()); bubble('One slice, please!', 700, 600, i.said('would'), .3); },
  } },
  ep156: { title: { hook: 'SNAP! "BREAK A LEG"?', meaning: '= GOOD LUCK!', origin: 'ON STAGE BY 1948', example: 'SCHOOL PLAY', cta: 'STAGE OR HIDE?' }, draw: {
    hook: i => { at(CX - 40, Y + 30, 1.45, () => chair(1)); bubble('Ouch?!', 810, 650, clamp(T * 2 - .5), -1); },
    meaning: i => { stageCurtain(); at(CX, Y + 80, 1.1, () => person('#8b6bd9', 'happy', 1)); stamp('GOOD LUCK', CX, 650, i.said('luck')); },
    origin: i => { at(CX - 40, 870, 1.05, () => paper('THE GAZETTE', '1948')); stamp('WHY? A MYSTERY', CX, 1170, i.said('mystery')); question(860, 660, 170); },
    example: i => { stageCurtain(); at(280, 980, .9, () => chair(1)); at(720, 960, 1, () => person('#2bb6a3')); bubble('Break a leg!', 690, 620, i.said('school'), .2); bubble('Rude.', 270, 690, i.said('chair'), .5); },
  } },
  ep157: { title: { hook: 'A SLICE OF HUMBLE PIE?', meaning: '"I WAS WRONG"', origin: 'PROBABLY: UMBLE PIE', example: '"NO MAP NEEDED!"', cta: 'WHO OWES A SLICE?' }, draw: {
    hook: () => { at(CX, Y + 60, 1.35, () => pie()); at(840, 650, .35, () => person('#e8456b', 'o')); },
    meaning: i => { at(280, 960, 1.1, () => person('#6f9cff', 'flat')); at(700, 1060, .8, () => pie()); bubble('OK... I was wrong.', 480, 650, i.said('wrong'), -.8, 460); },
    origin: i => { at(CX, 1010, 1, () => pie(false)); TX('UMBLE', 300, 650, 110, LOOK.accent, '#ffffff'); TX('HUMBLE', 700, 750 + bob(3, 10), 110, LOOK.accent, '#ffffff'); stamp('SOUNDS ALIKE', CX, 1175, i.said('sounds')); },
    example: i => { at(350, 1050, 1, () => car('#e2502f')); at(770, 980, .85, () => person('#2bb6a3', i.said('hours') > .5 ? 'flat' : 'happy')); bubble("I don't need a map!", 330, 660, clamp(i.lt * 2), 0); at(720, 1100 - i.said('seconds') * 30, .45, () => pie()); stamp('2 HOURS LATER', 700, 700, i.said('hours')); },
  } },
  ep158: { title: { hook: 'SOMEBODY STOLE THE THUNDER!', meaning: 'STOLEN MOMENT', origin: 'LONDON, 1709', example: 'MY BIG NEWS...', cta: 'WHO STOLE YOUR THUNDER?' }, draw: {
    hook: i => { at(720 + clamp(T - 1) * 40, 800, 1, () => cloud('#8d99b8', 'o')); at(300 + bob(10, 20), 1020, .9, () => person('#3b3566', 'happy', 1)); at(300, 780 + bob(10, 12), 1.1, () => bolt()); bubble('Hey!!', 760, 620, clamp(T * 2 - .8), 0); },
    meaning: i => { at(280, 990, .9, () => person('#e8456b', 'o')); at(720, 990, .9, () => person('#2bb6a3', 'happy', 1)); at(360 + i.said('idea') * 360, 700 + bob(3, 12), .9, () => bolt()); TX('IDEA', 360 + i.said('idea') * 360, 620, 70, LOOK.accent, LOOK.ink); },
    origin: i => { stageCurtain(); R(330, 940, 350, 230, 24, '#c58142'); for (let k = 0; k < 4; k++) E(390 + k * 80 + bob(20, 8, k), 930, 34, 34, '#aeb8c6'); at(180, 960, .8, () => person('#6f9cff', i.said('furious') > .3 ? 'mad' : 'happy')); at(CX, 660, .55, () => cloud('#8d99b8')); at(820, 760, .8, () => bolt()); stamp('MY THUNDER!', 650, 1190, i.said('furious')); },
    example: i => { at(270, 1000, .9, () => person('#6f9cff', i.said('gone') > .3 ? 'flat' : 'happy')); at(740, 1000, .9, () => person('#e8456b', 'happy', 1)); talk(i, 'I got a puppy!', 'two', 'I got TWO!'); at(270, 1190, .35, () => dog(false)); if (i.said('two') > 0) { at(680, 1190, .35, () => dog(false)); at(880, 1190, .35, () => dog(false)); } },
  } },
  ep159: { title: { hook: 'A BLUE MOON?!', meaning: 'VERY RARELY', origin: '1528: A JOKE', example: 'DISHES?!', cta: 'YOUR BLUE MOON CHORE?' }, draw: {
    hook: () => { at(CX, Y - 20 + bob(1.5, 18), 1.25, () => moon()); star(140, 620, 34, '#ffffff', T); star(880, 700, 26, '#ffffff', -T); star(850, 1140, 34, '#ffffff', T); },
    meaning: i => { at(CX, 850, .7, () => moon()); R(190, 1050, 630, 150, 30, '#ffffff'); TX('ALMOST NEVER', CX, 1128, 70, '#c8201c'); },
    origin: i => { at(300, 830, .65, () => moon()); at(700, 960, .8, () => paper('SKY NEWS', '1946')); stamp('MIX-UP!', 700, 1175, i.said('mix')); },
    example: i => { R(150, 1020, 420, 180, 40, '#dfe6f2'); for (let k = 0; k < 7; k++) E(190 + k * 55 + bob(4, 8, k), 1000 - (k % 3) * 30, 34, 34, '#bfe8ff'); at(360, 870, .8, () => person('#2bb6a3', 'happy', 1)); at(760, 700, .4, () => moon()); L([[760, 1180], [860, 960]], 24, '#3b3566'); at(870, 940, 1, () => R(-90, -36, 180, 72, 24, '#8d99b8'), -.6); stamp('HISTORIC', 700, 850, i.said('scientists')); },
  } },
  ep160: { title: { hook: 'A SNEAKY FISH!', meaning: 'FALSE CLUE', origin: 'COBBETT, 1807', example: 'WHO ATE THE COOKIE?', cta: 'WHICH HERRING FOOLED YOU?' }, draw: {
    hook: () => { at(CX + bob(1.6, 40), Y + bob(3, 20), 1.35, () => fish()); TX('pssst... look over THERE!', CX, 1170, 52, LOOK.accent, LOOK.ink); },
    meaning: i => { at(300, 900, .8, () => fish()); L([[520, 900], [860, 760]], 34, LOOK.accent); P([[830, 730], [920, 730], [880, 815]], LOOK.accent); question(230, 1100, 120); stamp('WRONG WAY', 660, 1090, i.said('clue')); },
    origin: i => { const x = 180 + (i.lt * 90) % 640; at(x, 1050, .35, () => person('#2bb6a3')); L([[x - 40, 1100], [x - 160, 1130]], 7); at(x - 220, 1130, .35, () => fish('#e4573d', false)); at(820, 800, .65, () => dog(false)); question(800, 620, 120); stamp('MAYBE MADE UP', 370, 700, i.said('made')); },
    example: i => { at(300, 1050, .8, () => dog(false)); for (let k = 0; k < 7; k++) E(420 + k * 30, 1140 + (k % 2) * 20, 14, 10, '#c58142'); at(780, 920, .85, () => person('#8b6bd9', 'o')); E(700, 900, 50, 50, '#d8943f'); bubble('Woof?!', 270, 700, i.said('dog'), .4); stamp('IT WAS DAD', 650, 650, i.said('dad')); },
  } },
  ep161: { title: { hook: 'UNDER THE WEATHER!', meaning: 'A BIT SICK', origin: 'SAILOR TALK, 1803', example: '"NICE TRY."', cta: 'SICK DAY SNACK?' }, draw: {
    hook: () => { at(CX + bob(2, 30), 700, 1.05, () => cloud('#8d99b8', 'sad')); rain(CX - 230, CX + 230, 800, 1180); at(CX, 1040, .85, () => person('#e8894a', 'flat')); at(810 + bob(3, 14), 900, .7, () => umbrella(), .2); },
    meaning: i => { at(CX, 990, 1.1, () => person('#2bb6a3', 'flat')); at(CX + 40, 905, 1, () => R(0, -10, 150, 20, 10, '#ffffff'), .35); E(CX + 185, 960, 18, 18, '#e8456b'); zzz(720, 760); bubble('ah... CHOO!', 250, 660, i.said('sick'), .5); },
    origin: i => { P([[180, 1010], [830, 1010], [720, 1180], [290, 1180]], '#a8672f'); L([[CX, 1010], [CX, 660]], 20, '#5b3a22'); P([[CX + 10, 670], [CX + 260, 900], [CX + 10, 930]], '#fff6dc'); rain(200, 820, 560, 1000, 18); at(CX, 1190 + bob(2, 14), 1, () => L([[-420, 0], [-300, -25], [-160, 0], [0, -25], [160, 0], [300, -25], [420, 0]], 22, '#2f8fd1')); stamp('NOT PROVEN', 720, 720, i.said('proof')); },
    example: i => { at(260, 990, .9, () => person('#6f9cff', 'flat')); at(750, 990, .95, () => person('#e8456b', 'flat')); R(620, 780, 190, 40, 20, '#ffffff'); TX('98.6°', 715, 802, 36, '#201830'); talk(i, "Mom, I'm under the weather.", 'thermometer', 'Nice try!', 610, 560); },
  } },
  ep162: { title: { hook: 'CATCH THAT GOOSE!', meaning: 'HOPELESS SEARCH', origin: 'A HORSE RACE!', example: 'WHERE ARE MY GLASSES?', cta: 'LONGEST SEARCH?' }, draw: {
    hook: () => { const x = (T * 230) % 1300 - 100; at(x + 250, 900 + bob(9, 25), .85, () => goose()); at(x - 80, 1020, .7, () => person('#e8456b', 'o', 1)); at(x - 330, 1040, .6, () => person('#6f9cff', 'happy', 1)); question(820, 660); },
    meaning: i => { at(CX, 950, 1.1, () => goose()); L(Array.from({ length: 40 }, (_, k) => [CX + Math.cos(k / 39 * TAU + T) * 400, 940 + Math.sin(k / 39 * TAU + T) * 280]), 10, LOOK.accent); stamp('NO LUCK', CX, 650, i.said('hopeless')); },
    origin: i => { for (let k = 0; k < 4; k++) { const x = 790 - k * 190, y = 760 + k * 100 + bob(8, 14, k); at(x, y, .32, () => goose()); } TX('Follow the leader!', CX, 1180, 58, LOOK.accent, '#ffffff'); stamp('ROMEO & JULIET', 340, 640, i.said('romeo')); },
    example: i => { at(CX, 1000, 1.35, () => person('#2bb6a3', i.said('head') > .3 ? 'o' : 'flat')); const gy = 700; L([[CX - 100, gy], [CX - 55, gy - 34], [CX - 10, gy], [CX - 55, gy + 34], [CX - 100, gy]], 12); L([[CX + 10, gy], [CX + 55, gy - 34], [CX + 100, gy], [CX + 55, gy + 34], [CX + 10, gy]], 12); L([[CX - 10, gy], [CX + 10, gy]], 12); at(850, 1100, .4, () => goose()); bubble('HONK!', 800, 720, i.said('honk'), -.5); },
  } },
  ep163: { title: { hook: '12 IS... 13?!', meaning: "BAKER'S DOZEN = 13", origin: 'BY 1599', example: 'BONUS LOAF!', cta: 'EAT THE BONUS FIRST?' }, draw: {
    hook: () => { loaves(13, 1); question(860, 640, 140); },
    meaning: i => { loaves(13, clamp(i.lt / Math.max(1, i.len * .9))); stamp('13!', 830, 660, i.said('thirteen')); },
    origin: i => { at(240, 930, .9, () => person('#ffffff', 'flat')); E(240, 680, 90, 55, '#ffffff'); R(170, 690, 140, 60, 10, '#ffffff'); L([[640, 720], [640, 1120]], 22); at(640, 740, 1, () => { L([[-190, 0], [190, 0]], 18); for (const s of [-1, 1]) { L([[s * 190, 0], [s * 190, 120]], 6); E(s * 190, 135, 90, 24, '#f6c445'); } at(190, 100, .6, () => loaf()); at(-190, 100, .45, () => R(-70, -50, 140, 100, 14, '#6b7382')); }, bob(2, .12)); stamp('TOO LIGHT? TROUBLE', CX, 1185, i.said('punished')); },
    example: i => { at(250, 970, 1, () => person('#2bb6a3', 'happy', 1)); R(470, 880, 390, 250, 24, '#c58142'); for (let k = 0; k < 6; k++) at(540 + (k % 3) * 125, 920 + ((k / 3) | 0) * 90, .65, () => loaf()); at(650, 780 - i.said('thirteen') * 40 + bob(4, 10), .9, () => loaf(true)); bubble('Shhh...', 300, 640, i.said('quietly'), 0); },
  } },
  ep164: { title: { hook: 'SHH! DO NOT WAKE HIM', meaning: 'LEAVE IT ALONE', origin: 'CHAUCER, c. 1380', example: 'YOU OWE HER $5', cta: 'WHO DID YOU WAKE?' }, draw: {
    hook: () => { at(CX, 960 + bob(1.6, 8), 1.45, () => dog()); zzz(330, 800); at(850, 1100, .42, () => person('#6f9cff', 'o')); },
    meaning: i => { at(CX, 1010, 1.15, () => dog()); zzz(360, 830); stamp('DO NOT DISTURB', CX, 660, i.said('leave')); },
    origin: i => { at(CX - 60, 850, 1, () => book('1380', 'Chaucer')); at(CX + 90, 1130 + bob(1.6, 5), .55, () => dog()); zzz(600, 1050); stamp('PROVERB BOOK: 1546', CX, 620, i.said('proverbs')); },
    example: i => { at(260, 970, .9, () => person('#e8456b', 'happy')); at(720, 1090, .75, () => dog()); zzz(620, 940); R(400, 700, 210, 120, 16, '#8fce62'); TX('$5', 505, 762, 84, '#14401c'); bubble('Shhh!', 250, 640, i.said('shh'), 0); },
  } },
  ep165: { title: { hook: 'EVERYBODY JUMP ON!', meaning: 'JOIN THE TREND', origin: 'CIRCUS PARADE', example: 'THE NEW DANCE', cta: 'WHICH BANDWAGON?' }, draw: {
    hook: () => { parade(); },
    meaning: i => { parade(); stamp('POPULAR!', CX, 640, i.said('popular')); },
    origin: i => { at(CX, 1010, .95, () => wagon()); at(330, 820, .55, () => person('#6f9cff', 'happy', 1)); at(660, 870, .9, () => drum()); at(520, 850, .7, () => trumpet()); note_(200 + bob(2, 20), 660, '#ffe14d'); note_(820, 700 + bob(3, 20), '#4dffb8'); stamp('VOTE!', 800, 850, i.said('politicians')); },
    example: i => { at(260, 990 - Math.abs(bob(7, 50)), .95, () => person('#2bb6a3', 'happy', 1), Math.sin(T * 7) * .12); at(720, 1040 - Math.abs(bob(7, 80, 1.5)), .9, () => dog(false), Math.sin(T * 7) * .2); note_(480, 700 + bob(4, 30), '#ffe14d'); note_(860, 760 + bob(4, 30, 2), '#4dffb8'); stamp('10/10', 750, 700, i.said('especially')); },
  } },
  ep166: { title: { hook: 'INCOMING AXE HEAD!', meaning: 'LOSING YOUR TEMPER', origin: 'AMERICAN, BY 1844', example: 'TOY BRICK INCIDENT', cta: 'WHAT SETS YOU OFF?' }, draw: {
    hook: () => { at(230, 1040, .9, () => handle(), .7); const k = (T * .55) % 1; at(330 + k * 430, 900 - Math.sin(k * Math.PI * .8) * 260, .95, () => axeHead(), k * 9); L([[260, 940], [330 + k * 300, 910 - k * 200]], 8, LOOK.accent); },
    meaning: i => { at(CX, 1000, 1.25, () => person('#e8456b', 'mad', 1)); for (const s of [-1, 1]) at(CX + s * 170, 690 + bob(16, 8, s), .35, () => cloud('#ffffff', 'o')); stamp('GRRR!', 780, 640, i.said('temper')); },
    origin: i => { const k = clamp(i.p * 1.4); at(260, 1040, .9, () => handle(), .35); at(300 + k * 400, 800 - Math.sin(k * 2.6) * 100, .8, () => axeHead(), k * 7); stamp('IN PRINT: 1844', 640, 1140, i.said('print')); },
    example: i => { const up = i.said('flew'); at(CX - 60, 990 - up * 260 + bob(9, 12), 1, () => person('#6f9cff', up > .3 ? 'mad' : 'o', 1), up * .25); R(CX - 130, 1180, 130, 70, 10, '#e2402f'); for (const x of [-100, -40]) R(CX + x - 20, 1155, 40, 28, 8, '#e2402f'); bubble('OW!', 780, 720, i.said('brick'), -1); },
  } },
  ep167: { title: { hook: 'CUT TO THE CHASE!', meaning: 'GET TO THE POINT', origin: 'HOLLYWOOD, 1929', example: '"SO, LAST TUESDAY..."', cta: 'WHO NEVER GETS THERE?' }, draw: {
    hook: () => { const x = (T * 260) % 1400 - 200; at(x + 330, 1060, .8, () => car('#6f9cff')); at(x - 60, 1060, .8, () => car('#e2402f')); at(CX, 750, .9, () => clapper(clamp(T * 3))); question(860, 620, 130); },
    meaning: i => { at(280, 1010, .9, () => person('#8b6bd9', 'flat')); R(520, 960, 80, 80, 14, '#ffffff'); L([[360, 800], [800, 800]], 22, LOOK.accent); P([[780, 750], [880, 800], [780, 850]], LOOK.accent); star(560, 1000, 70, '#ffd23a', T); TX('THE POINT', 700, 1110, 66, LOOK.accent, '#ffffff'); },
    origin: i => { at(CX, 800, .9, () => clapper(clamp(i.lt * 2))); const x = (i.lt * 200) % 1100 - 100; at(x, 1130, .55, () => car('#e2402f')); at(x - 260, 1130, .55, () => car('#3b3566')); stamp('"CUT TO CHASE"', CX, 640, i.said('script')); },
    example: i => { at(260, 1000, .95, () => person('#e8456b', 'happy', 1)); at(740, 1000, .95, () => person('#2bb6a3', 'flat')); talk(i, 'So, last Tuesday...', 'cut', 'CUT TO IT!'); at(470, 1130 + bob(6, 10), .3, () => cat(false)); stamp('HAMSTER!', CX, 830, i.said('hamster')); },
  } },
  ep168: { title: { hook: 'A CHECK FROM THE RAIN?', meaning: 'NOT NOW... LATER', origin: 'ST. LOUIS, 1883', example: '"RAIN CHECK!"', cta: 'WHAT DO YOU POSTPONE?' }, draw: {
    hook: () => { at(CX + bob(2, 25), 690, 1.05, () => cloud('#dfe6f2')); at(CX, 990 + bob(3, 14), .95, () => ticket(), -.08); rain(150, 870, 800, 1200, 14); },
    meaning: i => { at(CX, 850, 1.1, () => ticket('LATER'), .06); at(280, 1100, .4, () => person('#2bb6a3')); at(720, 1100, .4, () => person('#e8456b')); },
    origin: i => { at(260, 900, 1, () => { E(0, 0, 140, 140, '#ffffff'); for (const s of [-1, 1]) L(Array.from({ length: 9 }, (_, k) => [s * (90 - Math.sin(k / 8 * Math.PI) * 45), -100 + k * 25]), 9, '#e2402f'); }, T); at(700, 1000, .75, () => ticket()); at(660, 650, .6, () => cloud('#8d99b8', 'sad')); rain(500, 850, 720, 870, 12); stamp('1883', 260, 1140, i.said('record')); },
    example: i => { R(560, 860, 340, 320, 20, '#c58142'); for (let k = 0; k < 5; k++) R(590 + (k % 2) * 140, 890 + k * 55, 130, 50, 8, ['#6f9cff', '#e8456b', '#2bb6a3'][k % 3]); at(280, 990, .95, () => person('#6f9cff', 'happy')); E(840, 660, 70, 70, '#ffd23f'); bubble('Help me clean?', 690, 620, i.lt * 2, .3); bubble('Rain check!', 300, 640, i.said('ooh'), 0); },
  } },
  ep169: { title: { hook: 'WHY HIT A BUSH?!', meaning: 'AVOIDING THE POINT', origin: 'OLD BIRD HUNTS', example: 'GET TO IT!', cta: 'ASK YOUR BOLDEST!' }, draw: {
    hook: () => { at(CX + 120, 990, 1.15, () => bush()); at(210, 990, .95, () => person('#e8456b', 'o', 1)); at(360 + bob(7, 20), 850, .8, () => broom(0), -.9 + bob(7, .35)); question(820, 660); },
    meaning: i => { at(CX, 940, .9, () => bush()); const a = T * 2.2; at(CX + Math.cos(a) * 380, 950 + Math.sin(a) * 220, .45, () => person('#6f9cff', 'happy')); L(Array.from({ length: 40 }, (_, k) => [CX + Math.cos(k / 39 * TAU) * 380, 950 + Math.sin(k / 39 * TAU) * 220]), 6, LOOK.accent); stamp('STALLING', CX, 650, i.said('dodging')); },
    origin: i => { at(320, 1040, .9, () => bush()); const k = clamp(i.p * 1.5); for (let n = 0; n < 4; n++) at(330 + k * (200 + n * 110), 940 - k * (260 - n * 60) + bob(9, 20, n), .8, () => bird(['#6f9cff', '#e8894a', '#8b6bd9', '#2bb6a3'][n])); L([[830, 800], [830, 1150]], 18, '#5b3a22'); L(Array.from({ length: 25 }, (_, n) => [830 + Math.cos(n / 24 * TAU) * 80, 750 + Math.sin(n / 24 * TAU) * 100]), 10); stamp('c. 1440', 250, 660, i.said('poem')); },
    example: i => { at(280, 990, .95, () => person('#2bb6a3', 'happy')); at(740, 990, .95, () => person('#8b6bd9', 'flat')); bubble('Great shoes!', 290, 650, i.said('great'), .5, 360); bubble('Lovely hair!', 720, 700, i.said('lovely'), -.5, 360); stamp('BIKE?!', CX, 800, i.said('bike')); },
  } },
};
function stageCurtain() { for (const s of [-1, 1]) { const x = CX + s * 420; for (let k = 0; k < 3; k++) E(x - s * k * 40, 880, 48, 340, k % 2 ? '#a81f35' : '#c92a44'); } R(70, 555, 870, 70, 30, '#8c1a2c'); }
function loaves(n, k) { const shown = Math.ceil(n * k); for (let i = 0; i < shown; i++) { const last = i === 12, x = last ? CX : 200 + (i % 4) * 205, y = last ? 1130 : 660 + ((i / 4) | 0) * 140; at(x, y + bob(3, 7, i), last ? 1.15 : .9, () => loaf(last)); if (last) star(x + 140, y - 30, 36, '#ffd23a', T); } }
function parade() { at(CX + bob(3, 10), 1010, 1, () => wagon()); const cols = ['#2bb6a3', '#e8894a', '#8b6bd9', '#6f9cff'];
  cols.forEach((c, n) => { const k = (T * .7 + n / 4) % 1; at(100 + n * 260 + (CX - 100 - n * 260) * k * .6, 1000 - Math.sin(k * Math.PI) * 300, .48, () => person(c, 'happy', 1), Math.sin(k * 6) * .2); });
  at(820, 880, .55, () => drum()); }

// ——— weekly-routine episodes (ep146-149) ———
function hat(face = true) {
  E(0, 110, 260, 55, '#3b3566'); R(-160, -200, 320, 310, 40, '#4b4489'); R(-162, 30, 324, 60, 8, '#e8456b'); E(0, -200, 160, 36, '#5a52a0');
  if (face) { eye(-62, -90, 42, bob(5, 1)); eye(66, -90, 34, -bob(7, 1)); L([[-70, -10], [-35, -30], [0, -10], [35, -30], [70, -10]], 10, '#ffffff'); }
  at(100, 5, 1, () => R(-48, -30, 96, 60, 8, '#fff6dc'), -.2); TX('10/6', 100, 6, 32, '#3a1c10');
}
function house(col) { R(-90, -40, 180, 170, 10, col); P([[-115, -40], [0, -150], [115, -40]], '#a8672f'); R(-28, 50, 56, 80, 8, '#5b3a22'); R(-70, -5, 40, 40, 6, '#bfe8ff'); R(30, -5, 40, 40, 6, '#bfe8ff'); }
function brush(sw) { at(0, 0, 1, () => { R(-14, -20, 28, 170, 10, '#c58142'); R(-50, -80, 100, 66, 10, '#aeb8c6'); R(-55, -135, 110, 62, 20, '#e2302a'); }, sw); }
function bucket() { R(-95, -60, 190, 170, 24, '#aeb8c6'); E(0, -60, 95, 28, '#e2302a'); L(Array.from({ length: 13 }, (_, k) => [-95 + k * 190 / 12, -60 - Math.sin(k / 12 * Math.PI) * 90]), 9); }
function headphonesNotes() { for (let k = 0; k < 6; k++) { const a = T * 1.6 + k * TAU / 6; note_(CX + Math.cos(a) * 330, 900 + Math.sin(a) * 240, ['#e8412c', '#2f6fd1', '#17161c'][k % 3]); } }
function room(a, b) { R(-190, -190, 380, 380, 20, '#2b76b8'); R(-130, -20, 80, 130, 8, a); E(70, -80, 55, 55, b); R(20, 60, 130, 50, 10, '#f6c445'); }
function town(k) { [180, 505, 830].forEach((x, n) => at(x, 940 + (n === 1 ? -60 : 40), n === 1 ? 1.25 : 1, () => house(k > (n + 1) / 4 ? '#e2302a' : '#dfe6f2'))); }
Object.assign(EPISODES, {
  ep146: { title: { hook: 'MAD AS A HATTER?', meaning: 'OLDER THAN ALICE', origin: 'THE MERCURY STORY', example: 'IN PRINT: 1829', cta: 'NEXT: PAINT IT RED' }, draw: {
    hook: () => { at(CX + bob(9, 14), 960, 1.35, () => hat(), bob(5, .08)); question(150, 700); question(860, 780, 120); },
    meaning: i => { at(CX - 120, 880, .95, () => book('1865', 'Alice')); at(760, 1050, .7, () => hat()); stamp('OLDER!', CX, 640, i.said('older')); },
    origin: i => { at(300, 990, 1, () => person('#8b6bd9', 'o', 1)); at(300, 790, .55, () => hat(false)); for (let k = 0; k < 5; k++) E(600 + k * 60, 960 + bob(5, 60, k), 22 + k * 4, 22 + k * 4, '#aeb8c6'); TX('mercury', 720, 1120, 58, LOOK.accent, '#ffffff'); stamp('NEVER CALLED MAD', CX, 620, i.said('never')); },
    example: i => { at(CX - 50, 880, 1.05, () => paper("BLACKWOOD'S", '1829')); at(800, 1080, .55, () => hat()); stamp('UNPROVEN', CX, 1175, i.said('unproven')); },
  } },
  ep147: { title: { hook: 'PAINT THE TOWN RED?', meaning: 'NO PROOF', origin: 'MELTON MOWBRAY, 1837', example: 'IN PRINT: 1883', cta: 'NEXT: EARWORMS' }, draw: {
    hook: () => { town(clamp((T - .3) / 2.5)); at(250, 1080, .7, () => bucket()); at(800 + bob(4, 40), 900, .9, () => brush(-.6 + bob(4, .3))); },
    meaning: i => { town(1); question(CX, 680, 220); stamp('GREAT STORY', CX, 1180, i.said('story')); },
    origin: i => { town(clamp(i.p * 1.3)); at(170, 1100, .5, () => person('#3b3566', 'happy', 1)); at(860, 1100, .5, () => person('#2bb6a3', 'happy', 1)); at(CX, 650, .7, () => brush(Math.sin(T * 6) * .5)); },
    example: i => { at(CX, 880, 1.05, () => paper('NEW YORK', '1883')); stamp('LEGEND', 700, 1140, i.said('legend')); },
  } },
  ep148: { title: { hook: 'STUCK IN YOUR HEAD?', meaning: 'EARWORMS', origin: '3,000 PEOPLE, TOP 3', example: 'THE SECRET RECIPE', cta: 'NEXT: DÉJÀ VU' }, draw: {
    hook: () => { at(CX, 990, 1.6, () => person('#2f6fd1', 'o')); headphonesNotes(); },
    meaning: i => { at(CX, 1000, 1.3, () => person('#e8412c', 'flat')); headphonesNotes(); stamp('ON REPEAT', CX, 640, i.said('song')); },
    origin: i => { ['Bad Romance', "Can't Get You Out of My Head", "Don't Stop Believing"].forEach((n, k) => { const s = i.said(['Bad', "Can't", "Don't"][k]); if (s <= 0) return; const y = 660 + k * 185; R(150, y - 70, 710, 140, 30, '#ffffff'); E(215, y, 46, 46, '#e8412c'); TX(String(k + 1), 215, y + 3, 54, '#ffffff'); TX(n, 555, y + 3, fit(n, 540, 58, 1).s, '#17161c'); }); note_(880, 1150 + bob(4, 20), '#17161c'); },
    example: i => { L(Array.from({ length: 60 }, (_, k) => [130 + k * 12.5, 880 + Math.sin(k * .35 - T * 4) * 110 + (k % 17 === 8 ? -170 : 0)]), 18, '#2f6fd1'); for (let k = 0; k < 5; k++) note_(190 + k * 165, 700 + bob(5, 30, k), '#17161c'); TX('FASTER + SIMPLE + ONE TWIST', CX, 1150, fit('FASTER + SIMPLE + ONE TWIST', 780, 62, 1).s, '#17161c'); stamp('ODD TWIST!', 720, 660, i.said('odd')); },
  } },
  ep149: { title: { hook: 'BEEN HERE BEFORE?', meaning: 'DÉJÀ VU', origin: 'A VIRTUAL VILLAGE', example: 'SAME LAYOUT!', cta: 'NEXT: WHY YOU SEE IT EVERYWHERE' }, draw: {
    hook: () => { at(CX, 870, 1.15, () => room('#e8894a', '#2bb6a3')); at(CX, 1130, .5, () => person('#8b6bd9', 'o')); question(150, 700); question(860, 1050, 120); },
    meaning: i => { at(CX, 1000, 1.3, () => person('#2bb6a3', 'o')); R(CX - 130, 790, 260, 90, 30, '#24202e'); E(CX - 55, 835, 32, 26, '#7de3ff'); E(CX + 55, 835, 32, 26, '#7de3ff'); },
    origin: i => { for (let k = 0; k < 3; k++) at(220 + k * 290, 800, .85, () => house(['#e8894a', '#2bb6a3', '#8b6bd9'][k])); at(CX, 1060, .65, () => person('#6f9cff', 'happy')); R(CX - 85, 940, 170, 55, 20, '#24202e'); TX('The Sims 2', CX, 1232, 52, LOOK.accent); },
    example: i => { at(270, 820, .9, () => room('#e8894a', '#2bb6a3')); at(740, 820, .9, () => room('#8b6bd9', '#e8456b')); TX('museum?', 270, 1060, 54, LOOK.text); TX('courtyard?', 740, 1060, 54, LOOK.text); L([[440, 1140], [570, 1140]], 16, LOOK.accent); L([[440, 1170], [570, 1170]], 16, LOOK.accent); stamp('NOT NOTICED', CX, 640, i.said('consciously')); },
  } },
});
// the last scene returns to the first picture, so the Short loops cleanly
for (const ep of Object.values(EPISODES)) ep.draw.cta = i => ep.draw.hook(i);
