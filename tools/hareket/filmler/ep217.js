// yürüyen domuz: bacaklar ve baş sallanır; ad = kimlik kökü
const yuru = (ad, t, sure, adim = .16) => { const n = Math.ceil(sure / adim); [0, 1, 2, 3].forEach(i => ft(`#${ad}l${i}`, { rotation: (i % 2 ? 1 : -1) * 20 }, { rotation: (i % 2 ? -1 : 1) * 20, duration: adim, repeat: n, yoyo: true, ease: "sine.inOut" }, t)); };
const dalgalan = (s, t, sure, k = 60) => ft(s, { x: 0 }, { x: -k, duration: sure, ease: "none" }, t);
const yaylan = (s, t, sure, g = 10, p = .7) => { ft(s, { y: -g, rotation: -1.6 }, { y: g, rotation: 1.6, duration: p, repeat: Math.ceil(sure / p), yoyo: true, ease: "sine.inOut" }, t); };
const firla = (sec, t, yon, x0 = 0) => document.querySelectorAll(sec).forEach((e, i) => { const x = yon * (60 + i * 58), y = -190 - (i * 71 % 170); ft(e, { x: x0, y: 40, opacity: 0, rotation: 0 }, { x: x * .6, y, opacity: 1, rotation: i * 50, duration: .24, ease: "power2.out" }, t + i * .05); tl.to(e, { x, y: 60 + (i % 2) * 40, rotation: i * 90 + 60, duration: .3, ease: "power2.in" }, t + .24 + i * .05); });
// 1 — domuz yürüyerek girer, burnunu toprağa sokar, patatesler fırlar
ft("#d1g", { x: -330 }, { x: 0, duration: C.bahce - .1, ease: "power1.out" }, 0); yuru("d1", 0, C.bahce - .25);
ft("#d1b", { rotation: -4 }, { rotation: 6, duration: .3, repeat: Math.max(1, Math.floor((C.bahce - .2) / .3)), yoyo: true, ease: "sine.inOut" }, 0); tl.to("#d1b", { rotation: 34, y: 26, duration: .16, ease: "power3.in" }, C.bahce); [28, 38, 28, 38, 30].forEach((r, i) => tl.to("#d1b", { rotation: r, duration: .12, ease: "sine.inOut" }, C.bahce + .16 + i * .12));
firla(".pt", C.bahce + .12, 1); tl.to("#f2", { rotation: 24, x: 40, duration: .2, ease: "power2.out" }, C.bahce + .1);
ft("#e59", { scale: 0, rotation: 20 }, { scale: 1, rotation: 7, duration: .24, ease: "back.out(2)" }, C.yil - .04);
yakin("#s1c", C.bahce - .06, 690, 925, 2.3, 830); tl.set("#bslk", { opacity: 0 }, C.bahce - .06); ft("#s1b", { opacity: 0 }, { opacity: 1, duration: .03, ease: "none" }, C.bahce - .09); // kesme: burun ve patatesler
savur("#s1k", "#s2k", C.s2 - .22);
// 2 — gemiler
["#w0", "#w1", "#w2", "#w3", "#w4"].forEach((w, i) => dalgalan(w, C.s2 - .3, C.s3 - C.s2 + .8, 70 + 25 * i));
ft("#g1", { x: -160 }, { x: 60, duration: C.s3 - C.s2 + .8, ease: "none" }, C.s2 - .3); ft("#g2", { x: 200 }, { x: 30, duration: C.s3 - C.s2 + .8, ease: "none" }, C.s2 - .3); ft("#g3", { x: -760 }, { x: 60, duration: C.s3 - C.s2 + .5, ease: "power2.out" }, C.s2 - .1);
yaylan("#q1d", C.s2 - .3, 2, 6); yaylan("#q3d", C.s2 - .3, 2, 8);
yakin("#s2c", Math.max(C.gemi + .9, C.s3 - 1.3), 560, 960, 1.55, 860); // kesme: toplar ve pruva sancağı
ac("#s3k", C.s3 - .1, 50, 42);
// 3 — kapak döner gelir, damga, "PART 1"
ft("#kap", { rotation: -24, scale: .3 }, { rotation: -3, scale: 1, duration: .38, ease: "back.out(1.4)" }, C.s3); vur("#ger", C.gercek + .1, -5, "#s3c", 20);
ft("#prt", { scale: 0, rotation: -60 }, { scale: 1, rotation: 10, duration: .26, ease: "back.out(2)" }, C.kisim); ft("#madal", { scale: 1 }, { scale: 1.12, duration: .12, yoyo: true, repeat: 3, ease: "sine.inOut" }, C.ad); ft("#d3b", { rotation: 0 }, { rotation: -14, duration: .14, yoyo: true, repeat: 5, ease: "sine.inOut" }, C.ad);
ft("#s3b", { opacity: 0 }, { opacity: 1, duration: .04, ease: "none" }, C.kisim - .04);
savur("#s3k", "#s4k", C.s4 - .16, "x");
// 4 — takvim
ft("#tkv", { y: -900, rotation: -10 }, { y: 0, rotation: 2, duration: .34, ease: "back.out(1.2)" }, C.s4 - .06); sars("#s4c", C.gun, 10); ft("#y4", { scale: 0 }, { scale: 1, duration: .26, ease: "back.out(1.7)" }, C.y59 - .04);
savur("#s4k", "#s5k", C.s5 - .16);
// 5 — ada
otur("#s5c", C.s5 - .1, 1.25, .7); ft("#igne", { y: -1100 }, { y: 0, duration: .26, ease: "power3.in" }, C.ada - .16); sars("#s5c", C.ada + .1, 12); ft("#adl", { scaleX: 0 }, { scaleX: 1, duration: .28, ease: "expo.out" }, C.ada + .08); tl.to("#ada", { scale: 1.06, duration: .12, yoyo: true, repeat: 1, ease: "sine.inOut" }, C.ada + .1);
icinden("#s5c", C.s6 - .3, 560, 640, 9, .3);
// 6 — patlama kareyi doldurur, açılınca domuz
ft("#bng", { scale: 1.7, rotation: -8 }, { scale: 1.28, rotation: 3, duration: .12, ease: "power4.out" }, C.s6 - .02); sars("#s6c", C.s6 + .02, 30); tl.to("#bng", { scale: 0, rotation: 40, duration: .24, ease: "power3.in" }, Math.min(C.s6 + .42, C.sirket - .02));
ft("#etk", { y: -900 }, { y: 0, duration: .24, ease: "back.out(1.2)" }, C.sirket - .02); [5, -4, 2, 0].forEach((d, i) => tl.to("#etk", { rotation: d, duration: .13, ease: "sine.inOut" }, C.sirket + .22 + i * .13));
ft("#d6b", { rotation: -10 }, { rotation: 30, y: 22, duration: .2, ease: "power3.in" }, C.kaz - .1); [22, 34, 22, 34, 22, 34, 26].forEach((r, i) => tl.to("#d6b", { rotation: r, duration: .13, ease: "sine.inOut" }, C.kaz + .1 + i * .13)); firla(".rt", C.kaz + .05, 1); firla(".rt", C.kaz + .72, 1);
yakin("#s6c", C.kaz - .1, 475, 900, 1.18, 900);
savur("#s6k", "#s7k", C.s7 - .16);
// 7 — askerler sıra sıra dizilir
for (let i = 0; i < 64; i++) ft("#a" + i, { scale: 0, y: 40 }, { scale: 1, y: 0, duration: .16, ease: "back.out(2)" }, C.s7 + .02 + i * Math.min(.018, (C.altmis - C.s7) / 90));
ft("#pic", { y: -300 }, { y: 0, duration: .3, ease: "expo.out" }, C.s7 - .05); vur("#n64", C.altmis + .1, -5); yakin("#s7c", C.altmis - .08, 540, 780, 1.75, 780); // kesme: askerler yakın
savur("#s7k", "#s8k", C.s8 - .18, "x");
// 8 — gemiler tek tek girer
[0, 1, 2].forEach(i => { const q = i == 1 ? 1 : -1, t = C.s8 + .02 + i * .3; ft("#b" + i, { x: q * 1200 }, { x: 0, duration: .46, ease: "power3.out" }, t - .1); ft("#no" + i, { scale: 0 }, { scale: 1, duration: .2, ease: "back.out(2.4)" }, t + .2); dalgalan("#bw" + i, C.s8 - .3, 3, 80); });
ac("#s9k", C.s9 - .18, 50, 45);
// 9 — toplar kalkar ama susar
ft("#t1", { x: -520 }, { x: 0, duration: .3, ease: "power3.out" }, C.s9 - .02); ft("#t2", { x: 520 }, { x: 0, duration: .3, ease: "power3.out" }, C.s9 + .08); ft("#cz", { scaleY: 0 }, { scaleY: 1, duration: .25, ease: "expo.out" }, C.s9);
sars("#s9c", C.kazdi, 14); tl.to("#t1,#t2", { y: 26, duration: .16, ease: "power2.in" }, C.kazdi - .05); vur("#nf", C.ates + .02, -6, "#s9c", 24);
savur("#s9k", "#s10k", C.s10 - .16);
// 10 — iki bayrak birlikte çekilir
["#w10", "#w11", "#w12"].forEach((w, i) => dalgalan(w, C.s10 - .2, 4, 90 + 30 * i)); ft("#sct", { y: -300 }, { y: 0, duration: .3, ease: "expo.out" }, C.s10); ft("#bu", { y: 330 }, { y: 0, duration: .7, ease: "power2.out" }, C.s10 + .3); ft("#bi", { y: 330 }, { y: 0, duration: .7, ease: "power2.out" }, C.s10 + .42);
ft("#ort", { scale: 0, rotation: 8 }, { scale: 1, rotation: -2, duration: .26, ease: "back.out(1.7)" }, C.ortak - .02); ["#bu", "#bi"].forEach((b, i) => ft(b, { skewY: 0 }, { skewY: 4, duration: .3, yoyo: true, repeat: 7, ease: "sine.inOut", immediateRender: false }, C.s10 + 1.15 + i * .08));
savur("#s10k", "#s11k", C.s11 - .12, "x");
// 11 — yıl sayacı 1 → 12
{ const T = Math.max(.4, C.oniki - C.s11); ft("#on", { y: 0 }, { y: -520 * 11, duration: T + .1, ease: "steps(11)" }, C.s11); } tl.fromTo("#yrs", { scale: 1 }, { scale: 1.18, duration: .1, yoyo: true, repeat: 3, ease: "sine.inOut" }, C.oniki + .1); sars("#s11c", C.oniki + .1, 14);
ac("#s12k", C.s12 - .1, 50, 40);
// 12 — tokmak iner, bayrak belgede belirir
ft("#y72", { scale: 0 }, { scale: 1, duration: .24, ease: "back.out(1.8)" }, C.y72 - .06); ft("#belge", { y: 1000, rotation: 10 }, { y: 0, rotation: -2, duration: .4, ease: "expo.out" }, C.s12); ft("#tok", { rotation: 60, x: 500 }, { rotation: 34, x: 0, duration: .3, ease: "power2.out" }, C.karar - .5);
[0, .22].forEach(d => { tl.to("#tok", { rotation: -24, duration: .09, ease: "power4.in" }, C.karar - .09 + d); tl.to("#tok", { rotation: 20, duration: .12, ease: "power2.out" }, C.karar + d); sars("#belge", C.karar + d, 16); }); tl.to("#tok", { x: 700, duration: .22, ease: "power2.in" }, C.abd - .22);
yakin("#s12c", C.karar - .55, 640, 800, 1.45, 760); tl.set("#y72", { opacity: 0 }, C.karar - .55); ft("#s12b", { opacity: 0 }, { opacity: 1, duration: .04, ease: "none" }, C.karar - .59); tl.set("#s12b", { opacity: 0 }, C.abd - .02); tl.set("#s12c", { scale: 1, x: 0, y: 0 }, C.abd - .02); tl.set("#y72", { opacity: 1 }, C.abd - .02); // kesme: tokmak yakın, karar geniş
ft("#bab", { scale: 0 }, { scale: 1.3, duration: .28, ease: "back.out(1.4)" }, C.abd + .02);
savur("#s12k", "#s13k", C.s13 - .16);
// 13 — skor: domuz hanesi 0 → 1
otur("#s13c", C.s13 - .1, 1.1, .5); ft("#s13b", { opacity: 0 }, { opacity: 1, duration: .04, ease: "none" }, C.tek - .06); // kesme: tek kayıp
ft("#d15g", { scale: .7 }, { scale: 1, duration: .3, ease: "back.out(1.6)" }, C.tek - .04); ft("#d15b", { rotation: -5 }, { rotation: 5, duration: .3, repeat: 9, yoyo: true, ease: "sine.inOut" }, C.tek);
ft("#sn5", { y: 0 }, { y: -170, duration: .22, ease: "back.out(1.6)" }, C.kayip); ft("#hale", { scale: 0, y: 60 }, { scale: 1, y: 0, duration: .26, ease: "back.out(2)" }, C.kayip + .02);
savur("#s13k", "#s14k", C.s14 - .14, "x");
// 14 — et yağmuru
tl.set("#prt2", { rotation: -3 }, 0); ft("#p2b", { scale: .3, rotation: -14 }, { scale: 1, rotation: -4, duration: .3, ease: "back.out(1.6)" }, C.s14 - .02); tl.to("#p2b", { scale: 1.1, duration: .1, yoyo: true, repeat: 1, ease: "sine.inOut" }, C.iki); tl.set("#s14b", { opacity: 0 }, C.et - .08); // kesme: gökyüzü ft("#sems", { scale: 0, y: 300 }, { scale: 1, y: 0, duration: .32, ease: "back.out(1.5)" }, C.et - .1); ft("#mt", { scale: 0 }, { scale: 1, duration: .24, ease: "back.out(1.6)" }, C.et);
for (let i = 0; i < 14; i++) { const t = C.et - .15 + (i % 7) * .17, d = .62 + (i % 3) * .08; ft("#m" + i, { y: -120, rotation: i * 40 }, { y: 1180 - (i % 4) * 30, rotation: i * 40 + 200, duration: d, ease: "power1.in", repeat: Math.max(0, Math.floor((SON - t) / (d + .3))), repeatDelay: .3 }, t); }
for (let i = 0; i < 6; i++) tl.to("#sems", { rotation: i % 2 ? 3 : -3, duration: .16, ease: "sine.inOut" }, C.et + .15 + i * .16);
yakin("#s14c", C.sky, 540, 760, 1.14, 790);
