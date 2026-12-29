# Tools for Sofia

The live character uses the front-facing OpenIris Iris v26 avatar under the name Sofia.
The Sofia Vite configuration prepares the verified file in ignored local media on first launch.
This takes one 47.7 MB download. The browser loads it from the same site.
For an ordinary Vite build run `node scripts/sofia/iris.mjs` from frontend before building; `deploy/hostinger/Dockerfile` does it by itself.
For offline setup pass the path of an already downloaded Iris v26 full.bin to that script.
Keep the local-media/sofia/iris-26.bin file with the built site. See [credits](../../public/assets/sofia/v2/credits.html).
The old hair and shirt tools below apply only to the earlier character.

## Local live answers on Windows

Use a separate checkout of the `sofia` branch. Install Python 3.12, Node.js with npm and FFmpeg on your own computer if needed. First review the [voice terms](../../public/assets/sofia/v2/licences/supertonic.txt) and [credits](../../public/assets/sofia/v2/credits.html). From the root of this checkout run the following command.

```powershell
py -3.12 frontend/scripts/sofia/local.py --setup
```

The first run needs internet for packages and models. Allow roughly 5 GB of downloads plus space for extracted files. The launcher reserves at least 100 GB for the trainer. It uses the standalone Windows x64 Ollama zip, a private virtual environment, CPU inference and a sibling folder named `sofia-local`. It does not replace any installed Ollama service. No login or API key is needed.

