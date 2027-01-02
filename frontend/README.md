# UAvatar-Live frontend

React + TypeScript + Vite. The flow is **first page → choose Nancy → check the microphone → join the voice call**. There is no page for a name or a code before that. On a server with an access code, a small window asks for the code when somebody starts a call.

- **First page:** Sofia, an AI avatar, talks to the visitor right on the page. Her face is drawn in the browser (WebGL2), her answers are lines recorded in advance and picked by rules. She is a guide for the site and **not** the live-avatar milestone.
- **Nancy:** a live **voice** call. The visitor sees her still portrait. The other two ways to reply on the microphone page depend on the server and are labelled there.
- **Create your own avatar** (`#create`): all pages of the custom module as a **preview**. Nothing is uploaded, trained or paid; every page says so. The times and costs shown are the estimates of the plan.

> With `?session=preview` in the address the call is simulated by `PreviewSession`: a still portrait and simulated states, labelled "Preview" on the page. The tests use it.

## Run
```bash
cd frontend
npm install
npm run link-media        # copies the authorized private portrait into public/local-media/ (git-ignored)
npm run dev               # http://127.0.0.1:5173/
```
`link-media` reads `%USERPROFILE%/Documents/UAvatar-private/fh-pro-smoke-01/presenter.png` by default, or a path you pass with `npm run link-media -- <path>`. It only reads the original and checks the copy's SHA-256. If the portrait is not linked, the UI shows a labelled placeholder.

### Private pictures and sounds
They are git-ignored, so a fresh clone does not have them. Without them the page shows the first letter of the name instead of a picture. Put them into `public/local-media/`:

| File | What it is |
|---|---|
| `noa.jpg`, `eitan.jpg` | 1280 x 720, the AI teachers at the board (AI-made, from the owner's reference photos) |
| `riya.jpg`, `daniel.jpg`, `meera.jpg`, `kabir.jpg` | 480 x 480, planned avatars (from the presenters of our own prototype, whose texts call them fictional) |
| `studio/eitan/`, `studio/noa/` | the sample photos of the custom module |
| `studio/voices/`, `studio/lesson/` | the voice samples and the example lessons of the custom module |

A hosted server delivers `/local-media/` from its private media folder. These files have to be copied there too.

## Verify
With the dev server running (or the production build: `npm run build`, `npm run preview` and `BASE_URL=http://127.0.0.1:4173/?session=preview`). `BROWSER=msedge` takes Edge instead of Chrome.

| Command | Checks |
|---|---|
| `npm run verify -- <outDir>` | the simulated call on desktop and phone, a denied microphone, and that every track is stopped after the call |
| `node scripts/verify-site.mjs` | every link and menu, the questions, Back and Forward, the keyboard, eight widths, contrast, pictures |
| `node scripts/verify-sofia.mjs <outDir>` | Sofia's card, her live face, the talk window, the cards, the access code, the phone |
| `node scripts/verify-sofia-talk.mjs` | 14 spoken talks with a simulated visitor: she answers once, never repeats herself, can be interrupted |
| `node scripts/verify-sofia-brain.mjs` | what she understands, and that every line has a recording (no browser needed) |
| `node scripts/verify-sofia-speed.mjs` | how long she needs to answer |
| `node scripts/verify-studio.mjs <outDir>` | the whole way through the preview of the custom module: start the website with `VITE_TRAINER=0` for it, if `.env.local` has the switch |
| `node scripts/verify-trainer.mjs <outDir>` | the same way with the service of [trainer](../trainer/README.md): with the mouse, with the keyboard alone, on a phone, in two windows, and with a lost connection. It starts everything by itself and needs the private sample files |

The pictures in `<outDir>` contain private portraits, so keep them out of Git. The spoken talks run in real time, 14 at once: do not start other tests beside them. Tools to change Sofia's lines and her picture: `scripts/sofia/README.md`. The older tests (`verify-voice`, `verify-conversation`, …) need the backend, and some of them paid services; `scripts/enter.mjs` leads them from the first page to the microphone check.

## Structure
- `src/theme.css`: design tokens (colour, spacing, type, radius, focus, motion). Components use only these.
- `src/App.tsx`: the pages, the browser's Back and Forward, and the access code.
- `src/screens/*`: Home, AvatarSelect, PreCall, CallRoom.
- `src/home/*`: header, cards, tabs and drawings of the first page (`home.css`).
- `src/sofia/*`: the talk window and the corner; the engine itself is in `public/assets/sofia/v4/` (scripts) and `v3/` (recordings, pictures, brain) and is loaded with a script tag.
- `src/studio/*`: "Create your own avatar", the preview; `data.ts` holds its example numbers. This is what the public website shows.
- `src/studio/trainer/*`: the same pages for the service of [trainer](../trainer/README.md), in development only, with `VITE_TRAINER=1` in `.env.local`. `api.ts` is the only file that talks to it;
  its types are in `contract.ts`, made by `python -m trainer contract`.
- `src/avatars.ts`: the avatars. Only avatars that can be called are in `AVATARS`; `TEACHERS` and `PLANNED` are shown as "In the making" and "Planned".
- `src/session/types.ts`: the `AvatarSession` interface the UI depends on.
- `src/session/previewSession.ts`: the simulated implementation. `createSession.ts` beside it is the single switch point between it and the real calls.
- `src/media/media.ts`: plain-language permission errors, device listing and track cleanup.
