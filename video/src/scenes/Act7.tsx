import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {Horizon, Lambda, mix, ramp, window_} from '../kit';
import {C, MONO} from '../theme';

export const Act7 = () => {
  const f = useCurrentFrame();
  const n = 14, shown = Math.max(0, (f - 15) / 9);
  const dawn = ramp(f, 100, 140);
  const card = ramp(f, 292, 330);
  return (
    <AbsoluteFill>
      <Horizon top={mix(760, 862, card)} light={mix(ramp(f, 0, 60), 1, dawn)} n={n} shown={shown * (1 - card)} post={window_(f, 30, 150, 30)} dawnAt={11} dawn={dawn * mix(0.9, 0.45, card)} />
      <div style={{position: 'absolute', left: 0, right: 0, top: 270, textAlign: 'center', fontSize: 84, fontWeight: 200, letterSpacing: '-0.01em', opacity: window_(f, 70, 192, 22)}}>THE FUTURE OF SEARCH ISN’T WAITING.</div>
      <div style={{position: 'absolute', left: 0, right: 0, top: 248, textAlign: 'center', fontSize: 132, fontWeight: 700, letterSpacing: '-0.025em', opacity: window_(f, 214, 298, 20), scale: String(mix(0.96, 1.03, ramp(f, 214, 298)))}}>IT’S <span style={{color: C.crimson}}>ANTICIPATING.</span></div>
      {card > 0 && (
        <div style={{position: 'absolute', left: 0, right: 0, top: 120, display: 'flex', flexDirection: 'column', alignItems: 'center', opacity: card}}>
          <Lambda size={170} join={ramp(f, 296, 336)} />
          <div style={{marginTop: 42, fontSize: 124, fontWeight: 700, letterSpacing: '.085em', paddingLeft: '.085em', lineHeight: 1}}>ANTICIPATE</div>
          <div style={{marginTop: 22, fontSize: 26, letterSpacing: '.34em', color: '#dfe1e6'}}>BY <b>ARVA</b> <span style={{color: C.crimson}}>×</span> <b>REZOLVE AI</b></div>
          <div style={{marginTop: 46, fontSize: 44, fontWeight: 300}}>The search begins <b>before you finish.</b></div>
          <div style={{marginTop: 54, fontFamily: MONO, fontSize: 21, letterSpacing: '.24em', color: C.slate, textAlign: 'center', lineHeight: 2, opacity: ramp(f, 340, 370)}}>TECHFEST 2026–27<br />AGENTIC COMMERCE CHALLENGE</div>
        </div>
      )}
    </AbsoluteFill>
  );
};
