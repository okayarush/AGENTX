import {AbsoluteFill, Easing, useCurrentFrame} from 'remotion';
import {AppShot, focus, H, Key, stateAt, viewAt, W, wordAt} from '../AppShot';
import {commitWord, POINTS, RUNS, STATES} from '../data';
import {Captions, Grid, Horizon, mix, Note, ramp, Scrim, Tag, window_} from '../kit';
import {SENTENCE, SentenceTiles} from '../Tiles';
import {C, MONO, TIMELINE} from '../theme';

// frame at which each of the 18 words arrives
export const T3 = TIMELINE.act3Words;
const slot = (word: number, key: string) => STATES.intelligence[word].slots[key];
const wide = {s: 0.74, x: 960, y: 494};
const KEYS: Key[] = [
  [0, {s: 0.66, x: 960, y: 900, rx: 34}], [40, wide],
  [228, focus(slot(4, 'brand'), 1.3, 1060, 470)], [292, focus(slot(5, 'colour'), 1.34, 960, 470)],
  [378, focus(slot(8, 'category'), 1.3, 860, 470)], [456, wide], [510, focus({x: 501, y: 180, w: 1224, h: 365}, 1.28, 960, 450)],
  [580, {s: 0.52, x: 960, y: 368, rx: 7}], [700, {s: 0.54, x: 960, y: 376, rx: 5}], [790, {s: 0.7, x: 960, y: 456}],
];

/** Act 2's drifting tiles gather back into the sentence, then dock into the app's search bar. */
const Dock = () => {
  const f = useCurrentFrame();
  const gather = ramp(f, 0, 46, Easing.bezier(0.45, 0, 0.2, 1));
  const dock = ramp(f, 54, 108, Easing.bezier(0.6, 0, 0.25, 1));
  if (dock >= 1) return null;
  const bar = STATES.intelligence[0].searchbar;
  const x = wide.x + (bar.x + bar.w / 2 - W / 2) * wide.s, y = wide.y + (bar.y + bar.h / 2 - H / 2) * wide.s;
  return (
    <AbsoluteFill style={{transformOrigin: `${SENTENCE.x}px ${SENTENCE.y}px`, translate: `${(x - SENTENCE.x) * dock}px ${(y - SENTENCE.y) * dock}px`, scale: String(mix(1, 0.42, dock)), opacity: 1 - ramp(dock, 0.72, 1, (t) => t)}}>
      <SentenceTiles shatter={1 - gather} />
    </AbsoluteFill>
  );
};

const Field = () => {
  const f = useCurrentFrame();
  const run = RUNS.intelligence;
  const word = wordAt(f, T3);
  const ids = word ? run.steps[word - 1].candidate_ids : [];
  const o = window_(f, 560, 800, 24);
  if (o <= 0) return null;
  let order = 0;
  return (
    <svg width={1920} height={1080} style={{position: 'absolute', opacity: o}}>
      {POINTS.map((p) => {
        const hit = ids.indexOf(p.id);
        const wasHit = run.steps[11].candidate_ids.includes(p.id);
        const x = 960 + p.x * 900 * ramp(f, 560, 620), y = 760 + p.y * 100 * ramp(f, 560, 620);
        if (!wasHit) return <circle key={p.id} cx={x} cy={y} r="2" fill={C.slate} opacity="0.35" />;
        const lit = hit >= 0, k = order++;
        const lx = 660 + k * 150;
        const ly = 668;
        const t = ramp(f, 548, 590);
        return (
          <g key={p.id} opacity={lit ? 1 : 0.2}>
            <line x1={x} y1={y} x2={mix(x, lx, t)} y2={mix(y, ly, t)} stroke={C.crimson} strokeWidth="1.5" opacity={lit ? 0.7 : 0.2} />
            <circle cx={x} cy={y} r={lit ? 7 : 3} fill={C.crimson} />
            <text x={mix(x, lx, t)} y={mix(y, ly - 12, t)} textAnchor="middle" fontFamily={MONO} fontSize="20" fill={lit ? C.white : C.slate}>{p.id}</text>
          </g>
        );
      })}
      <text x="960" y="878" textAnchor="middle" fontFamily={MONO} fontSize="17" letterSpacing="3" fill={C.slate}>{POINTS.length.toLocaleString('en-IN')} CATALOGUE PRODUCTS · LIT = AGENT CANDIDATES</text>
    </svg>
  );
};

export const Act3 = () => {
  const f = useCurrentFrame();
  const run = RUNS.intelligence;
  const word = wordAt(f, T3);
  const view = viewAt(f, KEYS);
  const st = stateAt('intelligence', f, T3);
  const committed = commitWord('intelligence');
  const dawn = ramp(f, T3[committed - 1], T3[committed - 1] + 16);
  return (
    <AbsoluteFill>
      <Grid />
      <AppShot run="intelligence" times={T3} view={view} opacity={ramp(f, 0, 30)} filter={f < 120 ? `brightness(${mix(0.22, 1, ramp(f, 84, 116))})` : undefined}>
        {word > 0 && Object.entries(st.slots).filter(([k]) => run.steps[word - 1].changed_slots.includes(k)).map(([k, b]) => (
          <div key={k} style={{position: 'absolute', left: b.x - 6, top: b.y - 6, width: b.w + 12, height: b.h + 12, borderRadius: 36, border: `3px solid ${C.white}`, opacity: window_(f, T3[word - 1], T3[word - 1] + 34, 8), boxShadow: `0 0 60px ${C.crimson}`}} />
        ))}
      </AppShot>
      <Scrim />
      <Field />
      {f >= T3[committed - 1] && <Horizon compact bend={0.22} top={858} light={0.4} n={run.words.length} shown={word} post={1} dawnAt={committed} dawn={dawn * (1 - 0.5 * ramp(f, 960, 1040))} />}
      <Tag at={150} until={290} text="STREAMING INTENT EXTRACTION" sub="one word at a time" />
      <Tag at={300} until={520} text="INCREMENTAL STATE UPDATES" sub="brand · colour · category" />
      <Tag at={T3[11]} until={T3[13]} text="ANTICIPATORY SEARCH" sub="word 12 of 18 · 5 candidates" hot />
      <Tag at={T3[13]} until={T3[committed - 1]} text="CANDIDATE REFINEMENT" sub="5 → 1 from cache · no new search" />
      <Tag at={T3[committed - 1]} text="COMMITTED · 2 WORDS EARLY" sub={`${run.finish.searches_used} search · baseline used ${run.baseline.searches}`} hot />
      <Dock />
      <Note text="real app · playback paced for narration · local search" />
      <Captions act={3} />
    </AbsoluteFill>
  );
};
