// Contact sheets of the rendered stills: node sheet.mjs
import {chromium} from 'playwright';
import {readFileSync, readdirSync} from 'node:fs';
const files = readdirSync('out/stills').filter((f) => f.endsWith('.png')).sort();
const browser = await chromium.launch({channel: 'chromium'});
const page = await browser.newPage({viewport: {width: 1940, height: 800}});
for (let s = 0; s * 8 < files.length; s += 1) {
  const cells = files.slice(s * 8, s * 8 + 8).map((f) => `<figure><img src="data:image/png;base64,${readFileSync('out/stills/' + f).toString('base64')}"><figcaption>${f.slice(0, 5)} · ${(+f.slice(1, 5) / 30).toFixed(1)}s</figcaption></figure>`).join('');
  await page.setContent(`<style>body{margin:0;background:#555;display:grid;grid-template-columns:1fr 1fr;gap:10px;padding:5px}figure{margin:0;position:relative}img{width:100%;display:block}figcaption{position:absolute;left:0;bottom:0;background:#ff0;color:#000;font:14px monospace;padding:1px 6px}</style>${cells}`);
  await page.screenshot({path: `out/sheet${s + 1}.png`, fullPage: true});
}
await browser.close();
