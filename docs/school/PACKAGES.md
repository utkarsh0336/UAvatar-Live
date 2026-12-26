# Packages and their licences

One line for each package that we chose ourselves. What they bring along stands in `school/requirements.txt` and `frontend/package-lock.json`.

| Package | Version | Licence | What for |
|---|---|---|---|
| fastapi, uvicorn, pydantic, python-multipart | see requirements.txt | MIT, BSD-3, MIT, Apache-2.0 | the service |
| psycopg with its pool | 3.3.11 | LGPL-3.0: used as it is, unchanged | the database |
| pixeltable-pgserver | 0.7.2 | Apache-2.0; holds PostgreSQL 16 (PostgreSQL licence) and pgvector (PostgreSQL licence) | PostgreSQL on a PC without installing it. A server has its own |
| pytest, httpx | see requirements.txt | MIT, BSD-3 | tests |
| react, vite, typescript | see package.json | MIT, MIT, Apache-2.0 | the pages, as in the website |
| axe-core, playwright-core | see package.json | MPL-2.0, Apache-2.0 | only for checks, never in the product |
| sympy, mpmath | 1.14.0, 1.3.0 | BSD-3-Clause, BSD-3-Clause; pure Python, as in trainer/requirements.txt | M21: every sum of a lesson is checked, with the reader of trainer/live/sums.py |
