// Ortak yardımcılar: veri, yazı katmanı, yumuşatma. Bütün sayfalar window.hazir=true yapar ve window.draw(t) sunar.
const q = new URLSearchParams(location.search);
export const W = +(q.get("w") || 1080), H = +(q.get("h") || 1920);
export const veri = await (await fetch("/" + q.get("veri"))).json();
export const sik = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const yum = (x) => { x = sik(x); return x * x * (3 - 2 * x); };
export const cik = (x) => 1 - Math.pow(1 - sik(x), 3);
export const zip = (x) => { x = sik(x); return Math.max(0, 1 + 2.7 * Math.pow(x - 1, 3) + 1.7 * Math.pow(x - 1, 2)); };
export const ara = (a, b, k) => Array.isArray(a) ? a.map((v, i) => v + (b[i] - v) * k) : a + (b - a) * k;
document.body.style.cssText = `margin:0;width:${W}px;height:${H}px;overflow:hidden;background:${veri.zemin_rengi || "#111"}`;
const st = document.createElement("style");
st.textContent = `@font-face{font-family:Baslik;src:url("/${veri.yazi_tipi || "varlik/yazi.ttf"}")}
canvas{position:absolute;inset:0}.yz{position:absolute;left:6%;right:6%;text-align:center;font-family:Baslik,sans-serif;line-height:1.05;white-space:pre-line;will-change:transform}`;
document.head.append(st);
// yazilar: [{t, bit, metin, y (0-1), boyut, renk, zemin}] — ekrana zıplayarak girer
const yz = (veri.yazilar || []).map((y) => {
  const d = document.createElement("div"); d.className = "yz"; const s = document.createElement("span"); s.textContent = y.metin;
  s.style.cssText = `font-size:${y.boyut || 110}px;color:${y.renk || "#fff"};${y.zemin ? `background:${y.zemin};padding:.12em .3em;box-decoration-break:clone;-webkit-box-decoration-break:clone` : "text-shadow:0 6px 0 rgba(0,0,0,.55),0 0 26px rgba(0,0,0,.6)"}`;
  d.style.top = (y.y ?? 0.13) * 100 + "%"; d.style.zIndex = 5; d.append(s); document.body.append(d); return [y, d];
});
export function yazilar(t) { for (const [y, d] of yz) { const on = t >= y.t && t < y.bit; d.style.display = on ? "" : "none"; if (on) d.style.transform = `scale(${0.6 + 0.4 * zip((t - y.t) / 0.22)}) rotate(${y.egim || 0}deg)`; } }
export const cekim = (l, t) => { let i = 0; while (i + 1 < l.length && t >= l[i + 1].t) i++; const c = l[i], s = i + 1 < l.length ? l[i + 1].t : veri.sure; return [c, sik((t - c.t) / (s - c.t)), i]; };
await document.fonts.load("40px Baslik");
