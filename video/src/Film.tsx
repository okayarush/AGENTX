import {Audio} from '@remotion/media';
import {AbsoluteFill, Sequence, staticFile, useCurrentFrame} from 'remotion';
import voice from '../data/voice.json';
import {Grain, ramp} from './kit';
import {ACTS, C, FONT, MONO} from './theme';
import {Act1} from './scenes/Act1';
import {Act2} from './scenes/Act2';
import {Act3} from './scenes/Act3';
import {Act4} from './scenes/Act4';
import {Act5} from './scenes/Act5';
import {Act6} from './scenes/Act6';
import {Act7} from './scenes/Act7';

const SCENES = [Act1, Act2, Act3, Act4, Act5, Act6, Act7];

/* acts dip through black, except 2→3 where the word tiles carry across the cut */
const FADE_IN = [false, true, false, true, true, true, true];
const FADE_OUT = [true, false, true, true, true, true, false];
const Dip: React.FC<{i: number; frames: number; children: React.ReactNode}> = ({i, frames, children}) => {
  const f = useCurrentFrame();
  const o = (FADE_IN[i] ? ramp(f, 0, 12, (t) => t) : 1) * (FADE_OUT[i] ? 1 - ramp(f, frames - 12, frames - 1, (t) => t) : 1);
  return <AbsoluteFill style={{opacity: o}}>{children}</AbsoluteFill>;
};

export const Film = () => (
  <AbsoluteFill style={{background: C.obsidian, color: C.white, fontFamily: FONT}}>
    {ACTS.map((a, i) => {
      const Scene = SCENES[i];
      return (
        <Sequence key={a.name} name={a.name} from={a.from} durationInFrames={a.frames}>
          <Dip i={i} frames={a.frames}>
            <Scene />
          </Dip>
        </Sequence>
      );
    })}
    <Grain />
    <Audio src={staticFile('audio/soundtrack.wav')} />
    {/temporary/.test(voice.engine) && <div style={{position: 'absolute', left: 28, bottom: 14, fontFamily: MONO, fontSize: 14, color: C.slate}}>animatic · temporary voice</div>}
  </AbsoluteFill>
);
