import React from 'react';
import {random} from 'remotion';
import {RUNS} from './data';
import {glass, mix} from './kit';
import {C} from './theme';

/** centre of the assembled sentence on screen */
export const SENTENCE = {x: 966, y: 440};

export const SentenceTiles: React.FC<{shatter: number; shown?: number}> = ({shatter, shown = 99}) => (
  <div style={{position: 'absolute', left: 206, width: 1520, top: 384, display: 'flex', flexWrap: 'wrap', columnGap: 16, rowGap: 10}}>
    {RUNS.intelligence.words.map((w, i) => {
      const dx = (random(`x${i}`) - 0.5) * 1100, dy = (random(`y${i}`) - 0.5) * 620, z = 0.6 + random(`z${i}`) * 1.3;
      return (
        <span key={i} style={{fontSize: 46, whiteSpace: 'nowrap', padding: '0 10px', color: C.white, border: '1.5px solid transparent', ...(shatter > 0.02 ? {...glass, borderRadius: 16} : {}), opacity: i < shown ? 1 : 0, translate: `${dx * shatter}px ${dy * shatter}px`, scale: String(mix(1, z, shatter)), rotate: `${(random(`r${i}`) - 0.5) * 24 * shatter}deg`, filter: `blur(${Math.abs(z - 1.1) * 5 * shatter}px)`}}>
          {w}
        </span>
      );
    })}
  </div>
);
