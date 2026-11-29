import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {Captions, Grid, Horizon, Lambda, mix, ramp, window_} from '../kit';
import {C, TIMELINE} from '../theme';

const LINES = TIMELINE.act1Lines as [number, string][];

export const Act1 = () => {
  const f = useCurrentFrame();
  const words = 1 - ramp(f, 436, 462);
  const bow = ramp(f, 372, 470);
  const join = ramp(f, 452, 508);
  const cursor = f < 90 && Math.floor(f / 17) % 2 === 0 ? 1 : 0;
  return (
    <AbsoluteFill>
      <Grid opacity={ramp(f, 360, 500)} />
      <Horizon top={mix(720, 812, ramp(f, 452, 540))} draw={ramp(f, 326, 384)} bend={bow} light={ramp(f, 384, 480)} dawnAt={undefined} dawn={0.55 * window_(f, 480, 640, 40)} />
      {cursor > 0 && <div style={{position: 'absolute', left: 958, top: 440, width: 4, height: 120, background: C.white}} />}
      <div style={{position: 'absolute', left: 0, right: 0, top: 170, textAlign: 'center', opacity: words, filter: `blur(${(1 - words) * 14}px)`}}>
        {LINES.map(([at, text], i) => {
          const n = Math.max(0, Math.floor((f - at) / TIMELINE.act1FramesPerChar));
          const typing = f >= at && (i === 2 ? true : f < LINES[i + 1][0]);
          return (
            <div key={text} style={{fontSize: 118, fontWeight: 200, letterSpacing: '-0.03em', lineHeight: 1.4, height: 165, color: typing ? C.white : 'rgba(255,255,255,.42)', WebkitBoxReflect: 'below -46px linear-gradient(transparent 72%, rgba(255,255,255,.07))'}}>
              {text.slice(0, n)}{n >= text.length && i < 2 ? '…' : ''}
              {typing && <span style={{display: 'inline-block', width: 4, height: 100, marginLeft: 12, verticalAlign: '-0.1em', background: C.white, opacity: Math.floor(f / 15) % 2 ? 0.2 : 1}} />}
            </div>
          );
        })}
      </div>
      {f >= 448 && (
        <div style={{position: 'absolute', left: 0, right: 0, top: 168, display: 'flex', flexDirection: 'column', alignItems: 'center'}}>
          <div style={{opacity: ramp(f, 448, 466)}}><Lambda size={210} join={join} /></div>
          <div style={{marginTop: 54, fontSize: 132, fontWeight: 700, letterSpacing: `${mix(0.3, 0.085, ramp(f, 488, 540))}em`, paddingLeft: '0.085em', opacity: ramp(f, 488, 514), lineHeight: 1}}>ANTICIPATE</div>
          <div style={{marginTop: 36, fontSize: 46, fontWeight: 300, color: '#dfe1e6', opacity: ramp(f, 522, 548)}}>The search begins <b style={{fontWeight: 700, color: C.white}}>before you finish.</b></div>
        </div>
      )}
      <Captions act={1} />
    </AbsoluteFill>
  );
};
