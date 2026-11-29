import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {AppShot, wordAt} from '../AppShot';
import {commitWord, RUNS, rupees} from '../data';
import {Captions, glass, Grid, mix, Note, ramp, Tag, window_} from '../kit';
import {ProductArt} from '../ProductArt';
import {C, MONO, TIMELINE} from '../theme';

export const T5 = TIMELINE.act5Words;
const LANES = ['WAIT', 'SEARCH', 'REFINE', 'COMMIT'] as const;

/** per-word outcome, derived from the trace: search, cache refinement, commit, otherwise wait */
const outcome = (i: number) => {
  const run = RUNS.timing, s = run.steps[i], prev = run.steps[i - 1];
  if (s.commit) return 'COMMIT';
  if (s.searched_this_step) return 'SEARCH';
  if (prev && prev.candidate_ids.length > s.candidate_ids.length && s.candidate_ids.length) return 'REFINE';
  return 'WAIT';
};

export const Act5 = () => {
  const f = useCurrentFrame();
  const run = RUNS.timing;
  const word = wordAt(f, T5);
  const item = run.products[run.finish.final_id];
  const wrong = run.products[run.baseline.final_id];
  const spread = ramp(f, 585, 625);
  const versus = ramp(f, 760, 790);
  const done = commitWord('timing');
  return (
    <AbsoluteFill>
      <Grid />
      <div style={{opacity: 1 - spread}}>
        <AppShot run="timing" times={T5} view={{s: 0.62, x: 960, y: 408, rx: 3}} />
        <div style={{position: 'absolute', left: 300, top: 735, width: 1320}}>
          {LANES.map((lane) => (
            <div key={lane} style={{position: 'relative', height: 42, borderTop: '1px solid rgba(255,255,255,.1)'}}>
              <div style={{position: 'absolute', left: -170, top: 10, fontFamily: MONO, fontSize: 18, letterSpacing: '.2em', color: word && outcome(word - 1) === lane ? C.white : C.slate}}>{lane}</div>
              {run.steps.map((_, i) => i < word && outcome(i) === lane && (
                <div key={i} style={{position: 'absolute', left: i * 94 + 10, top: 9, width: 74, height: 24, borderRadius: 12, background: lane === 'COMMIT' ? C.white : lane === 'WAIT' ? 'rgba(255,255,255,.16)' : C.crimson, boxShadow: lane === 'WAIT' ? 'none' : `0 0 28px ${C.crimson}`, scale: String(mix(0.3, 1, ramp(f, T5[i], T5[i] + 10)))}} />
              ))}
            </div>
          ))}
        </div>
        <Tag at={T5[3]} until={T5[8]} text="“matlab” = I mean" sub="brand corrected: Horavo → Tikkra" hot />
        <Tag at={T5[8]} until={T5[10]} text="“bhura” = brown" sub="word 9 · search · 2 candidates" />
        <Tag at={T5[10]} until={T5[done - 1]} text="“paanch hazaar tak” = up to ₹5,000" sub="2 → 1 candidate, no new search" />
        <Tag at={T5[done - 1]} text={`COMMIT ${run.finish.final_id}`} sub="“chahiye” closes the request" hot />
        <Note text="real app · request dev-0199 · playback paced for narration" />
      </div>
      {spread > 0 && (
        <AbsoluteFill style={{opacity: spread}}>
          <div style={{position: 'absolute', inset: 0, background: `radial-gradient(45% 60% at ${mix(20, 38, ramp(f, 585, 900))}% 45%, rgba(229,72,72,.26), transparent 70%)`}} />
          <div style={{position: 'absolute', left: mix(mix(80, 140, spread), 40, versus), top: 150, scale: String(mix(1, 0.72, versus)), transformOrigin: 'left center', width: 760, height: 660, ...glass, borderRadius: 48, display: 'flex', alignItems: 'center', justifyContent: 'center'}}>
            <ProductArt item={item} width={620} height={600} />
          </div>
          <div style={{position: 'absolute', left: 990, top: 210, width: 820, opacity: 1 - versus}}>
            <div style={{fontFamily: MONO, letterSpacing: '.2em', color: C.slate, fontSize: 22}}>{item.brand.toUpperCase()} · {item.product_id}</div>
            <div style={{fontSize: 112, fontWeight: 700, lineHeight: 1.04, letterSpacing: '-0.03em', marginTop: 24}}>{item.title.replace(`${item.brand} `, '').replace(/, .*/, '')}</div>
            <div style={{fontSize: 48, fontWeight: 200, color: '#dfe1e6', marginTop: 18, textTransform: 'capitalize'}}>{item.colour}</div>
            <div style={{fontSize: 86, fontWeight: 600, marginTop: 40}}>{rupees(item.price)}</div>
            <div style={{fontSize: 26, color: C.slate, marginTop: 14}}>Within the ₹5,000 asked · committed on word {done} of {run.words.length}</div>
          </div>
          <div style={{position: 'absolute', left: 700, top: 250, width: 1140, opacity: versus, display: 'flex', gap: 40}}>
            {[[item, 'ANTICIPATE', 'matches the target', C.white], [wrong, 'BASELINE · evaluate.py', 'wrong product', C.crimson]].map(([p, who, verdict, col]: any) => (
              <div key={who} style={{flex: 1, ...glass, padding: '36px 40px', borderColor: col === C.crimson ? 'rgba(229,72,72,.7)' : 'rgba(255,255,255,.5)'}}>
                <div style={{fontFamily: MONO, fontSize: 18, letterSpacing: '.16em', color: C.slate}}>{who}</div>
                <div style={{fontSize: 40, fontWeight: 600, marginTop: 26, minHeight: 100}}>{p.title}</div>
                <div style={{fontSize: 56, fontWeight: 700, marginTop: 18}}>{rupees(p.price)}</div>
                <div style={{fontSize: 28, marginTop: 26, color: col}}>{p.product_id} · {verdict}</div>
              </div>
            ))}
          </div>
          <div style={{position: 'absolute', right: 80, top: 700, fontFamily: MONO, fontSize: 18, color: C.slate, opacity: versus}}>one request shown, dev-0199 · full-set results follow</div>
        </AbsoluteFill>
      )}
      <Captions act={5} />
    </AbsoluteFill>
  );
};
