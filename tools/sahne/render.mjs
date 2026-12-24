// Kare kare, belirlenimci sahne kaydı: sayfadaki window.draw(t) çağrılır, kareler ffmpeg'e akar.
//   node render.mjs --sayfa foto25d.html --veri ornek.json --sure 6 --out cikti.mp4 [--boyut 1080x1920] [--fps 30] [--kare 1.5 (tek kare png)] [--buyut 1080x1920]
// --kok: sayfanın dosya okuyabileceği klasör (varsayılan: bu klasör). Telemetri yok, dışarı istek yok.
import { createRequire } from "node:module";
import { createServer } from "node:http";
import { spawn } from "node:child_process";
import { readFileSync, writeFileSync, existsSync, statSync } from "node:fs";
import { dirname, extname, join, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";
const a = {}; process.argv.slice(2).forEach((x, i, v) => { if (x.startsWith("--")) a[x.slice(2)] = v[i + 1]; });
const kok = resolve(a.kok || dirname(fileURLToPath(import.meta.url)));
const [W, H] = (a.boyut || "1080x1920").split("x").map(Number), fps = +(a.fps || 30);
const mime = { ".html": "text/html", ".js": "text/javascript", ".mjs": "text/javascript", ".json": "application/json", ".png": "image/png", ".jpg": "image/jpeg", ".svg": "image/svg+xml", ".ttf": "font/ttf", ".glb": "model/gltf-binary", ".gltf": "model/gltf+json" };
const srv = createServer((q, r) => {
  const f = resolve(join(kok, decodeURIComponent(q.url.split("?")[0])));
  if (!f.startsWith(kok + sep) || !existsSync(f) || !statSync(f).isFile()) { r.writeHead(404); return r.end(); }
  r.writeHead(200, { "content-type": mime[extname(f)] || "application/octet-stream" }); r.end(readFileSync(f));
}).listen(0, "127.0.0.1"); await new Promise((o) => srv.on("listening", o));
let pw; try { pw = await import("playwright"); } catch { pw = createRequire("/opt/node22/lib/node_modules/")("playwright"); }
const b = await pw.chromium.launch({ args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
const p = await b.newPage({ viewport: { width: W, height: H } });
// sayfa ya da dosya hatasında bekleme: hemen, nedeniyle dur
const dur = async (m) => { console.error("HATA:", m); await b.close(); process.exit(1); };
p.on("pageerror", (e) => dur(e.message)); p.on("response", (r) => r.status() === 404 && !r.url().endsWith("favicon.ico") && dur("dosya yok: " + new URL(r.url()).pathname));
await p.goto(`http://127.0.0.1:${srv.address().port}/${a.sayfa}?veri=${encodeURIComponent(a.veri || "")}&w=${W}&h=${H}`);
await p.waitForFunction(() => window.hazir === true, null, { timeout: 90000 });
const t0 = Date.now();
if (a.kare) { await p.evaluate((t) => window.draw(t), +a.kare); writeFileSync(a.out, await p.screenshot({ type: "png" })); }
else {
  const N = Math.round(+a.sure * fps);
  const ff = spawn("ffmpeg", ["-y", "-loglevel", "error", "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", fps, "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", ...(a.buyut ? ["-vf", `scale=${a.buyut.replace("x", ":")}:flags=lanczos`] : []), "-r", fps, a.out], { stdio: ["pipe", "inherit", "inherit"] });
  for (let i = 0; i < N; i++) {
    await p.evaluate((t) => window.draw(t), i / fps);
    if (!ff.stdin.write(await p.screenshot({ type: "jpeg", quality: 93 }))) await new Promise((o) => ff.stdin.once("drain", o));
  }
  ff.stdin.end(); await new Promise((o) => ff.on("close", o));
  console.log(`${N} kare, ${((Date.now() - t0) / 1000).toFixed(0)} sn`);
}
await b.close(); srv.close();
