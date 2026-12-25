# Tools for Sofia

Everything here runs on your own computer and is free. The website does not need these files. Run the commands in the folder `frontend`.

## Her lines

- `lines.json`: everything she can say. `[smile]`, `[warm]`, `[nod]`, `[brow]` and the other words in brackets set her look at that place; they are not spoken.
- `record.py`: speaks a line with the free voice Kokoro (`af_heart`) and writes the MP3 for the website, and a WAV into `wav/` (git-ignored).
- `lips.mjs`: measures in the WAV when each letter is spoken and writes `lines.js` and `lips.js`.

Change or add a line:

1. Edit `scripts/sofia/lines.json`.
2. `python scripts/sofia/record.py <id>`, or `--new` for every line without a recording
3. `node scripts/sofia/lips.mjs`
4. For a new meaning, add in `public/assets/sofia/v1/brain.js` a row to `ANSWERS`, and to `SETS` if there are several lines for it. If it is a fact about UAvatar, add it to `FACTS` too, and to `MORE` and `NEXT` for the talk that follows. Then add a few sentences to `SAID` in `scripts/verify-sofia-brain.mjs`.
5. The home page shows the number of lines (`LINES`) and example talks (`TALKS`), both in `src/screens/Home.tsx`. The examples are her real lines.
6. `node scripts/verify-sofia-brain.mjs` checks all of this in about a second.

## Her picture

- `hair.mjs`: makes `faces/sofia.bin` from the face as it was before: hair beside the neck, parting, edge of the jaw, calmer skin.
  `git show 446315a:frontend/public/assets/sofia/v1/faces/sofia.bin > before.bin`, then `node scripts/sofia/hair.mjs before.bin`
- `room.py`: models and renders the room behind her with Blender: `blender --background --factory-startup --python scripts/sofia/room.py -- room.png`
- `room.mjs`: writes `img/room.jpg` from that picture and takes the still picture `img/poster.jpg`, with `npm run dev` running: `node scripts/sofia/room.mjs room.png`. Without a picture it only takes a new still picture. Do this after every change of her face or of the room: the page shows the still picture first, and nobody should see it change to the live face.

## After a release

The server tells browsers to keep files under `/assets/` for a year. If you change a file in `public/assets/sofia/v1/` after a release, rename the folder to `v2`, here and wherever `git grep sofia/v1` finds it.

## Where the parts come from

`openavatar-align.js` belongs to the project that made her face and the viewer (Apache-2.0; only the path of the viewer was changed). `lexicon/cmudict.txt` is the CMU Pronouncing Dictionary. All sources and licences are in `public/assets/sofia/v1/licences/`.

`visitor.mjs` is the simulated visitor of the tests: a voice made of noise, and a stand-in for the browser's speech recognition with the timing of the real one.
