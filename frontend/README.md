# UAvatar-Live frontend (local preview)

React + TypeScript + Vite. The flow is **Sign in → Choose Nancy → Check microphone → Join the avatar call**.

> **Preview / scaffolding.** Sign-in is not wired, and call states are simulated by `PreviewSession`. Nancy appears as a **still portrait**: no live avatar, audio, captions or network session is connected, and the UI labels all of this as "Preview". This is not the live-avatar milestone.

## Run
```bash
cd frontend
npm install
npm run link-media        # copies the authorized private portrait into public/local-media/ (git-ignored)
npm run dev               # http://127.0.0.1:5173/
```
`link-media` reads `%USERPROFILE%/Documents/UAvatar-private/fh-pro-smoke-01/presenter.png` by default, or a path you pass with `npm run link-media -- <path>`. It only reads the original and checks the copy's SHA-256. If the portrait is not linked, the UI shows a labelled placeholder.

## Verify
With the dev server running:
```bash
npm run verify -- <outDir>
```
This runs headless Chrome with fake devices and checks:
- the full flow at 1440×900 and 390×844;
- a denied microphone permission;
- that every camera and microphone track is stopped after End call and after backing out of pre-call.

It also saves screenshots to `<outDir>`. They contain the private portrait, so keep them out of Git.

## Structure
- `src/theme.css`: design tokens (colour, spacing, type, radius, focus, motion). Components use only these.
- `src/session/types.ts`: the `AvatarSession` interface the UI depends on.
- `src/session/previewSession.ts`: the simulated implementation. `createSession()` is the single switch point for the future self-hosted WebRTC session.
- `src/media/media.ts`: plain-language permission errors, device listing and track cleanup.
- `src/avatars.ts`: the avatar registry. Only avatars that exist are listed; add a profile to add a card.
- `src/screens/*`: SignIn, AvatarSelect, PreCall, CallRoom.
