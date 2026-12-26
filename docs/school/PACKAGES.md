# Packages and their licences

One line for each package that we chose ourselves. What they bring along stands in `school/requirements.txt` and `frontend/package-lock.json`.

| Package | Version | Licence | What for |
|---|---|---|---|
| fastapi, uvicorn, pydantic, python-multipart | see requirements.txt | MIT, BSD-3, MIT, Apache-2.0 | the service |
| psycopg with its pool | 3.3.11 | LGPL-3.0: used as it is, unchanged | the database |
| pixeltable-pgserver | 0.7.2 | Apache-2.0; holds PostgreSQL 16 (PostgreSQL licence) and pgvector (PostgreSQL licence) | PostgreSQL on a PC without installing it. A server has its own |
| segno | 1.6.6 | BSD-3-Clause | the QR to join a class (module 2) |
| wsproto | 1.3.2 | MIT | WebSockets in plain Python: the screens of a class (uvicorn) and the line to module 1 (module 2) |
| pytest, httpx | see requirements.txt | MIT, BSD-3 | tests |
| SecLists, three lists of common passwords (data, not code) | master, copied on 2026-12-27 | MIT, text in school/modules/people/common-passwords.LICENSE | the passwords of 12 and more signs that a new password may not be (module 3) |
| react, vite, typescript | see package.json | MIT, MIT, Apache-2.0 | the pages, as in the website |
| axe-core, playwright-core | see package.json | MPL-2.0, Apache-2.0 | only for checks, never in the product |
| pypdf | 7.4.2 | BSD-3-Clause, pure Python, no other package; released 19 December 2026 | module 4: the text of PDF files, page by page |
| sympy | 1.14.0 | BSD-3-Clause; needs mpmath; the same version as trainer/requirements.txt | module 4: sums in an answer are checked and worked out |
| mpmath | 1.3.0 | BSD-3-Clause, pure Python | needed by sympy |
