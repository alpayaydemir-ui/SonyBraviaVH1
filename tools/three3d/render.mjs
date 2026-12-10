// Three.js clips: render a scene of <page>.html to an MP4 clip, for Shorts (shorts/plan.json
// "clips": ["local:<name>"], square 1200x1200) and long videos (episode.json item "clip":
// "local:<name>", 1920x1080). Output: assets/clips/<name>.mp4 (+ a hand-written .json credit).
//
//   cd tools/three3d && npm ci
//   node render.mjs --scene orbit --seconds 11 --out ../../assets/clips/venus-orbit.mp4
//   node render.mjs --page eclipse --scene path --size 1920x1080 --seconds 12 --out ...
//
// Headless Chromium (Playwright, SwiftShader WebGL) draws each frame at a fixed time
// (window.draw(t)), so the clip is exact and independent of render speed. 30 fps; the
// Shorts pipeline crops a slowly panning 1080x1080 window out of a square clip. Pages get
// ?scene=&w=&h= and load NASA textures from /tex/<name>.jpg (downloaded here, not committed).
import { createRequire } from "node:module";
import { spawn } from "node:child_process";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, extname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "../..");
// NASA textures (public domain), downloaded on first use into node_modules (not committed)
const TEXTURES = {
  venus: "https://assets.science.nasa.gov/content/dam/science/cds/3d/resources/image/venus/Venus.jpg",
  // NASA SVS 3615 "Equirectangular Projected Earth" (Greg Shirah, NASA/GSFC SVS)
  earth: "https://svs.gsfc.nasa.gov/vis/a000000/a003600/a003615/earth_noClouds.0330.jpg",
  // NASA SVS 4720 "CGI Moon Kit" (LRO colour map)
  moon: "https://svs.gsfc.nasa.gov/vis/a000000/a004700/a004720/lroc_color_poles_1k.jpg",
};
async function textureFile(name) {
  const file = join(here, "node_modules", `.tex-${name}.jpg`);
  if (!existsSync(file)) {
    const res = await fetch(TEXTURES[name]);
    if (!res.ok) throw new Error(`texture ${name}: HTTP ${res.status}`);
    writeFileSync(file, Buffer.from(await res.arrayBuffer()));
  }
  return file;
}

const args = Object.fromEntries(process.argv.slice(2).join(" ").split("--").filter(Boolean)
  .map((a) => a.trim().split(/\s+/)).map(([k, ...v]) => [k, v.join(" ")]));
const pageName = args.page || "venus", sceneName = args.scene || "spin";
const seconds = Number(args.seconds || 11), fps = 30;
const [W, H] = (args.size || "1200x1200").split("x").map(Number);
const out = resolve(args.out || `${pageName}-${sceneName}.mp4`);

let playwright;
try { playwright = await import("playwright"); } catch {
  playwright = createRequire("/opt/node22/lib/node_modules/")("playwright");
}

const textures = {};
for (const name of Object.keys(TEXTURES)) textures[`/tex/${name}.jpg`] = await textureFile(name);
textures["/venus.jpg"] = textures["/tex/venus.jpg"];

const types = { ".html": "text/html", ".js": "text/javascript", ".ttf": "font/ttf", ".jpg": "image/jpeg" };
const browser = await playwright.chromium.launch({
  args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"],
});
const page = await browser.newPage({ viewport: { width: W, height: H } });
page.on("pageerror", (e) => console.error("page error:", e.message));
await page.route("http://clip.local/**", (route) => {
  const path = decodeURIComponent(new URL(route.request().url()).pathname);
  const file = textures[path] || (path === "/" ? join(here, `${pageName}.html`) : join(root, path));
  if (!file.startsWith(root) || !existsSync(file)) return route.fulfill({ status: 404 });
  return route.fulfill({ body: readFileSync(file), contentType: types[extname(file)] || "application/octet-stream" });
});
await page.goto(`http://clip.local/?scene=${sceneName}&w=${W}&h=${H}`);
await page.waitForFunction(() => window.ready === true, null, { timeout: 60000 });
await page.evaluate(() => document.fonts.ready);

const ff = spawn("ffmpeg", ["-v", "error", "-y", "-f", "image2pipe", "-framerate", String(fps), "-c:v", "mjpeg",
  "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "20", "-pix_fmt", "yuv420p",
  "-movflags", "+faststart", "-an", out], { stdio: ["pipe", "inherit", "inherit"] });
const frames = Math.round(seconds * fps);
for (let i = 0; i < frames; i++) {
  await page.evaluate((t) => window.draw(t), i / fps);
  const jpg = await page.screenshot({ type: "jpeg", quality: 95 });
  if (!ff.stdin.write(jpg)) await new Promise((r) => ff.stdin.once("drain", r));
}
ff.stdin.end();
await new Promise((r, j) => ff.on("close", (c) => (c ? j(new Error(`ffmpeg ${c}`)) : r())));
await browser.close();
console.log(`${out}: ${frames} frames`);
