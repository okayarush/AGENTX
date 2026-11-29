import {Composition} from 'remotion';
import {Film} from './Film';
import {DURATION, FPS} from './theme';
export const Root = () => <Composition id="Film" component={Film} durationInFrames={DURATION} fps={FPS} width={1920} height={1080} />;
