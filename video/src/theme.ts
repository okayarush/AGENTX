import timeline from './timeline.json';

export const TIMELINE = timeline;
export const FPS = timeline.fps;
export const C = {obsidian: '#08090C', white: '#FFFFFF', crimson: '#E54848', slate: '#9296A0'};
export const FONT = '-apple-system, BlinkMacSystemFont, "SF Pro Display", "Helvetica Neue", sans-serif';
export const MONO = 'ui-monospace, "SF Mono", Menlo, monospace';
export const ACTS = timeline.acts.map((a, i, all) => ({...a, from: all.slice(0, i).reduce((n, x) => n + x.frames, 0)}));
export const DURATION = ACTS.reduce((n, a) => n + a.frames, 0);
