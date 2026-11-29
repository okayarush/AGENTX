import {AbsoluteFill, Img, useCurrentFrame} from 'remotion';
import {appFrame, AppShot, focus, H, Key, stateAt, viewAt, W, wordAt} from '../AppShot';
import {commitWord, RUNS, STATES} from '../data';
import {Captions, Grid, mix, Note, ramp, Scrim, Tag, window_} from '../kit';
import {C, MONO, TIMELINE} from '../theme';

export const T4 = TIMELINE.act4Words;
const st = STATES.truth;
const wide = {s: 0.64, x: 960, y: 450};
const KEYS: Key[] = [
  [0, wide], [310, focus(st[7].results, 0.94, 960, 450)], [432, focus(st[9].searchbar, 1.12, 960, 420)],
  [560, wide], [640, focus(st[10].results, 0.86, 960, 450)], [740, wide],
];

const Confidence = () => {
  const f = useCurrentFrame();
  const steps = RUNS.truth.steps;
  const x = (i: number) => 330 + i * 84, y = (c: number) => 905 - c * 92;
  const word = wordAt(f, T4);
  const pts = steps.slice(0, word).map((s, i) => `${x(i)},${y(s.confidence)}`).join(' ');
  return (
    <svg width={1920} height={1080} style={{position: 'absolute', opacity: window_(f, 300, 935, 20)}}>
      <line x1="330" x2={x(steps.length - 1)} y1={y(0)} y2={y(0)} stroke="rgba(255,255,255,.14)" />
      <polyline points={pts} fill="none" stroke={C.white} strokeWidth="3" strokeLinejoin="round" />
      {steps.slice(0, word).map((s, i) => i >= 6 && (
        <g key={i}><circle cx={x(i)} cy={y(s.confidence)} r="6" fill={s.confidence === 0 ? C.crimson : C.white} />
          <text x={x(i)} y={y(s.confidence) - 15} textAnchor="middle" fontFamily={MONO} fontSize="19" fill={s.confidence === 0 ? C.crimson : C.white}>{s.confidence.toFixed(2)}</text></g>
      ))}
      <text x="60" y="866" fontFamily={MONO} fontSize="17" letterSpacing="2" fill={C.white}>CONFIDENCE</text>
      <text x="60" y="892" fontFamily={MONO} fontSize="14" fill={C.slate}>telemetry · commits are</text>
      <text x="60" y="912" fontFamily={MONO} fontSize="14" fill={C.slate}>rule-gated</text>
    </svg>
  );
};

export const Act4 = () => {
  const f = useCurrentFrame();
  const run = RUNS.truth;
  const view = viewAt(f, KEYS);
  const state = stateAt('truth', f, T4);
  const word = wordAt(f, T4);
  const committed = commitWord('truth');
  const eclipse = ramp(f, T4[7], T4[7] + 12) * (1 - ramp(f, T4[9] - 4, T4[9] + 22));
  const blade = ramp(f, T4[9], T4[9] + 14);
  const gate = ramp(f, T4[6] + 14, T4[6] + 40) * (1 - ramp(f, T4[committed - 1], T4[committed - 1] + 20));
  const flood = window_(f, T4[committed - 1], T4[committed - 1] + 60, 10);
  const statement = ramp(f, 932, 956);
  const held = state.cards[0];
  const colour = state.slots.colour;
  return (
    <AbsoluteFill>
      <Grid opacity={1 - eclipse} />
      <AppShot run="truth" times={T4} view={view} filter={`saturate(${1 - 0.95 * eclipse}) brightness(${1 - 0.72 * eclipse})`} opacity={1 - 0.94 * statement}>
        {/* during the eclipse only the correction words keep their light */}
        {eclipse > 0 && state.words.slice(7, 9).map((b, i) => (
          <div key={i} style={{position: 'absolute', left: b.x - 6, top: b.y - 4, width: b.w + 12, height: b.h + 8, overflow: 'hidden', borderRadius: 10, opacity: eclipse, boxShadow: `0 0 70px 14px rgba(229,72,72,.55)`}}>
            <Img src={appFrame('truth', f, T4)} style={{position: 'absolute', left: -(b.x - 6), top: -(b.y - 4), width: W, height: H}} />
          </div>
        ))}
        {gate > 0 && word >= 7 && held && (
          <div style={{position: 'absolute', left: held.x + held.w + 14, top: held.y - 14, width: 6, height: held.h + 28, borderRadius: 4, background: C.white, opacity: gate, boxShadow: `0 0 40px 8px rgba(229,72,72,.85)`}} />
        )}
        {blade > 0 && f < T4[committed - 1] && (
          <div style={{position: 'absolute', left: colour.x - 70, top: colour.y + colour.h / 2, width: (colour.w + 140) * blade, height: 5, rotate: '-24deg', background: `linear-gradient(90deg, transparent, ${C.crimson} 30%, #fff)`, boxShadow: `0 0 34px ${C.crimson}`, opacity: 1 - ramp(f, T4[9] + 50, T4[9] + 80)}} />
        )}
      </AppShot>
      <AbsoluteFill style={{background: 'radial-gradient(60% 55% at 50% 45%, rgba(255,235,235,.55), rgba(229,72,72,.16) 45%, transparent 75%)', mixBlendMode: 'screen', opacity: flood * 0.8}} />
      <Scrim bottom={360} />
      <Confidence />
      <Tag at={T4[6] + 12} until={T4[7]} text="SEARCH · ONE CANDIDATE" sub={`${run.steps[6].candidate_ids[0]} · held, not committed`} />
      <Tag at={T4[8] + 4} until={T4[9]} text="CORRECTION DETECTED" sub="cue: “no wait”" hot />
      <Tag at={T4[9] + 6} until={T4[9] + 80} text="PREVIOUS INTENT INVALIDATED" sub="colour: black" hot />
      <Tag row={1} at={T4[9] + 20} until={T4[committed - 1]} text="NEW CONSTRAINT: WHITE" sub={`second search → ${run.steps[9].candidate_ids[0]}`} />
      <Tag at={T4[committed - 1]} until={930} text={`COMMIT ${run.finish.final_id}`} sub="2 words early · black never committed" hot />
      <Note text="real app · playback paced for narration · local search" />
      {statement > 0 && (
        <AbsoluteFill style={{justifyContent: 'center', alignItems: 'center', opacity: statement, fontSize: 106, fontWeight: 700, letterSpacing: '-0.02em', lineHeight: 1.25}}>
          <div>IT HAD AN ANSWER.</div>
          <div style={{color: C.crimson, opacity: ramp(f, 968, 990), translate: `0px ${mix(20, 0, ramp(f, 968, 990))}px`}}>IT DIDN’T TAKE IT.</div>
        </AbsoluteFill>
      )}
      <Captions act={4} />
    </AbsoluteFill>
  );
};
