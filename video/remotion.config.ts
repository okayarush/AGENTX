import {Config} from '@remotion/cli/config';
Config.setVideoImageFormat('jpeg');
Config.setJpegQuality(95);
Config.setChromeMode('chrome-for-testing');
import {homedir} from 'node:os';
import {join} from 'node:path';
// the Chromium that Playwright installed (see capture/)
Config.setBrowserExecutable(process.env.CHROME || join(homedir(), 'Library/Caches/ms-playwright/chromium-1194/chrome-mac/Chromium.app/Contents/MacOS/Chromium'));
