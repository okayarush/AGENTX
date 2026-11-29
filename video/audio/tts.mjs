// Narration with Kokoro-82M (Apache-2.0), running locally. No text leaves this machine.
//   node audio/tts.mjs --audition              short samples of candidate voices
//   node audio/tts.mjs [--voice af_bella]      one take per line of audio/script.json
// Writes audio/takes/<id>.wav (48 kHz mono 16-bit), which audio/voice.py picks up.
import { KokoroTTS } from 'kokoro-js';
import { execFileSync } from 'node:child_process';
import { mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const arg = (name, fallback) => {
  const i = process.argv.indexOf(name);
  return i > 0 ? process.argv[i + 1] : fallback;
};
const VOICE = arg('--voice', 'af_bella');
const SPEED = Number(arg('--speed', '0.96'));
const AUDITION = ['af_heart', 'af_bella', 'bf_emma', 'am_michael', 'am_fenrir', 'bm_george'];

const script = JSON.parse(readFileSync(join(ROOT, 'audio/script.json'), 'utf8'));
const tts = await KokoroTTS.from_pretrained('onnx-community/Kokoro-82M-v1.0-ONNX', { dtype: 'fp32', device: 'cpu' });
const spoken = (line) => line.say || line.text.replaceAll('*', '');

async function take(text, voice, path) {
  const { audio, sampling_rate: rate } = await tts.generate(text, { voice, speed: SPEED });
  const pcm = Buffer.alloc(44 + audio.length * 2);
  pcm.write('RIFF', 0); pcm.writeUInt32LE(36 + audio.length * 2, 4); pcm.write('WAVEfmt ', 8);
  pcm.writeUInt32LE(16, 16); pcm.writeUInt16LE(1, 20); pcm.writeUInt16LE(1, 22);
  pcm.writeUInt32LE(rate, 24); pcm.writeUInt32LE(rate * 2, 28); pcm.writeUInt16LE(2, 32); pcm.writeUInt16LE(16, 34);
  pcm.write('data', 36); pcm.writeUInt32LE(audio.length * 2, 40);
  audio.forEach((v, i) => pcm.writeInt16LE(Math.round(Math.max(-1, Math.min(1, v)) * 32767), 44 + i * 2));
  const raw = `${path}.raw.wav`;
  writeFileSync(raw, pcm);
  execFileSync('afconvert', ['-f', 'WAVE', '-d', 'LEI16@48000', '-c', '1', '--src-complexity', 'bats', '-r', '127', raw, path]);
  rmSync(raw);
  return audio.length / rate;
}

if (process.argv.includes('--audition')) {
  const dir = join(ROOT, 'out/voice-auditions');
  mkdirSync(dir, { recursive: true });
  // the same three lines for every voice: the opening, the centrepiece and the engine name
  const sample = ['a1-1', 'a1-2', 'a4-1', 'a6-1', 'a6-2'].map((id) => spoken(script.find((l) => l.id === id))).join(' ');
  for (const voice of AUDITION) {
    const seconds = await take(sample, voice, join(dir, `${voice}.wav`));
    console.log(voice, `${seconds.toFixed(1)}s`);
  }
} else {
  const dir = join(ROOT, 'audio/takes');
  rmSync(dir, { recursive: true, force: true }); // regenerated from the script
  mkdirSync(dir, { recursive: true });
  let total = 0;
  for (const line of script) total += await take(spoken(line), VOICE, join(dir, `${line.id}.wav`));
  writeFileSync(join(dir, 'voice.txt'), `Kokoro-82M · ${VOICE} · speed ${SPEED}\n`);
  console.log(`${script.length} takes · ${total.toFixed(1)}s · ${VOICE}`);
}
