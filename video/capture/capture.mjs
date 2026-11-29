// Record the real app at 2x resolution: for every word, the app's own animations
// frozen by CDP and scrubbed one 30 fps frame at a time.
//   python3 demo_ui/server.py --port 8765   (in another terminal)
//   node video/capture/capture.mjs
// Writes video/public/app/<run>/NN.png and video/data/capture.json (element positions
// and the text the app showed after each word).
import { chromium } from 'playwright';
import { mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const FRAMES = 24; // 0.8 s covers the app's longest entrance animation
const URL_ = process.env.APP_URL || 'http://127.0.0.1:8765/';
const runs = JSON.parse(readFileSync(join(ROOT, 'data/runs.json'), 'utf8'));

// The window is 1764x1010; a viewport 40px larger renders it at exactly 1:1.
const browser = await chromium.launch({ channel: 'chromium' });
const page = await browser.newPage({ viewport: { width: 1804, height: 1050 }, deviceScaleFactor: 2 });
await page.clock.install(); // playback is paced by the capture, not by wall time
const online = async () => {
  for (let i = 0; i < 100; i += 1) {
    if (await page.evaluate(() => document.getElementById('systemText').textContent === 'System Online' && document.querySelectorAll('#presets .menu-item').length > 0)) return;
    await page.waitForTimeout(100);
  }
  throw new Error('app did not come online');
};
const cdp = await page.context().newCDPSession(page);
await cdp.send('Animation.enable');
const animationRate = (playbackRate) => cdp.send('Animation.setPlaybackRate', { playbackRate });
const shown = async (expr) => {
  for (let i = 0; i < 200; i += 1) {
    if (await page.evaluate(expr)) return;
    await page.waitForTimeout(25);
  }
  throw new Error('app never reached: ' + expr);
};
rmSync(join(ROOT, 'public/app'), { recursive: true, force: true }); // regenerated below
const errors = [];
page.on('pageerror', (e) => errors.push(e.message));

const settle = async () => {
  await page.waitForTimeout(150);
  // finish every finite animation/transition so each frame is a settled state
  await page.evaluate(() => document.getAnimations().forEach((a) => {
    if (a.effect.getComputedTiming().iterations !== Infinity) a.finish();
    else { a.pause(); a.currentTime = 0; }
  }));
  await page.waitForTimeout(80);
};

const readState = () => page.evaluate(() => {
  const win = document.getElementById('window').getBoundingClientRect();
  const box = (e) => { const r = e.getBoundingClientRect(); return { x: r.x - win.x, y: r.y - win.y, w: r.width, h: r.height }; };
  const text = (id) => document.getElementById(id).textContent;
  return {
    heading: text('heading'), resultsTitle: text('resultsTitle'), resultsSub: text('resultsSub'),
    badge: text('bannerBadge'), banner: text('bannerText'),
    searchbar: box(document.getElementById('searchbar')),
    results: box(document.querySelector('.results')),
    slots: Object.fromEntries([...document.querySelectorAll('.slot')].map((e) => [e.dataset.slot, { ...box(e), value: e.querySelector('.slot-value').textContent }])),
    words: [...document.querySelectorAll('.qw')].map((e) => ({ ...box(e), text: e.textContent })),
    cards: [...document.querySelectorAll('.card[data-id]')].map((e) => ({ ...box(e), id: e.dataset.id })),
  };
});

const output = {};
for (const [key, run] of Object.entries(runs)) {
  const dir = join(ROOT, 'public/app', key);
  mkdirSync(dir, { recursive: true });
  await page.goto(URL_);
  await online();
  await page.clock.pauseAt((await page.evaluate(() => Date.now())) + 1000); // time now moves only via runFor
  const pad = (n) => String(n).padStart(2, '0');
  const clipShot = async (word, frame) => {
    const win = await page.locator('#window').boundingBox();
    await page.screenshot({ path: join(dir, `${pad(word)}_${pad(frame)}.jpg`), type: 'jpeg', quality: 93, clip: win });
  };
  // put every running animation at the same moment, as it would look t ms after the word
  const scrub = (t) => page.evaluate((ms) => document.getAnimations().forEach((a) => {
    const looping = a.effect.getComputedTiming().iterations === Infinity;
    a.pause(); a.currentTime = looping ? 0 : ms;
  }), t);
  await animationRate(1);
  // state 0 is the untouched app, so no frame reveals words before they are streamed
  await settle();
  const states = [await readState()];
  await clipShot(0, 0);
  await animationRate(0); // nothing advances unless scrubbed
  const preset = { intelligence: 'plain', timing: 'hinglish' }[key];
  if (!preset) await page.fill('#queryInput', run.words.join(' '));
  for (let i = 1; i <= run.words.length; i += 1) {
    const done = page.waitForResponse((r) => r.url().endsWith(i === run.words.length ? '/api/session/finish' : '/api/session/step'));
    if (i > 1) {
      // advance the app's own playback timer by exactly one word (it waits longer after a commit)
      await page.clock.runFor(run.steps[i - 2].commit ? 1200 : 700);
    } else if (preset) {
      await page.click('#btnExamples');
      await page.click(`#presets .menu-item[data-key="${preset}"]`);
    } else {
      await page.click('#btnPlay');
    }
    await done;
    await shown(i === run.words.length
      ? `document.getElementById('heading').textContent === 'Request complete'`
      : `document.querySelectorAll('.qw').length === ${i}`);
    await page.mouse.move(2, 2);
    for (let f = 0; f < FRAMES; f += 1) {
      await scrub((f * 1000) / 30);
      await clipShot(i, f);
    }
    await settle();
    const state = await readState();
    // the app must show exactly the words and candidates the exported trace says it should
    if (state.words.length !== i) throw new Error(`${key} word ${i}: app shows ${state.words.length} words`);
    const expected = run.steps[i - 1].candidate_ids;
    if (i < run.words.length && expected.length && !expected.includes(state.cards[0]?.id)) throw new Error(`${key} word ${i}: card ${state.cards[0]?.id} not in ${expected}`);
    states.push(state);
  }
  const last = states.at(-1);
  if (last.cards[0]?.id !== run.finish.final_id) throw new Error(`${key}: final card ${last.cards[0]?.id} != ${run.finish.final_id}`);
  output[key] = states;
  console.log(key, 'captured', states.length, 'states · final', last.cards[0].id, '·', last.banner);
}
if (errors.length) throw new Error(errors.join('; '));
writeFileSync(join(ROOT, 'data/capture.json'), JSON.stringify(output, null, 1));
writeFileSync(join(ROOT, 'data/capture-meta.json'), JSON.stringify({ framesPerWord: FRAMES }));
await browser.close();
