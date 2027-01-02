# Design system: UAvatar management panels

One system for the four internal panels Admin, Dev, Quality and Live. Code: `frontend/panels` (styles `src/kit/kit.css`, parts `src/kit/kit.tsx`). The website and the education module have their own look; this file is not about them.

## Direction

**Personality:** Precision & Density (skill interface-design, `reference/examples/system-precision.md`)
**Foundation:** neutral, very slightly violet grey. Light only, as ordered.
**Depth:** lines only. Only what floats (menu, drawer, dialog, message) has one shadow, `--float`.

- **Who:** a platform owner who approves money and releases; a developer who shapes a voice; a tester who signs for one exact version; an operator who watches calls. All of them use it for hours.
- **What:** bring one exact version of an avatar from development to live calls, and back, without anybody skipping a gate.
- **Feel:** the control room behind a studio. Calm, exact, close together.
- **Domain:** take, audition, cue, standby, tally light, gate, seal, rollback, interruption, turn.
- **Colour world:** UAvatar's violet stage light, white call sheets, green tally, amber standby, red fault, blue cue light.
- **Signature:** the **seal**. Each version has a fingerprint, drawn as a tiny waveform with eight digits. The same seal stands in all four panels; another content has another waveform, and an approval holds only for the one that was tested. With it goes the **release line**: Dev, Quality, Admin, Staging, Live.
- **Rejected defaults:** four equal number cards with icons → one ruled strip of figures, and the work that waits leads the page. A colour for each panel → one accent; name and icon tell the panels apart. Charts for decoration → a chart only against a limit, else a table, a gate matrix or a meter.

## Tokens

- **Spacing:** 4, 8, 12, 16, 20, 24. Boxes 12 inside, 12 between, page 16.
- **Text:** `--ink`, `--ink-2` (supporting), `--ink-3` (metadata, 5.4:1 on white), `--ink-4` (decoration only).
- **Surface:** `--desk` page and sidebar, `--paper` boxes, `--inset` wells, `--hover`.
- **Lines:** `--seam` 9 %, `--seam-2` 16 %, `--field` edge of an input (3.4:1).
- **Accent:** `--stage` (brand violet 700, from `frontend/src/theme.css`), washes violet 50 and 100. For: the main action, where you are, the step that is now, the seal. Nothing else.
- **State:** `--tally` good, `--standby` careful, `--fault` bad, `--cue` information. Always with a sign and a word.
- **Radius:** 4 controls, 6 boxes, 8 what floats.
- **Type:** Cal Sans UI (brand font, has figures of equal width), 11, 12, 13 (base), 14, 16, 18, 20; 400, 500, 600. Mono only for seals and ids.
- **Motion:** 120 to 220 ms, `cubic-bezier(.23, 1, .32, 1)`, only transform and opacity; none with reduced motion.

## Parts

| Part | Values |
|---|---|
| Sidebar | 232 px, folded 56 px; rows 30 px; same ground as the page. Under 900 px a drawer |
| Top bar | 48 px: panel, module, search, demo, messages, account |
| Button | 32 px, 0 12 px, radius 4, 13/500. One filled button on a page. Small: 26 px |
| Input | 32 px, edge `--field`. Phone: 44 px high, 16 px letters |
| Box | line, radius 6, head 40 px, 12 inside |
| Figures | one ruled strip, label 12, figure 18/600. Each figure leads somewhere |
| Table | head 32 px, rows 38 px, cells 6 12. Under 640 px one block for each row |
| Status | sign and word in the colour of the state, no pill. Pill (`tag`) only for kinds |
| Meter | violet, amber from 85 %, red only at the limit or over it. In a table without the second number |
| Gates | six small buttons, name and "proven of all"; three in a row on a phone |
| Drawer, dialog | the project's own `Dialog` (native `<dialog>`), dressed here |
| States | loading, empty, error, no access, switched off: one part each, for every page (`Page`) |

## Two looks

`data-look="light|dark"` on `<html>`, set in `index.html` before the first picture, kept in `localStorage` (`uav-panels-look`). Light is the start. The button (sun or moon) is in the top bar, at the door and at the sign-in; on a phone in the account menu. Only tokens change, no part has rules of its own.

| Token | Light | Dark |
|---|---|---|
| `--desk`, `--paper` | #fafafb, #fff | #121116, #19181e; what floats #1f1e25 |
| `--stage` (lines, links, marks) | violet 700 | #b3a0fb |
| `--fill` (filled button, white word on it) | violet 700 | #7442dc |
| `--on-ink` | white | the paper: message and count are light on dark |
| `--backdrop` (behind a drawn avatar) | #f4f4f6 | #6a6775, so that dark hair stays visible |

## Decisions

| Decision | Why | Date |
|---|---|---|
| A disabled action says why | The rules are the product; a grey button without a reason teaches nothing | 2027-01-02 |
| A result names its source | A stand-in, a simulation, a GPU run and a live call are never the same proof | 2027-01-02 |
| No photos of the avatars | The page can be public. A drawn rig stands in, and says so | 2027-01-02 |
| The demo mark stays in the top bar | Every number is made up; nobody may take one for a measurement | 2027-01-02 |
| Panels do not link into each other's work | Each has its own door, people and rights; only the walkthrough leads across | 2027-01-02 |
