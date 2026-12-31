# Packages and their licences

One line for each package that we chose ourselves. What they bring along stands in `school/requirements.txt` and `frontend/package-lock.json`.

| Package | Version | Licence | What for |
|---|---|---|---|
| fastapi, uvicorn, pydantic, python-multipart | see requirements.txt | MIT, BSD-3, MIT, Apache-2.0 | the service |
| psycopg with its pool | 3.3.11 | LGPL-3.0: used as it is, unchanged | the database |
| pixeltable-pgserver | 0.7.2 | Apache-2.0; holds PostgreSQL 16 (PostgreSQL licence) and pgvector (PostgreSQL licence) | PostgreSQL on a PC without installing it. A server has its own. Nobody uses its `vector` yet, and on Linux nobody can: that library was built for processors with AVX-512 and ends the whole database on others (27 December 2026). Who needs vectors builds pgvector with `OPTFLAGS=""` first |
| segno | 1.6.6 | BSD-3-Clause | the QR to join a class (module 2) |
| wsproto | 1.3.2 | MIT | WebSockets in plain Python: the screens of a class (uvicorn) and the line to module 1 (module 2) |
| pytest, httpx | see requirements.txt | MIT, BSD-3 | tests |
| SecLists, three lists of common passwords (data, not code) | master, copied on 2026-12-27 | MIT, text in school/modules/people/common-passwords.LICENSE | the passwords of 12 and more signs that a new password may not be (module 3) |
| react, vite, typescript | see package.json | MIT, MIT, Apache-2.0 | the pages, as in the website |
| axe-core, playwright-core | see package.json | MPL-2.0, Apache-2.0 | only for checks, never in the product |
| openpyxl (with et-xmlfile) | 3.1.5 (2.0.0) | MIT (MIT); pure Python, last release 8 June 2024 | module 18: the Excel template, the export, and a whole school from one Excel file |
| Rubik, Hebrew and Arabic letters (from @fontsource-variable/rubik, two files copied, no package installed) | 6.0.0, of 25 December 2026; font by the Rubik Project Authors | SIL Open Font License 1.1: may be bundled and sold with software, not sold alone; licence beside the files | the letters of Hebrew and Arabic in the school pages, also without internet: `frontend/src/school/kit/fonts`, licence `fonts/OFL.txt` |
| Playpen Sans, Latin, Hebrew and Arabic letters (three files of Google Fonts, copied, no package installed) | copied 31 December 2026; font by the Playpen Sans Project Authors (TypeTogether) | SIL Open Font License 1.1, as Rubik; licence in `frontend/src/school/kit/fonts/OFL.txt` | the handwriting on the teacher's board, only the words that a page writes there |
| pypdf | 7.4.2 | BSD-3-Clause, pure Python, no other package; released 19 December 2026 | module 4: the text of PDF files, page by page |
| sympy | 1.14.0 | BSD-3-Clause; needs mpmath; the same version as trainer/requirements.txt | module 4: sums in an answer are checked and worked out; module 21: every sum of a lesson |
| mpmath | 1.3.0 | BSD-3-Clause, pure Python | needed by sympy |
| psutil | 7.2.2, already in requirements.txt (it comes with pixeltable-pgserver); no new package | BSD-3-Clause | module 15: memory, processor and disk of this PC, only read |
| onnxruntime-web | 1.31.1 | MIT; brings onnxruntime-common, platform, protobufjs, flatbuffers, long, guid-typescript (MIT, BSD-3, Apache-2.0, ISC) | module 10: runs the two models of the camera in the browser, on the processor, in a worker. Not `@mediapipe/tasks-vision` (Apache-2.0): its version 1.5.0 reports its use to a server of Google every minute (`odml.pa.googleapis.com/v1/log` in `vision_bundle.mjs`), and nothing of the camera may go to another company |
| NanoDet-Plus-m 1.5x 416, `object_detection_nanodet_2022nov.onnx` (3.8 MB, a model, not in git) | OpenCV Zoo, loaded 27 December 2026 | Apache-2.0: the page of its folder in the OpenCV Zoo says it for all files there, so for the weights too, which it does not name by themselves; the licence of the original (RangiLyu/nanodet) is Apache-2.0 as well; trained on COCO; licence files read 27 December 2026 | module 10: finds people in a picture. `school/modules/camera/models.py` has the address and the SHA-256 |
| Pose network of MediaPipe (BlazePose), `pose_estimation_mediapipe_2023mar.onnx` (5.6 MB, a model, not in git) | OpenCV Zoo, loaded 27 December 2026 | Apache-2.0: the page of its folder says it for all files there; the model is by Google; licence file read 27 December 2026 | module 10: where nose, elbows and wrists of a body are, to see a raised hand. Module 1 has the same file |
