import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {RUNS} from '../data';
import {arcY, Captions, Grid, Horizon, mix, ramp, wordX} from '../kit';
import {SentenceTiles} from '../Tiles';
import {C, MONO, TIMELINE} from '../theme';

export const Act2 = () => {
  const f = useCurrentFrame();
  const run = RUNS.intelligence;
  const n = run.words.length;
  const {firstWord, perWord} = TIMELINE.act2;
  const shown = Math.max(0, Math.min(n, (f - firstWord) / perWord + 0.2));
  const END = firstWord + n * perWord + 20;
  const fired = Array.from({length: run.baseline.searches}, (_, i) => ramp(f, END + i * 9, END + i * 9 + 14));
  const count = fired.filter((p) => p > 0).length;
  const shatter = ramp(f, 625, 750, (t) => t * t);
  return (
    <AbsoluteFill style={{filter: `saturate(${mix(0.15, 1, shatter)})`}}>
      <Grid />
      <div style={{opacity: 1 - shatter}}>
        <Horizon top={720} light={0.35} cold n={n} shown={shown} post={ramp(f, 40, 70)} />
        {fired.map((p, i) => p > 0 && (
          <div key={i} style={{position: 'absolute', left: wordX(n, n) + 22, top: arcY(wordX(n, n), 720) - 36 - i * 34, opacity: p, translate: `${(1 - p) * 40}px 0px`, fontFamily: MONO, fontSize: 17, color: C.white, display: 'flex', gap: 10, alignItems: 'center'}}>
            <span style={{width: 12, height: 12, borderRadius: 6, background: C.slate}} />search {i + 1}
          </div>
        ))}
        <div style={{position: 'absolute', left: 160, top: 90, fontFamily: MONO, letterSpacing: '.16em', fontSize: 20, color: C.slate, opacity: ramp(f, 20, 50)}}>
          BASELINE AGENT · evaluate.py · request dev-0001
          <div style={{marginTop: 22, fontSize: 78, color: count ? C.white : C.slate, letterSpacing: '.04em'}}>SEARCHES {count}</div>
          <div style={{marginTop: 8, opacity: ramp(f, END + 50, END + 66), color: C.white}}>{run.baseline.searches} searches, all after the last word</div>
        </div>
        <div style={{position: 'absolute', left: 160, top: 360, width: 1600, height: 190, border: '1.5px solid rgba(255,255,255,.2)', borderRadius: 14, background: 'rgba(255,255,255,.03)'}} />
      </div>
      <SentenceTiles shatter={shatter} shown={shown} />
      <Captions act={2} />
    </AbsoluteFill>
  );
};
