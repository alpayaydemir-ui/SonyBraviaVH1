// Three.js trial (Dec 2026): render a 3D scene of venus.html to a square MP4 clip for the
// Shorts pipeline (shorts/plan.json "clips": ["local:<name>"], assets/clips/<name>.mp4+.json).
//
//   cd tools/three3d && npm ci
//   node render.mjs --scene orbit --seconds 11 --out ../../assets/clips/venus-orbit.mp4
//
// Headless Chromium (Playwright, SwiftShader WebGL) draws each frame at a fixed time
// (window.draw(t)), so the clip is exact and independent of render speed. 1200x1200,
// 30 fps: the Shorts pipeline crops a slowly panning 1080x1080 window out of it.
import { createRequire } from "node:module";
import { spawn } from "node:child_process";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, extname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "../..");
const TEXTURE_URL = "https://assets.science.nasa.gov/content/dam/science/cds/3d/resources/image/venus/Venus.jpg";
const texture = join(here, "node_modules", ".venus.jpg");  // NASA/JPL, public domain; not committed

const args = Object.fromEntries(process.argv.slice(2).join(" ").split("--").filter(Boolean)
  .map((a) => a.trim().split(/\s+/)).map(([k, ...v]) => [k, v.join(" ")]));
const sceneName = args.scene || "spin", seconds = Number(args.seconds || 11), fps = 30;
const out = resolve(args.out || `venus-${sceneName}.mp4`);

let playwright;
try { playwright = await import("playwright"); } catch {
  playwright = createRequire("/opt/node22/lib/node_modules/")("playwright");
}

if (!existsSync(texture)) {
  const res = await fetch(TEXTURE_URL);
  if (!res.ok) throw new Error(`texture HTTP ${res.status}`);
  writeFileSync(texture, Buffer.from(await res.arrayBuffer()));
}

const types = { ".html": "text/html", ".js": "text/javascript", ".ttf": "font/ttf", ".jpg": "image/jpeg" };
const browser = await playwright.chromium.launch({
  args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"],
});
const page = await browser.newPage({ viewport: { width: 1200, height: 1200 } });
page.on("pageerror", (e) => console.error("page error:", e.message));
await page.route("http://clip.local/**", (route) => {
  const path = decodeURIComponent(new URL(route.request().url()).pathname);
  const file = path === "/venus.jpg" ? texture : path === "/" ? join(here, "venus.html") : join(root, path);
  if (!file.startsWith(root) || !existsSync(file)) return route.fulfill({ status: 404 });
  return route.fulfill({ body: readFileSync(file), contentType: types[extname(file)] || "application/octet-stream" });
});
await page.goto(`http://clip.local/?scene=${sceneName}`);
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