Open [the home page](http://127.0.0.1:5290/?session=preview), press **Talk to Sofia live** and speak or type in English. Try “What causes the tides?” and “Can you give me an example?” Stop the launcher with Ctrl+C. Next time use the same command without `--setup`. On a machine already running this preview, use the link directly. The isolated preview starts Sofia only. Nancy and trainer-only images require the full application.

- The usual application defaults to `SOFIA_LIVE=0`. With `SOFIA_LIVE=1`, point `SOFIA_VOICE_DIR` to the extracted Supertonic 3 int8 folder. The service needs the same checkout's CMU dictionary, FFmpeg and the Python dependencies. The Ollama endpoint defaults to `http://127.0.0.1:11634`. Both `qwen3.5:2b` and `all-minilm:22m` must already be present. Model processing stays local.
- The browser probes the switch without submitting any question. When enabled, an unmatched question and up to eight recent exchanges go to the local service. The app keeps them in memory during the talk and does not write them to a log. The browser's own speech recognition may use an external provider. Use typing to avoid speech recognition.
- The input and output filters are conservative rules. AI answers can be wrong. The recorded guide is available even if the live service is disabled. The optional stream uses one JSON object per line, with either a reviewed clip id or text, base64 WAV, a phone track and motion. New questions stop the previous request.

## Rehearsal film

This is a stand-in made from the drawn avatar. The normal page uses the 3D face. Use a local Python environment with OpenCV, NumPy and MediaPipe Tasks, a licensed MediaPipe face landmarker and FFmpeg. From the project root run

```sh
python frontend/scripts/sofia/film.py path/to/recording.webm path/to/timing.json path/to/face.task
```

The recording must be a continuous view of the stage with one visible face. The timing file gives a pixel rectangle `box` with x, y, width and height. Include `said` entries with a prepared line id in `line`, start time `t` in milliseconds and optional seek offset `from` in seconds. Alternatively supply `phones` with `phone`, `start` and `end` in seconds from the start of the video. The tool extracts two minutes of 25 fps frames and facial landmarks, then trains a small phone-to-texture model on the CPU. The output including all model files stays in the ignored `frontend/public/local-media/sofia` folder. Open [the labelled rehearsal](http://127.0.0.1:5290/?session=preview&sofiaFilm=rehearsal). The mouth can look blurry, and the background clip repeats. Only use the rehearsal locally.

## Prepared playback only

Open [preview.html](preview.html) directly from a checkout to hear the selected voice and see the still portrait. The website plays the bundled MP3s and JSON tracks without a synthesis server. For the moving face, run the following in `frontend` with Node installed.

```sh
npm ci
npx vite --config vite.sofia.config.ts --host 127.0.0.1
```

Visit http://127.0.0.1:5290/?session=preview and choose **Talk to Sofia live**. Typing works without microphone access. Browser speech recognition can send speech to the browser provider. No model weights are needed for playback.

Run the remaining commands in `frontend` only to change the prepared voice library.

## Her lines

- `lines.json`: the prepared voice library. `[smile]`, `[warm]`, `[nod]`, `[brow]` and the other words in brackets set her look at that place; they are not spoken.
- `record.py`: speaks a line with Supertonic 3 (speaker 2, speed 0.93, pitch-preserving tempo adjusted from 0.9294 to keep longer lines near 170–181 words a minute) and writes the MP3 for the website, and a WAV into `wav/` (git-ignored).
- `lips.mjs`: measures in the WAV when each letter is spoken and writes `lines.js` and `lips.js`.

Change or add a line:

1. Edit `scripts/sofia/lines.json`.
2. For authoring only, use Python with the backend requirements, `sherpa-onnx==2.0.4`, numpy, soundfile and FFmpeg. Read the [Open RAIL-M terms](../../public/assets/sofia/v2/licences/supertonic.txt) before using the [int8 Supertonic 3 model](https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/sherpa-onnx-supertonic-3-tts-int8-2026-05-11.tar.bz2). Extract the model outside the repository. Run `python scripts/sofia/record.py --model /path/to/extracted-model hi_1` or use `--new` or `--all` instead of the id. Keep the weights and intermediate WAV files out of Git.
3. `node scripts/sofia/lips.mjs` updates the text and fallback letter times. Then run `python scripts/sofia/tracks.py` with the backend dependencies to regenerate all phoneme, expression and body tracks, or append the changed ids. Run `node scripts/verify-sofia-tracks.mjs`.
4. For a new meaning, add in `public/assets/sofia/v2/brain.js` a row to `ANSWERS`, and to `SETS` if there are several lines for it. If it is a fact about UAvatar, add it to `FACTS` too, and to `MORE` and `NEXT` for the talk that follows. Then add a few sentences to `SAID` in `scripts/verify-sofia-brain.mjs`.
5. The home page shows the number of lines (`LINES`) and example talks (`TALKS`), both in `src/screens/Home.tsx`. The examples are her real lines.
6. `node scripts/verify-sofia-brain.mjs` checks all of this in about a second.

## Her picture

- `hair.mjs`: makes `faces/sofia.bin` from the face as it was before: hair beside the neck, parting, edge of the jaw, calmer skin.
  `git show 446315a:frontend/public/assets/sofia/v1/faces/sofia.bin > before.bin`, then `node scripts/sofia/hair.mjs before.bin`
- `room.py`: models and renders the room behind her with Blender: `blender --background --factory-startup --python scripts/sofia/room.py -- room.png`
- `room.mjs`: takes the still picture from the live face, room and navy top. Start `npx vite --config vite.sofia.config.ts`, then run `node scripts/sofia/room.mjs`. Do this after every change of her face or of the room: the page shows the still picture first, and nobody should see it change to the live face.

## After a release

The server tells browsers to keep files under `/assets/` for a year. If you change a file in `public/assets/sofia/v2/` after a release, rename the folder to `v3` with `git mv`, here and wherever `git grep sofia/v2` finds it.

## Where the parts come from

`openavatar-align.js` belongs to the project that made her face and the viewer (Apache-2.0; only the path of the viewer was changed). `lexicon/cmudict.txt` is the CMU Pronouncing Dictionary. All sources and licences are in `public/assets/sofia/v2/licences/`.

`visitor.mjs` is the simulated visitor of the tests: a voice made of noise, and a stand-in for the browser's speech recognition with the timing of the real one.
