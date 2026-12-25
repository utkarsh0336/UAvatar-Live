// Makes lines.js and lips.js for Sofia: the text of every line, and when each letter is spoken, so that the lips fit the voice.
//   node scripts/sofia/lips.mjs        (from the frontend folder)
// Reads lines.json beside it. A line with a new recording needs wav/<id>.wav (record.py writes it) or ffmpeg; unchanged lines keep their old timings.
import fs from 'node:fs'; import path from 'node:path'; import { execFileSync } from 'node:child_process'; import { fileURLToPath, pathToFileURL } from 'node:url';
const HERE = path.dirname(fileURLToPath(import.meta.url)), OUT = path.resolve(process.argv[2] || path.join(HERE, '../../public/assets/sofia/v1')), use = (f) => import(pathToFileURL(f).href);
const { OpenAvatarViewer: V } = await use(path.join(OUT, 'openavatar-viewer.js')), { parseTags } = await use(path.join(OUT, 'openavatar-behaviour.js')), { alignText } = await use(path.join(HERE, 'openavatar-align.js'));
const lines = JSON.parse(fs.readFileSync(path.join(HERE, 'lines.json'), 'utf8')), dict = fs.readFileSync(path.join(HERE, 'lexicon/cmudict.txt'), 'utf8'); V.setLexicon(dict);
const old = fs.existsSync(path.join(OUT, 'lips.js')) ? (await use(path.join(OUT, 'lips.js'))).LIPS : {}, spoken = (t) => t.replaceAll('UAvatar', 'You Avatar').replaceAll('Eitan', 'Aitahn').replaceAll('AI ', 'A.I. ');
function wav(file) {                                   // a 16-bit mono WAV file -> samples between -1 and 1
  const b = fs.readFileSync(file); let p = 12, rate = 0; while (p < b.length) { const id = b.toString('ascii', p, p + 4), n = b.readUInt32LE(p + 4); if (id === 'fmt ') { rate = b.readUInt32LE(p + 12); if (b.readUInt16LE(p + 10) !== 1 || b.readUInt16LE(p + 22) !== 16) throw new Error(file + ': 16-bit mono please'); } if (id === 'data') { const x = new Int16Array(b.buffer.slice(b.byteOffset + p + 8, b.byteOffset + p + 8 + n)); return [Float32Array.from(x, (v) => v / 32768), rate]; } p += 8 + n + (n & 1); } throw new Error(file);
}
function mp3(file) { const r = execFileSync('ffmpeg', ['-nostdin', '-loglevel', 'error', '-i', file, '-ac', '1', '-ar', '24000', '-f', 'f32le', '-'], { maxBuffer: 1 << 28 }); return [new Float32Array(r.buffer.slice(r.byteOffset, r.byteOffset + r.length)), 24000]; }
const LIPS = {}, LINES = {}, used = new Set(); let made = 0, kept = 0;
for (const [id, tagged] of Object.entries(lines)) {
  const say = spoken(tagged), text = parseTags(say).text, sound = path.join(OUT, 'v', id + '.mp3'), fresh = path.join(HERE, 'wav', id + '.wav'); if (!fs.existsSync(sound)) throw new Error('not recorded yet: ' + id);
  LINES[id] = parseTags(tagged).text.replace(/\s+/g, ' ').trim(); for (const w of text.toLowerCase().match(/[a-z']+/g)) used.add(w);
  if (old[id]?.[0] === say && !fs.existsSync(fresh)) { LIPS[id] = old[id]; kept++; continue; }
  const [pcm, rate] = fs.existsSync(fresh) ? wav(fresh) : mp3(sound), T = alignText(pcm, rate, text).timings; if (T.length !== text.length) throw new Error('lengths differ: ' + id);
  LIPS[id] = [say, T.map((t) => Math.round(t.start * 100)), T.map((t) => Math.round(t.end * 100))]; made++;
}
const D = new Map(dict.split('\n').filter((l) => l && l[0] !== '#' && !l.startsWith(';;;')).map((l) => { const i = l.indexOf(' '); return [l.slice(0, i).toLowerCase(), l.slice(i + 1).split('#')[0].trim()]; }));
const SOUNDS = { sofia: 'S OW1 F IY0 AH0', aitahn: 'EY1 T AA0 N', maths: 'M AE1 TH S', kokoro: 'K OW1 K AO0 R OW0' }, none = []; for (const w of [...used].sort()) { const p = D.get(w); if (p) SOUNDS[w] ??= p; else if (!SOUNDS[w]) none.push(w); }
fs.writeFileSync(path.join(OUT, 'lips.js'), '// Lip timings (hundredths of a second, one start and one end per letter) for the recorded lines in v/, and the sounds of the words in them.\n// Made by scripts/sofia/lips.mjs with openavatar-align.js; the word sounds come from the CMU Pronouncing Dictionary (licences/cmudict.txt).\nexport const LIPS = {\n' + Object.entries(LIPS).map(([k, v]) => ` ${JSON.stringify(k)}: ${JSON.stringify(v)}`).join(',\n') + '\n};\nexport const SOUNDS = ' + JSON.stringify(SOUNDS) + ';\n');
fs.writeFileSync(path.join(OUT, 'lines.js'), '// What Sofia can say. Made by scripts/sofia/lips.mjs from scripts/sofia/lines.json; each line is recorded once in v/ (free voice: Kokoro, af_heart).\nexport const LINES = ' + JSON.stringify(LINES, null, 1) + ';\n');
console.log(`${made} lines measured, ${kept} kept. Words without a sound in the dictionary: ${none.join(' ') || 'none'}`);
