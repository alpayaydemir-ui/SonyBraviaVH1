// 1 — bıçak iner, dilimler ayrılır, damga vurur; damganın kırmızısı kareyi doldurur
tl.set("#ilk", { scale: 0 }, 0);
[.02, .32, .6].forEach((t, k) => {
  const x = [-150, 20, 170][k];
  ft("#bicak,#bicak2", { y: -170, x }, { y: 20, x, duration: .1, ease: "power4.in", immediateRender: k == 0 }, t); tl.to("#bicak,#bicak2", { y: -240, duration: .16, ease: "power2.out" }, t + .12); sars("#s1c", t + .1, 9);
  [[-26, -20, -16, 0, 6, 8, 10, 12], [-34, -26, -20, -14, 14, 20, 26, 34], [-105, -75, -45, -15, 15, 45, 75, 105]][k].forEach((h, i) => tl.to("#d" + i, { x: h, rotation: k == 2 ? h * .03 : 0, duration: .22, ease: "expo.out", overwrite: "auto" }, t + .1));
});
tl.to("#bicak,#bicak2", { y: -1300, duration: .25, ease: "power3.in" }, .8);
document.querySelectorAll(".kr").forEach((e, i) => { const t = [.12, .42, .7][i % 3]; ft(e, { opacity: 0, x: 0, y: 0 }, { opacity: 1, x: (i % 2 ? 1 : -1) * (30 + i * 9), y: -60 - (i * 37 % 90), duration: .18, ease: "power2.out" }, t); tl.to(e, { y: 14, opacity: 0, duration: .3, ease: "power2.in" }, t + .18); });
vur("#damga", C.ban, -9, "#s1c", 24);
ft("#ilk", { scale: 0 }, { scale: 26, duration: .34, ease: "power3.in", immediateRender: false }, C.s2 - .3);
// 2 — takvim oturur, yıl haneleri döner; sayfa yukarı savrulur
ft("#tkv", { y: 1300, rotation: 9 }, { y: 0, rotation: -2, duration: .5, ease: "expo.out" }, C.s2 - .02); ft("#yil", { scale: 0 }, { scale: 1, duration: .35, ease: "back.out(1.5)" }, C.yil - .35);
[0, 1, 2, 3].forEach(j => ft("#y" + j, { y: 0 }, { y: -230 * 5, duration: .55 + .12 * j, ease: "power4.out" }, C.yil - .3));
savur("#s2k", "#s3k", C.s3 - .12);
// 3 — ışıldaklar, uçaklar; öndeki uçak sahneyi siler
const G3 = C.s4 - C.s3;
[[-24, 20], [18, -26], [-10, 24]].forEach((a, j) => ft("#isik" + j, { rotation: a[0] }, { rotation: a[1], duration: G3 + .4, ease: "sine.inOut" }, C.s3 - .1));
ft("#u1", { x: -500, y: 60 }, { x: 900, y: -90, duration: G3 + .5, ease: "none" }, C.s3 - .1); ft("#u2", { x: -900, y: 90 }, { x: 700, y: -60, duration: G3 + .5, ease: "none" }, C.s3 - .1);
["#u1p", "#u2p", "#u3p"].forEach(p => ft(p, { scaleY: 1, transformOrigin: "50% 50%" }, { scaleY: .1, duration: .05, repeat: Math.ceil((G3 + 1) / .05), yoyo: true, ease: "none" }, C.s3 - .1));
ft("#wwt", { scale: 1.5, opacity: 0 }, { scale: 1, opacity: 1, duration: .2, ease: "power4.out" }, C.ww - .04);
ft("#u3", { x: -420 }, { x: 1500, duration: .62, ease: "power1.in" }, C.s4 - .36);
ft("#s4k", { clipPath: "inset(0% 100% 0% 0%)" }, { clipPath: "inset(0% 0% 0% 0%)", duration: .5, ease: "power1.in" }, C.s4 - .24);
// 4 — kepenk iner; yakın planda tabela düşer ve sallanır; kapının camından (un sahnesinin renginde) geçilir
otur("#s4c", C.s4 + .1, 1.12, .9);
ft("#kepenk", { y: -340 }, { y: 0, duration: .24, ease: "power3.in" }, C.yasak - .1); sars("#s4c", C.yasak + .15, 16);
ft("#tabela", { y: -900, rotation: 0 }, { y: 0, duration: .26, ease: "power3.in" }, C.sat - .05); [13, -10, 7, -4, 2, 0].forEach((d, i) => tl.to("#tabela", { rotation: d, duration: .17, ease: "sine.inOut" }, C.sat + .21 + i * .17));
yakin("#s4c", C.sat - .1, 420, 880, 1.9, 780); // sahne içi kesme: vitrin yakın plan
icinden("#s4c", C.s5 - .4, 775, 835);
// 5 — fiyat oku yükselir; ağırlık düşer, oku bastırır
ft("#s5k", { opacity: 0 }, { opacity: 1, duration: .1, ease: "none" }, C.s5 - .05); otur("#s5c", C.s5 - .05, .8);
ft("#cuval", { scaleY: .6, scaleX: 1.2 }, { scaleY: 1, scaleX: 1, duration: .5, ease: "elastic.out(1,.55)" }, C.s5 + .02);
ft("#ok", { rotation: 0, scale: 0 }, { rotation: -6, scale: 1, duration: .3, ease: "expo.out" }, C.s5 + .15); tl.to("#ok", { rotation: -48, duration: Math.max(C.dus - C.s5 - .85, .3), ease: "power1.inOut" }, C.s5 + .5); tl.to("#cuval", { scale: 1.06, duration: .3, ease: "power2.inOut" }, C.un);
ft("#agir", { y: -60 }, { y: 690, duration: .2, ease: "power4.in" }, C.dus - .14); tl.to("#ok", { rotation: 22, duration: .12, ease: "power2.out" }, C.dus + .04); tl.to("#agir", { y: 1130, duration: .12, ease: "power2.out" }, C.dus + .05); sars("#s5c", C.dus + .13, 22);
savur("#s5k", "#s6k", C.s6 - .16, "x");
// 6 — kâğıt açılır; bütün somun tek kat, dilimli somun üç kat
ft("#serit", { scaleY: .02 }, { scaleY: 1, duration: .75, ease: "power2.inOut" }, C.s6 + .12); ft("#rulo", { scaleY: 1.12 }, { scaleY: 1, duration: .75, ease: "power2.inOut" }, C.s6 + .12);
savur("#mumA", "#mumB", C.s6b - .14, "x");
ft("#k0", { scaleX: 0 }, { scaleX: 1, duration: .35, ease: "power3.out" }, C.s6b + .3);
for (let i = 0; i < 7; i++) ft("#q" + i, { x: 0 }, { x: (i - 3) * 26, duration: .4, ease: "expo.out" }, C.dil2 - .05 + i * .02);
["#k1", "#k2", "#k3"].forEach((k, i) => ft(k, { scaleX: 0 }, { scaleX: 1, duration: .3, ease: "power3.out" }, C.cok - .1 + i * .26)); ft("#dlm", { scale: 1 }, { scale: 1.05, duration: .12, yoyo: true, repeat: 5, ease: "sine.inOut" }, C.cok - .05);
vur("#taze", C.taze, -7, "#s6c", 12);
// 7 — öfke: yumruklar
ac("#s7k", C.s7 - .05, 50, 52);
[0, 1, 2, 3, 4].forEach(i => { ft("#f" + i, { y: 900 }, { y: 0, duration: .22, ease: "back.out(1.6)" }, C.s7 + .08 + i * .05); tl.to("#f" + i, { y: -46, duration: .09, yoyo: true, repeat: 9, ease: "sine.inOut" }, C.s7 + .34 + i * .03); });
vur("#fur", C.ofke, 0, "#s7c");
// 8 — gösterge zar zor kıpırdar
ft("#dolu", { y: 0 }, { y: -34, duration: .5, ease: "power2.out" }, C.s8 + .12); [-46, -34, -40, -34].forEach((y, i) => tl.to("#dolu", { y, duration: .1, ease: "sine.inOut" }, C.s8 + .62 + i * .1));
otur("#s8c", C.s8, 1.14, .6); ft("#az", { scale: 0, rotation: -14 }, { scale: 1, rotation: -6, duration: .22, ease: "back.out(2)" }, C.az - .05);
// 9 — 49 gün: haftalar ve sayaç birlikte döner
const T9 = C.mart + .12 - C.s9 - .15, E9 = "power2.inOut";
ft("#haf", { y: 0 }, { y: -240 * 7, duration: T9, ease: "steps(7)" }, C.s9 + .15); ft("#bir", { y: 0 }, { y: -440 * 49, duration: T9, ease: E9 }, C.s9 + .15);
{ const p = gsap.parseEase(E9); for (let k = 1; k < 5; k++) { let a = 0, b = 1; for (let q = 0; q < 30; q++) { const m = (a + b) / 2; p(m) * 49 < k * 10 - .7 ? a = m : b = m; } tl.to("#onl", { y: -440 * k, duration: .09, ease: "none" }, C.s9 + .15 + a * T9); } } // onlar hanesi 9→0'da döner
otur("#s9c", C.s9, .9, .4); ft("#tk9", { rotation: -5 }, { rotation: 0, duration: .5, ease: "expo.out" }, C.s9);
tl.to("#say", { scale: 1.1, duration: .1, yoyo: true, repeat: 1, ease: "sine.inOut" }, C.mart + .12); tl.to("#s9k", { y: 1920, duration: .3, ease: "power3.in" }, C.s10 - .2);
// 10 — dilimler makineye düşer, kol iner, "back" kelimesinde fırlar
otur("#s10c", C.s10 - .05, 1.1, .4);
[0, 1].forEach(j => { ft("#p" + j, { y: -1300, rotation: j ? 14 : -14 }, { y: 60, rotation: 0, duration: .34, ease: "power2.in" }, C.s10 - .02 + j * .07); ft("#p" + j, { y: 60, rotation: 0 }, { immediateRender: false, y: -330 - j * 50, rotation: j ? 16 : -16, duration: .38, ease: "power3.out" }, C.geri - .04 + j * .05); tl.to("#p" + j, { y: -250, rotation: j ? 6 : -6, duration: .34, ease: "power2.in" }, C.geri + .36 + j * .05); tl.to("#p" + j, { y: -262, duration: .12, yoyo: true, repeat: 1, ease: "sine.out" }, C.geri + .72 + j * .05); });
ft("#kol", { y: 0 }, { y: 90, duration: .12, ease: "power3.in" }, C.s10 + .32); for (let i = 0; i < 8; i++) tl.to("#tost", { x: i % 2 ? -5 : 5, duration: .045, ease: "none" }, C.s10 + .46 + i * .045); tl.set("#tost", { x: 0 }, C.s10 + .83); tl.to("#kol", { y: 0, duration: .08, ease: "power4.out" }, C.geri - .05);
ft("#tost", { scaleY: 1, y: 0 }, { scaleY: .93, y: 20, duration: .12, ease: "power2.in", immediateRender: false }, C.geri - .18); tl.to("#tost", { scaleY: 1, y: 0, duration: .5, ease: "elastic.out(1,.4)" }, C.geri - .05);
ft("#son1", { scale: 0, rotation: -8 }, { scale: 1, rotation: -3, duration: .24, ease: "back.out(1.8)" }, C.geri);
document.querySelectorAll(".kf").forEach((e, i) => { const q = -Math.PI * (.1 + .8 * (i * 7 % 22) / 22), v = 380 + (i * 53 % 260); ft(e, { x: 0, y: 120, opacity: 0, rotation: 0 }, { x: Math.cos(q) * v, y: Math.sin(q) * v, opacity: 1, rotation: i * 40, duration: .45, ease: "power3.out" }, C.geri); tl.to(e, { y: Math.sin(q) * v + 700, opacity: 0, rotation: i * 40 + 200, duration: .9, ease: "power2.in" }, C.geri + .45); });
