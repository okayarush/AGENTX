// Transcribe every take locally (Whisper) and list lines whose words come out differently.
//   node audio/check_voice.mjs
import { pipeline } from '@huggingface/transformers';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const lines = JSON.parse(readFileSync(join(ROOT, 'data/voice.json'), 'utf8')).lines;
const asr = await pipeline('automatic-speech-recognition', 'onnx-community/whisper-small.en', { dtype: 'q8', device: 'cpu' });

const pcm16k = (path) => {
  const b = readFileSync(path);
  const at = b.indexOf('data') + 8;
  const n = Math.floor((b.length - at) / 2);
  const out = new Float32Array(Math.floor(n / 3) + 8000); // 48 kHz → 16 kHz, with a short tail of silence
  for (let i = 0; i < Math.floor(n / 3); i += 1) out[i] = (b.readInt16LE(at + i * 6) + b.readInt16LE(at + i * 6 + 2) + b.readInt16LE(at + i * 6 + 4)) / 98304;
  return out;
};
const words = (s) => s.toLowerCase().replace(/agent ?x/g, 'agentx').replace(/color/g, 'colour').replace(/[^a-z0-9 ]/g, ' ').split(/\s+/).filter(Boolean);

let clean = 0;
for (const line of lines) {
  const { text } = await asr(pcm16k(join(ROOT, 'public/audio/voice', `${line.id}.wav`)));
  const written = line.text.replaceAll('*', '');
  if ([line.spoken, written].some((s) => words(text).join('') === words(s).join(''))) clean += 1;
  else console.log(`${line.id}\n  script: ${line.spoken}\n  heard : ${text.trim()}`);
}
console.log(`${clean}/${lines.length} lines transcribe exactly`);
