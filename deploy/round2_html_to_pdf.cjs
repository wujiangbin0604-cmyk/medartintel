const { chromium } = require("D:/MedArtIntel_V7/web/frontend/node_modules/playwright");
const path = require("path");
(async () => {
  const browser = await chromium.launch({ headless: true, channel: "chrome", args: ["--allow-file-access-from-files"] });
  try {
    const page = await browser.newPage({ viewport: { width: 1240, height: 1754 }, deviceScaleFactor: 1 });
    const html = "file:///D:/MedArtIntel_V7/paper/final/__round2_render.html";
    await page.goto(html, { waitUntil: "networkidle" });
    await page.evaluate(async () => {
      await Promise.all(Array.from(document.images).map(img => img.complete ? Promise.resolve() : new Promise(resolve => { img.onload = resolve; img.onerror = resolve; })));
    });
    const imageStatus = await page.locator("img").evaluateAll(xs => xs.map(x => ({alt:x.alt,ok:x.naturalWidth>0,width:x.naturalWidth})));
    const bad = imageStatus.filter(x => !x.ok);
    if (bad.length) throw new Error("Unloaded paper figures: " + JSON.stringify(bad));
    await page.pdf({
      path: "D:/MedArtIntel_V7/paper/final/MedArtIntel_V7_RL_ECG_Agent_Research.pdf",
      format: "A4", printBackground: true, preferCSSPageSize: true,
      displayHeaderFooter: true, headerTemplate: "<div></div>",
      footerTemplate: "<div style='font-size:8px;width:100%;text-align:center;color:#64748B'><span class='pageNumber'></span> / <span class='totalPages'></span></div>",
      margin: {top:"19mm",right:"18mm",bottom:"20mm",left:"18mm"}
    });
    console.log(JSON.stringify({pdf:"D:/MedArtIntel_V7/paper/final/MedArtIntel_V7_RL_ECG_Agent_Research.pdf",images:imageStatus.length,imageStatus},null,2));
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exit(1); });

