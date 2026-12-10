// Shared bits of the Three.js clip pages (render.mjs serves them; ?scene=&w=&h=).
// Layout rules: square clips (Shorts, 1200x1200) keep text out of the top 200 px and inside
// x 160–1040; wide clips (long videos, 1920x1080) keep text out of the top-left brand/#N
// corner and above the 8 px progress bar.
import * as THREE from "/tools/three3d/node_modules/three/build/three.module.js";

export { THREE };
export const params = new URLSearchParams(location.search);
export const W = Number(params.get("w") || 1200), H = Number(params.get("h") || 1200);
export const WIDE = W > H;
export const scene = params.get("scene");

export function setup({ fov = 36, bg = "#03040a" } = {}) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(1);
  renderer.setSize(W, H);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  document.body.style.cssText = `margin:0;width:${W}px;height:${H}px;overflow:hidden;background:${bg}`;
  document.body.prepend(renderer.domElement);
  const world = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(fov, W / H, 0.05, 2000);
  return { renderer, world, camera };
}

// deterministic random (no Math.random: frames must be identical between runs)
export function rng(seed = 7) {
  let s = seed;
  return () => (s = (s * 16807) % 2147483647) / 2147483647;
}

export function stars(n, r) {
  const rnd = rng(7), pos = [];
  for (let i = 0; i < n; i++) {
    const u = rnd() * 2 - 1, a = rnd() * Math.PI * 2, q = Math.sqrt(1 - u * u);
    pos.push(r * q * Math.cos(a), r * u, r * q * Math.sin(a));
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  return new THREE.Points(g, new THREE.PointsMaterial({ color: 0xbfc8ff, size: 1.4, sizeAttenuation: false }));
}

export async function texture(name) {
  const t = await new THREE.TextureLoader().loadAsync(`/tex/${name}.jpg`);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 4;
  return t;
}

// HTML text layer
const css = document.createElement("style");
css.textContent = `
@font-face { font-family: SG; src: url("/assets/fonts/spacegrotesk/SpaceGrotesk[wght].ttf"); font-weight: 300 700; }
canvas { position: absolute; inset: 0; }
.t { position: absolute; font-family: SG, sans-serif; color: #fff; text-shadow: 0 3px 14px #000, 0 0 4px #000;
     transition: none; white-space: pre-line; line-height: 1.15; }
.credit { position: absolute; font-family: SG, sans-serif; color: rgba(255,255,255,.78); font-size: ${WIDE ? 22 : 24}px;
          text-shadow: 0 2px 6px #000; text-align: right; }`;
document.head.append(css);

export function label(text, style = {}) {
  const el = document.createElement("div");
  el.className = "t";
  el.textContent = text;
  Object.assign(el.style, style);
  document.body.append(el);
  return el;
}

export function credit(text) {
  const el = document.createElement("div");
  el.className = "credit";
  el.textContent = text;
  // wide: bottom right like the photo credits; square: bottom centre inside x 160–1040
  Object.assign(el.style, WIDE ? { right: "70px", bottom: "34px" }
    : { left: "160px", right: "160px", bottom: "26px", textAlign: "center" });
  document.body.append(el);
  return el;
}

// a caption block: wide = lower centre band, square = bottom band (above the credit)
export function caption(style = {}) {
  return label("", Object.assign(WIDE
    ? { left: "240px", right: "240px", bottom: "90px", textAlign: "center", fontSize: "54px", fontWeight: 700 }
    : { left: "160px", right: "160px", bottom: "80px", textAlign: "center", fontSize: "50px", fontWeight: 700 },
  style));
}

export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const smooth = (x) => { x = clamp(x); return x * x * (3 - 2 * x); };
// opacity of something shown from a to b (fades 0.35 s)
export const show = (t, a, b = 1e9, f = 0.35) => clamp(Math.min((t - a) / f, (b - t) / f));

export function done(draw) {
  window.draw = draw;
  draw(0);
  window.ready = true;
}
