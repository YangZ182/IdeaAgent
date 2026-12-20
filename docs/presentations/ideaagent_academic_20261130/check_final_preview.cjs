const { chromium } = require('C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1123-915-0_26.1123.915.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules/playwright');
const fs = require('fs');
const path = require('path');
(async () => {
  const out = path.join(__dirname, 'validation', 'final-browser');
  fs.mkdirSync(out, { recursive: true });
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  const checks = [];
  for (let i = 1; i <= 20; i++) {
    await page.goto(`http://127.0.0.1:6060/final_preview.html?slide=${i}`, { waitUntil: 'networkidle' });
    await page.waitForFunction(() => Array.from(document.images).every(x => x.complete && x.naturalWidth > 0));
    const check = await page.evaluate(() => {
      const box = document.querySelector('.slide').getBoundingClientRect();
      return { images: document.images.length, loaded: document.images[0].naturalWidth > 0, width: box.width, height: box.height };
    });
    await page.screenshot({ path: path.join(out, `slide-${String(i).padStart(2, '0')}.png`) });
    checks.push({ slide: i, ...check });
  }
  fs.writeFileSync(path.join(out, 'checks.json'), JSON.stringify({ browser: 'installed Microsoft Edge', checks }, null, 2));
  console.log(JSON.stringify({ screenshots: checks.length, allLoaded: checks.every(c => c.loaded && c.width === 1280 && c.height === 720) }));
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
