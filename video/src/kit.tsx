import React, {useMemo} from 'react';
import {AbsoluteFill, Easing, interpolate, random, useCurrentFrame} from 'remotion';
import voice from '../data/voice.json';
import {C, FONT, MONO} from './theme';

export const ease = Easing.bezier(0.16, 1, 0.3, 1);
/** 0→1 between two frames, eased and clamped. */
export const ramp = (f: number, a: number, b: number, e: (t: number) => number = ease) =>
  interpolate(f, [a, b], [0, 1], {easing: e, extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
/** visible between a and b with soft edges */
export const window_ = (f: number, a: number, b: number, d = 12) => ramp(f, a, a + d) * (1 - ramp(f, b - d, b));
export const mix = (a: number, b: number, t: number) => a + (b - a) * t;

/* ───── First Light: the horizon is the sentence, the sunrise point is its end ───── */
const R = 2600;
export const arcY = (x: number, top: number, bend = 1) => top + (R - Math.sqrt(R * R - (x - 960) ** 2)) * bend;
export const wordX = (i: number, n: number) => 240 + (1440 * (i - 1)) / Math.max(1, n - 1);

export const Horizon: React.FC<{top: number; draw?: number; bend?: number; light?: number; cold?: boolean; n?: number; shown?: number; post?: number; dawnAt?: number; dawn?: number; marks?: number[]; compact?: boolean}> = ({
  top, draw = 1, bend = 1, light = 1, cold = false, n = 0, shown = 0, post = 0, dawnAt, dawn = 0, marks = [], compact = false,
}) => {
  const hue = cold ? '146,150,160' : '229,72,72';
  const pts = Array.from({length: 97}, (_, i) => `${i * 20},${arcY(i * 20, top, bend)}`).join(' ');
  const sunX = dawnAt ? wordX(dawnAt, n) : 960;
  const sunY = arcY(sunX, top, bend);
  return (
    <AbsoluteFill>
      <svg width={1920} height={1080} viewBox="0 0 1920 1080">
        <defs>
          <linearGradient id="body" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor={`rgba(${hue},${0.2 * light})`} /><stop offset=".18" stopColor="rgba(12,12,16,.96)" /><stop offset="1" stopColor="#08090C" /></linearGradient>
          <linearGradient id="rim" x1="0" x2="1"><stop offset="0" stopColor={`rgb(${hue})`} stopOpacity="0" /><stop offset=".55" stopColor={`rgb(${hue})`} /><stop offset=".78" stopColor={cold ? '#c8cad2' : '#FFD9D9'} /><stop offset="1" stopColor={`rgb(${hue})`} stopOpacity="0" /></linearGradient>
          <clipPath id="sweep"><rect x="0" y="0" width={1920 * draw} height="1080" /></clipPath>
          <filter id="b30" x="-20%" y="-200%" width="140%" height="500%"><feGaussianBlur stdDeviation="30" /></filter>
          <filter id="b8" x="-20%" y="-200%" width="140%" height="500%"><feGaussianBlur stdDeviation="8" /></filter>
        </defs>
        <g clipPath="url(#sweep)">
          <polyline points={pts} fill="none" stroke="url(#rim)" strokeWidth="60" opacity={0.45 * light} filter="url(#b30)" />
          {light > 0 && <polygon points={`${pts} 1920,1080 0,1080`} fill="url(#body)" opacity={Math.min(1, light * bend)} />}
          <polyline points={pts} fill="none" stroke="url(#rim)" strokeWidth="9" opacity={0.7 * light} filter="url(#b8)" />
          <polyline points={pts} fill="none" stroke="url(#rim)" strokeWidth="2" />
        </g>
        {Array.from({length: n}, (_, i) => {
          const p = Math.max(0, Math.min(1, shown - i));
          const x = wordX(i + 1, n), y = arcY(x, top, bend), hit = marks.includes(i + 1);
          return <g key={i} opacity={p}><line x1={x} y1={y - (hit ? 34 : 18) * p} x2={x} y2={y} stroke={hit ? C.crimson : C.white} strokeWidth={hit ? 4 : 2} />{hit && <circle cx={x} cy={y - 40} r="6" fill={C.crimson} />}</g>;
        })}
        {post > 0 && n > 0 && (
          <g opacity={post}>
            <line x1={wordX(n, n)} y1={arcY(wordX(n, n), top, bend) - (compact ? 44 : 150)} x2={wordX(n, n)} y2={arcY(wordX(n, n), top, bend)} stroke={C.white} strokeWidth="2" strokeDasharray="6 7" />
            <text x={wordX(n, n)} y={arcY(wordX(n, n), top, bend) + 34} fill={C.slate} fontFamily={MONO} fontSize="18" textAnchor="middle" letterSpacing="3">END OF REQUEST</text>
          </g>
        )}
      </svg>
      {dawn > 0 && (
        <>
          <div style={{position: 'absolute', left: sunX - 520, top: sunY - 300, width: 1040, height: 600, opacity: dawn, mixBlendMode: 'screen', background: 'radial-gradient(closest-side, rgba(255,255,255,.95), rgba(255,170,170,.5) 18%, rgba(229,72,72,.22) 45%, transparent)'}} />
          <div style={{position: 'absolute', left: sunX - 700 * dawn, top: sunY - 1.5, width: 1400 * dawn, height: 3, opacity: dawn, background: 'linear-gradient(90deg, transparent, #fff, transparent)'}} />
        </>
      )}
    </AbsoluteFill>
  );
};

/** The Λ mark, assembled from two glass strokes. */
export const Lambda: React.FC<{size: number; join?: number; glow?: number}> = ({size, join = 1, glow = 1}) => (
  <svg width={size} height={size} viewBox="0 0 56 56" style={{overflow: 'visible', filter: `drop-shadow(0 ${size * 0.04}px ${size * 0.16}px rgba(229,72,72,${0.7 * glow}))`}}>
    <linearGradient id="lg" gradientUnits="userSpaceOnUse" x1="0" y1="4" x2="0" y2="52"><stop offset="0" stopColor="#fff" /><stop offset=".4" stopColor="#FFD9D9" /><stop offset="1" stopColor={C.crimson} /></linearGradient>
    <line x1={mix(28, 6, join)} y1={mix(8, 49, 1)} x2="28" y2="8" stroke="url(#lg)" strokeWidth={mix(1.2, 6.5, join)} strokeLinecap="round" />
    <line x1={mix(28, 50, join)} y1="49" x2="28" y2="8" stroke="url(#lg)" strokeWidth={mix(1.2, 6.5, join)} strokeLinecap="round" />
  </svg>
);

export const glass: React.CSSProperties = {
  background: 'linear-gradient(155deg, rgba(200,208,232,.13), rgba(200,208,232,.03) 48%, rgba(229,72,72,.07))',
  border: '1.5px solid rgba(255,255,255,.16)', borderTopColor: 'rgba(255,255,255,.34)', borderRadius: 28,
  boxShadow: 'inset 0 1px 0 rgba(255,255,255,.08), 0 30px 70px rgba(0,0,0,.5)',
};

/** Phrase-by-phrase captions in a reserved bottom band, timed to the narration files. */
export const Captions: React.FC<{act: number}> = ({act}) => {
  const f = useCurrentFrame();
  return (
    <>
      {voice.lines.filter((l) => l.act === act && f >= l.captionFrom && f < l.captionTo).map(({captionFrom: a, captionTo: b, text, id}) => (
        <div key={id} style={{position: 'absolute', left: 160, right: 160, bottom: 44, height: 124, display: 'flex', alignItems: 'center', justifyContent: 'center', textAlign: 'center', fontFamily: FONT, fontSize: 48, fontWeight: 600, lineHeight: 1.22, letterSpacing: '-0.012em', textShadow: '0 4px 30px rgba(0,0,0,.95), 0 0 12px rgba(0,0,0,.8)', opacity: window_(f, a, b, 6)}}>
          <div style={{maxWidth: 1400, translate: `0px ${(1 - ramp(f, a, a + 14)) * 18}px`}}>
            {text.split('*').map((part, i) => <span key={i} style={{color: i % 2 ? C.crimson : C.white}}>{part}</span>)}
          </div>
        </div>
      ))}
    </>
  );
};

/** Monospaced technical annotation, centred in the reserved top band. */
export const Tag: React.FC<{at: number; until?: number; text: string; sub?: string; hot?: boolean; row?: number}> = ({at, until = 1e6, text, sub, hot, row = 0}) => {
  const f = useCurrentFrame();
  const o = window_(f, at, until, 10);
  if (o <= 0) return null;
  return (
    <div style={{position: 'absolute', left: 0, right: 0, top: 34 + row * 38, display: 'flex', justifyContent: 'center', alignItems: 'center', gap: 22, opacity: o, fontFamily: MONO, whiteSpace: 'nowrap'}}>
      <div style={{height: 2, width: 54 * ramp(f, at, at + 20), background: C.crimson}} />
      <div style={{fontSize: 24, letterSpacing: '.16em', color: hot ? C.crimson : C.white}}>{text}</div>
      {sub && <div style={{fontSize: 19, color: C.slate}}>{sub}</div>}
    </div>
  );
};

/** Fades the app into obsidian behind annotations (top) and captions (bottom). */
export const Scrim: React.FC<{top?: number; bottom?: number}> = ({top = 150, bottom = 220}) => (
  <>
    <div style={{position: 'absolute', left: 0, right: 0, top: 0, height: top, background: 'linear-gradient(#08090C 55%, rgba(8,9,12,0))'}} />
    <div style={{position: 'absolute', left: 0, right: 0, bottom: 0, height: bottom, background: 'linear-gradient(rgba(8,9,12,0), #08090C 42%)'}} />
  </>
);
export const Note: React.FC<{text: string}> = ({text}) => <div style={{position: 'absolute', right: 28, bottom: 14, fontFamily: MONO, fontSize: 14, color: C.slate}}>{text}</div>;

export const Grid: React.FC<{opacity?: number}> = ({opacity = 1}) => (
  <AbsoluteFill style={{opacity, backgroundImage: 'linear-gradient(rgba(255,255,255,.035) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,.035) 1px, transparent 1px)', backgroundSize: '96px 96px', maskImage: 'radial-gradient(70% 65% at 50% 45%, #000, transparent)'}} />
);

/** Fine film grain: one noise tile, jittered every frame. */
export const Grain = () => {
  const f = useCurrentFrame();
  const url = useMemo(() => {
    const c = document.createElement('canvas'); c.width = c.height = 256;
    const g = c.getContext('2d')!, d = g.createImageData(256, 256);
    for (let i = 0; i < d.data.length; i += 4) { const v = random(`g${i}`) * 255; d.data.set([v, v, v, 255], i); }
    g.putImageData(d, 0, 0);
    return c.toDataURL();
  }, []);
  return <AbsoluteFill style={{backgroundImage: `url(${url})`, backgroundPosition: `${Math.floor(random(`x${f}`) * 256)}px ${Math.floor(random(`y${f}`) * 256)}px`, opacity: 0.045, mixBlendMode: 'overlay', pointerEvents: 'none'}} />;
};
