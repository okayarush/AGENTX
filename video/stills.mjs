// Render chosen frames: node stills.mjs [frame ...]
import {bundle} from '@remotion/bundler';
import {renderStill, selectComposition} from '@remotion/renderer';
import {join, resolve} from 'node:path';
import {homedir} from 'node:os';

const browserExecutable = process.env.CHROME || join(homedir(), 'Library/Caches/ms-playwright/chromium-1194/chrome-mac/Chromium.app/Contents/MacOS/Chromium');
const DEFAULT = [300, 580, 1190, 1750, 1990, 2290, 2780, 2920, 3025, 3410, 3935, 4150, 4300, 4850, 5210, 5380];
const frames = process.argv.slice(2).map(Number);
const serveUrl = await bundle({entryPoint: resolve('src/index.ts'), publicDir: resolve('public')});
const opts = {serveUrl, browserExecutable, chromeMode: 'chrome-for-testing'};
const composition = await selectComposition({...opts, id: 'Film'});
for (const frame of frames.length ? frames : DEFAULT) {
  await renderStill({...opts, composition, frame, output: resolve(`out/stills/f${String(frame).padStart(4, '0')}.png`), overwrite: true});
  console.log('frame', frame);
}
