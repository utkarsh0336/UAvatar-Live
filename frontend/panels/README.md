# Management panels (design prototype)

Four internal panels of UAvatar in one page: **Admin, Dev, Quality, Live**. A prototype with made-up data: no server, no real sign-in, no model, no GPU. It is not part of the website and not linked from it; the website and the education portals are unchanged.

| From `frontend/` | |
|---|---|
| `npm run panels` | the page while you work on it, port 5310 |
| `npm run test:panels` | rules of the release: who may do what, which version goes back |
| `npm run build:panels` | types, then one file: `panels/dist/index.html` |
| `npm run verify:panels` | Chrome walks through every page, tab and dialog at 1440, 1366 and 390 pixels: errors, sideways scrolling, accessibility, and the whole way of one release. Part by part: `walk`, `pages`, `dialogs <panel>`, `states`. `LOOK=dark` before it: the dark look |

- `src/model.ts`: the rules. A version is frozen when Dev submits it; its **seal** (a fingerprint of its content) has to be the same at the certificate, the approval and the publishing.
- `src/data`: the made-up people, companies and results. `src/kit`: the parts of every page. `src/pages`: one file for each panel. `src/nav.ts`: the sidebar.
- Design system: `.interface-design/system.md` in the root of the repository.
- From the website: brand mark, icons, dialog, colours, font.

Simulated: sign-in and roles, all actions, tests, voices (the voice of the browser), faces (drawn), numbers. A real panel needs accounts and roles on the server, a store for versions with real fingerprints, a test runner, the publishing service and live numbers without the content of calls.
