// qc_page.mjs <demo>: every caption page inside the safe zone (x 60..950, y <= 1574), end card fully shown for >= 2 s at the end
const { openDemo, closeServer } = await import(process.env.OPUSCAR_PAGE || '/tmp/opuscar-src/lemo-opuscar/core/render/page.mjs');
const dir = process.argv[2]; const { browser, page } = await openDemo(dir, { w: 1080, h: 1920 });
const pages = await page.evaluate(() => window.__pages), dur = await page.evaluate(() => window.DUR), cta = await page.evaluate(() => window.__ctaStart);
const bad = [];
for (const [s, e, text] of pages) for (const f of [.15, .5, .95]) {
  const b = await page.evaluate(t => (window.render(t), window.__cap), s + (e - s) * f);
  if (!b) { bad.push(`no caption at ${text}`); continue; }
  if (b.x0 < 60 || b.x1 > 950 || b.y1 > 1574 || b.y0 < 170) bad.push(`${text}: ${b.x0.toFixed(0)}..${b.x1.toFixed(0)} y ${b.y0.toFixed(0)}..${b.y1.toFixed(0)}`);
}
const endFull = await page.evaluate(t => (window.render(t), window.__end), cta + .5);
const endLen = dur - cta;
console.log(JSON.stringify({ pages: pages.length, caption_problems: bad, end_card_full_at: endFull >= .99, end_card_seconds: +endLen.toFixed(2) }));
await browser.close(); closeServer(); process.exit(0);
