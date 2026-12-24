// Bütün filmlerin ortak hareketleri. tl: tek ve duraklatılmış zaman çizelgesi; süreler saniye. Her şey zamanın fonksiyonudur (rastgelelik yok).
gsap.set(".a,.cam", { svgOrigin: "0 0" });
const ft = (s, a, b, t) => tl.fromTo(s, a, b, t);
// kamera sarsıntısı (vuruş anında)
const sars = (s, t, g = 14) => [g, -g * .8, g * .5, -g * .3, 0].forEach((v, i) => tl.to(s, { x: v, y: -v * .7, duration: .05, ease: "none" }, t + i * .05));
// damga/başlık iner: t = kelimenin söylendiği an
const vur = (s, t, aci = -7, kam = null, g = 20) => { ft(s, { scale: 2.4, opacity: 0, rotation: aci * 2 }, { scale: 1, opacity: 1, rotation: aci, duration: .16, ease: "power4.in" }, t - .12); if (kam) sars(kam, t + .04, g); };
// eski kare savrulur, yenisi peşinden gelir: yon "y" (yukarı) ya da "x" (sola)
const savur = (eski, yeni, t, yon = "y") => { const m = yon == "y" ? 1920 : 1080, p = { duration: .32, ease: "power3.inOut" }; tl.set(yeni, { [yon]: m }, 0); tl.to(eski, { [yon]: -m, ...p }, t); ft(yeni, { [yon]: m }, { [yon]: 0, immediateRender: false, ...p }, t); };
// nesnenin içinden geç: (x,y) sahnedeki nokta kare ortasına gelir ve büyür; o nokta yeni sahnenin zemin renginde olmalı
const icinden = (kam, t, x, y, olcek = 11, sure = .42) => tl.to(kam, { scale: olcek, x: 540 - olcek * x, y: 960 - olcek * y, duration: sure, ease: "power3.in" }, t);
// yeni sahne bir noktadan daire olarak açılır
const ac = (yeni, t, x = 50, y = 50, sure = .24) => ft(yeni, { clipPath: `circle(0% at ${x}% ${y}%)` }, { clipPath: `circle(120% at ${x}% ${y}%)`, duration: sure, ease: "power2.in" }, t);
// kamera otururken hafif geri çekilir (sahne girişi)
const otur = (kam, t, s = 1.12, sure = .5) => ft(kam, { scale: s, x: 540 * (1 - s), y: 960 * (1 - s) }, { scale: 1, x: 0, y: 0, duration: sure, ease: "expo.out" }, t);
// sahne içi sert kesme: (x,y) noktası ekranda (540, ey) olur; uzun sahnede kadrajı değiştirir (3 sn kuralı)
const yakin = (kam, t, x, y, olcek = 1.8, ey = 800) => tl.set(kam, { scale: olcek, x: 540 - olcek * x, y: ey - olcek * y }, t);
// altta kayan desen
document.querySelectorAll(".ds").forEach((e, i) => ft(e, { x: i % 2 ? -130 : 0 }, { x: i % 2 ? 0 : -130, duration: SON, ease: "none" }, 0));
