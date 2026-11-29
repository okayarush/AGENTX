// The real app, from capture/capture.mjs, framed by a virtual camera.
import React from 'react';
import {Img, staticFile, useCurrentFrame} from 'remotion';
import meta from '../data/capture-meta.json';
import {Box, RunKey, RUNS, STATES} from './data';
import {mix, ramp} from './kit';
import {C} from './theme';

export const W = 1764, H = 1010;
/** which captured state is on screen: times[i] is the frame word i+1 arrives */
export const wordAt = (f: number, times: number[]) => times.filter((t) => f >= t).length;

/** the recorded frame of the app for this moment: word number + frames since it arrived */
export const appFrame = (run: RunKey, f: number, times: number[]) => {
  const i = wordAt(f, times);
  const age = i ? Math.min(meta.framesPerWord - 1, Math.floor(f - times[i - 1])) : 0;
  const pad = (n: number) => String(n).padStart(2, '0');
  return staticFile(`app/${run}/${pad(i)}_${pad(age)}.jpg`);
};

/** A thread of light from each word to the slot it just changed (positions from the capture). */
const Threads: React.FC<{run: RunKey; times: number[]}> = ({run, times}) => {
  const f = useCurrentFrame();
  return (
    <svg width={W} height={H} style={{position: 'absolute', inset: 0, overflow: 'visible'}}>
      {times.map((t, i) => {
        const age = f - t;
        if (age < 3 || age > 40) return null;
        const state = STATES[run][i + 1], word = state.words[i];
        return RUNS[run].steps[i].changed_slots.map((k) => {
          const slot = state.slots[k];
          const x1 = word.x + word.w / 2, y1 = word.y + word.h - 4, x2 = slot.x + slot.w / 2, y2 = slot.y + 3;
          const d = `M${x1} ${y1} C${x1} ${y1 + 70} ${x2} ${y2 - 70} ${x2} ${y2}`;
          const draw = ramp(age, 3, 16);
          const line = {d, fill: 'none', pathLength: 1, strokeDasharray: '1', strokeDashoffset: 1 - draw, strokeLinecap: 'round' as const};
          return (
            <g key={`${i}-${k}`} opacity={1 - ramp(age, 26, 40)}>
              <path {...line} stroke={C.crimson} strokeWidth="14" opacity=".55" style={{filter: 'blur(7px)'}} />
              <path {...line} stroke="#fff" strokeWidth="2.5" />
              <circle cx={x1} cy={y1} r="5" fill="#fff" />
              {draw > 0.97 && <circle cx={x2} cy={y2} r="8" fill="#fff" style={{filter: `drop-shadow(0 0 12px ${C.crimson})`}} />}
            </g>
          );
        });
      })}
    </svg>
  );
};

export type View = {s: number; x: number; y: number; rx?: number; ry?: number}; // scale, screen position of the window centre, tilt
export type Key = [frame: number, view: View];
export const viewAt = (f: number, keys: Key[]): View => {
  let v = keys[0][1];
  for (let i = 1; i < keys.length; i += 1) {
    const [at, next] = keys[i];
    const t = ramp(f, at, at + 36);
    if (t > 0) v = {s: mix(v.s, next.s, t), x: mix(v.x, next.x, t), y: mix(v.y, next.y, t), rx: mix(v.rx ?? 0, next.rx ?? 0, t), ry: mix(v.ry ?? 0, next.ry ?? 0, t)};
  }
  return v;
};
/** a view that brings an element of the app towards the given screen point */
export const focus = (box: Box, s: number, tx = 960, ty = 450): View => ({s, x: tx - (box.x + box.w / 2 - W / 2) * s, y: ty - (box.y + box.h / 2 - H / 2) * s});

export const AppShot: React.FC<{run: RunKey; times: number[]; view: View; filter?: string; children?: React.ReactNode; opacity?: number}> = ({run, times, view, filter, children, opacity = 1}) => {
  const f = useCurrentFrame();
  return (
    <div style={{position: 'absolute', left: view.x - W / 2, top: view.y - H / 2, width: W, height: H, opacity, transform: `perspective(3200px) scale(${view.s}) rotateX(${view.rx ?? 0}deg) rotateY(${view.ry ?? 0}deg)`}}>
      <div style={{position: 'absolute', inset: 0, borderRadius: 50, boxShadow: '0 60px 160px rgba(0,0,0,.8), 0 0 120px rgba(229,72,72,.18)'}} />
      <div style={{position: 'absolute', inset: 0, filter}}>
        <Img src={appFrame(run, f, times)} style={{position: 'absolute', inset: 0, width: W, height: H, borderRadius: 50}} />
        <Threads run={run} times={times} />
      </div>
      {children}
    </div>
  );
};
export const stateAt = (run: RunKey, f: number, times: number[]) => STATES[run][wordAt(f, times)];
