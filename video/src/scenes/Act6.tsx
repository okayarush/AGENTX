import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {METRICS} from '../data';
import {Captions, glass, Grid, mix, ramp} from '../kit';
import {C, MONO} from '../theme';

const NODES = ['word', 'slot state\nmachine', 'candidate\ncache', 'search\ngate', 'search', 'scoring', 'commit\ngate', 'product'];
const FEATURES = ['English + Hinglish parsing', 'Corrections + negation', 'Early search', 'Candidate caching', 'Gated commitment', 'Search budget'];
const pct = (v: number, d = 0) => `${(v * 100).toFixed(d)}%`;

export const Act6 = () => {
  const f = useCurrentFrame();
  const up = ramp(f, 190, 235);
  const pulse = ramp(f, 40, 180, (t) => t) * (NODES.length - 1);
  const o = METRICS.ours, b = METRICS.baseline;
  const suiteN = METRICS.selected_suites.reduce((n, s) => n + s.n, 0);
  const suiteAcc = METRICS.selected_suites.reduce((n, s) => n + s.accuracy * s.n, 0) / suiteN;
  const suiteWrong = METRICS.selected_suites.reduce((n, s) => n + s.wrong_commits, 0);
  const cards = [
    {big: pct(o.accuracy), label: 'accuracy', sub: `baseline ${pct(b.accuracy, 1)}`},
    {big: String(o.wrong_commits), label: 'wrong commits', sub: `across ${o.requests} requests`},
    {big: pct(o.early_share, 1), label: 'earliness', sub: `${o.early_words.toFixed(2)} words · best possible ${pct(o.oracle_share, 1)}`},
    {big: o.wasted.toFixed(2), label: 'wasted searches / request', sub: `baseline ${b.wasted.toFixed(2)}`},
  ];
  return (
    <AbsoluteFill>
      <Grid />
      <div style={{position: 'absolute', left: 0, right: 0, top: mix(430, 80, up), scale: String(mix(1, 0.86, up))}}>
        <div style={{position: 'absolute', left: 150, width: 1620 * ramp(f, 10, 70), top: 59, height: 2, background: `linear-gradient(90deg, ${C.crimson}, rgba(255,255,255,.4))`}} />
        {NODES.map((n, i) => {
          const lit = pulse >= i - 0.15;
          return (
            <div key={n} style={{position: 'absolute', left: 80 + i * 232, top: 0, width: 140, textAlign: 'center', opacity: ramp(f, 10 + i * 6, 34 + i * 6)}}>
              <div style={{width: 120, height: 120, margin: '0 auto', ...glass, borderRadius: 34, display: 'flex', alignItems: 'center', justifyContent: 'center', fontFamily: MONO, fontSize: 30, background: '#14151b', boxShadow: lit ? `0 0 50px rgba(229,72,72,.65), inset 0 0 30px rgba(229,72,72,.3)` : glass.boxShadow, borderColor: lit ? C.crimson : 'rgba(255,255,255,.16)'}}>{String(i + 1).padStart(2, '0')}</div>
              <div style={{marginTop: 20, fontSize: 25, lineHeight: 1.25, whiteSpace: 'pre-line', color: lit ? C.white : C.slate}}>{n}</div>
            </div>
          );
        })}
      </div>
      <div style={{position: 'absolute', left: 100, right: 100, top: mix(690, 300, up), display: 'flex', justifyContent: 'center', gap: 16, flexWrap: 'wrap'}}>
        {FEATURES.map((t, i) => <span key={t} style={{fontFamily: MONO, fontSize: 19, padding: '10px 18px', border: '1px solid rgba(255,255,255,.2)', borderRadius: 24, opacity: ramp(f, 90 + i * 12, 106 + i * 12)}}>{t}</span>)}
      </div>
      <div style={{position: 'absolute', left: 100, top: 392, width: 1720, display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 24}}>
        {cards.map((c, i) => (
          <div key={c.label} style={{...glass, height: 270, padding: '30px 32px', opacity: ramp(f, 215 + i * 14, 240 + i * 14), translate: `0px ${(1 - ramp(f, 215 + i * 14, 250 + i * 14)) * 44}px`}}>
            <div style={{fontSize: 112, fontWeight: 700, lineHeight: 1, letterSpacing: '-0.035em'}}>{c.big}</div>
            <div style={{fontSize: 28, marginTop: 18}}>{c.label}</div>
            <div style={{fontSize: 20, marginTop: 8, color: C.slate}}>{c.sub}</div>
          </div>
        ))}
      </div>
      <div style={{position: 'absolute', left: 100, top: 682, width: 1720, textAlign: 'center', fontFamily: MONO, fontSize: 24, letterSpacing: '.12em', color: C.white, opacity: ramp(f, 270, 295)}}>{METRICS.dataset} · DEVELOPMENT SET · n = {o.requests} · LOCAL SEARCH</div>
      <div style={{position: 'absolute', left: 100, top: 742, width: 1720, display: 'flex', gap: 24, opacity: ramp(f, 320, 350)}}>
        <div style={{...glass, flex: 1, padding: '22px 32px', display: 'flex', alignItems: 'center', gap: 26, borderColor: 'rgba(229,72,72,.6)'}}>
          <b style={{fontSize: 62}}>{METRICS.searched_before_last_word} / {o.requests}</b><span style={{fontSize: 26}}>searched before the final word<br /><span style={{color: C.slate, fontSize: 19}}>development set</span></span>
        </div>
        <div style={{...glass, flex: 1, padding: '22px 32px', fontSize: 26}}>
          Five selected trap suites · n = {suiteN}<br />
          <span style={{color: C.slate, fontSize: 22}}>{pct(suiteAcc)} accuracy · {suiteWrong} wrong commits · mid and end reversal, negation, late constraint, Hinglish</span>
        </div>
      </div>
      <Captions act={6} />
    </AbsoluteFill>
  );
};
