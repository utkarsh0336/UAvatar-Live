# Tools for Sofia

Open [preview.html](preview.html) directly from a checkout to hear the selected voice and see the still portrait. The website plays the bundled MP3s and JSON tracks without a synthesis server. For the moving face, run the following in `frontend` with Node installed.

```sh
npm ci
npx vite --config vite.sofia.config.ts --host 127.0.0.1
```

Visit http://127.0.0.1:5290/?session=preview and choose **Talk to Sofia live**. Typing works without microphone access. Browser speech recognition can send speech to the browser provider. No model weights are needed for playback.

Run the remaining commands in `frontend` only to change the prepared voice library.

## Her lines

- `lines.json`: everything she can say. `[smile]`, `[warm]`, `[nod]`, `[brow]` and the other words in brackets set her look at that place; they are not spoken.
- `record.py`: speaks a line with Supertonic 3 (speaker 2, speed 0.93, pitch-preserving tempo adjusted from 0.9294 to keep longer lines near 170–181 words a minute) and writes the MP3 for the website, and a WAV into `wav/` (git-ignored).
- `lips.mjs`: measures in the WAV when each letter is spoken and writes `lines.js` and `lips.js`.

Change or add a line:

1. Edit `scripts/sofia/lines.json`.
2. For authoring only, use Python with the backend requirements, `sherpa-onnx==2.0.4`, numpy, soundfile and FFmpeg. Read the [Open RAIL-M terms](../../public/assets/sofia/v1/licences/supertonic.txt) before using the [int8 Supertonic 3 model](https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/sherpa-onnx-supertonic-3-tts-int8-2026-05-11.tar.bz2). Extract the model outside the repository. Run `python scripts/sofia/record.py --model /path/to/extracted-model hi_1` or use `--new` or `--all` instead of the id. Keep the weights and intermediate WAV files out of Git.
3. `node scripts/sofia/lips.mjs` updates the text and fallback letter times. Then run `python scripts/sofia/tracks.py` with the backend dependencies to regenerate all phoneme, expression and body tracks, or append the changed ids. Run `node scripts/verify-sofia-tracks.mjs`.
4. For a new meaning, add in `public/assets/sofia/v1/brain.js` a row to `ANSWERS`, and to `SETS` if there are several lines for it. If it is a fact about UAvatar, add it to `FACTS` too, and to `MORE` and `NEXT` for the talk that follows. Then add a few sentences to `SAID` in `scripts/verify-sofia-brain.mjs`.
5. The home page shows the number of lines (`LINES`) and example talks (`TALKS`), both in `src/screens/Home.tsx`. The examples are her real lines.
6. `node scripts/verify-sofia-brain.mjs` checks all of this in about a second.

## Her picture

- `hair.mjs`: makes `faces/sofia.bin` from the face as it was before: hair beside the neck, parting, edge of the jaw, calmer skin.
  `git show 446315a:frontend/public/assets/sofia/v1/faces/sofia.bin > before.bin`, then `node scripts/sofia/hair.mjs before.bin`
- `room.py`: models and renders the room behind her with Blender: `blender --background --factory-startup --python scripts/sofia/room.py -- room.png`
- `room.mjs`: takes the still picture from the live face, room and navy top. Start `npx vite --config vite.sofia.config.ts`, then run `node scripts/sofia/room.mjs`. Do this after every change of her face or of the room: the page shows the still picture first, and nobody should see it change to the live face.

## After a release

The server tells browsers to keep files under `/assets/` for a year. If you change a file in `public/assets/sofia/v1/` after a release, rename the folder to `v2`, here and wherever `git grep sofia/v1` finds it.

## Where the parts come from

`openavatar-align.js` belongs to the project that made her face and the viewer (Apache-2.0; only the path of the viewer was changed). `lexicon/cmudict.txt` is the CMU Pronouncing Dictionary. All sources and licences are in `public/assets/sofia/v1/licences/`.

`visitor.mjs` is the simulated visitor of the tests: a voice made of noise, and a stand-in for the browser's speech recognition with the timing of the real one.
