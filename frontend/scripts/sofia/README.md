# Sofia's lines

- `lines.json`: everything she can say. `[smile]`, `[warm]`, `[nod]`, `[brow]` and `[concern]` set her look at that word; they are not spoken.
- `record.py`: speaks a line with the free voice Kokoro (`af_heart`).
- `lips.mjs`: measures when each letter is spoken and writes `lines.js` and `lips.js`.

Change or add a line (from the `frontend` folder):

1. Edit `scripts/sofia/lines.json`.
2. `python scripts/sofia/record.py <id>`
3. `node scripts/sofia/lips.mjs`
4. For a new line: add a row to `ANSWERS` (and `OFFERS` if "yes" should lead on) in `public/assets/sofia/v1/brain.js`.
5. After a release, rename the folder `v1` to `v2` here, in `src/sofia/engine.ts`, in `openavatar-align.js`, `record.py` and `lips.mjs`, because browsers keep the old files for a year.

`openavatar-align.js` is from OpenIris (Apache-2.0); only the path of the viewer was changed. `lexicon/cmudict.txt` is the CMU Pronouncing Dictionary (its licence is in `public/assets/sofia/v1/licences/cmudict.txt`).
