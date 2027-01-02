"""UAvatar's own admin (role platform_admin) gets a start code here, on the computer of the service, never through a page:

    python -m school.modules.people platform <e-mail> "<name>"

It makes the person if there is none, and prints a start code that works once, for 14 days. With it the admin chooses a password at the sign-in ("Card from school")
and sets up the second factor; without the second factor nobody gets in.

    python -m school.modules.people stop-all

Ends every sign-in of everybody, in all schools (docs/school/security/INCIDENTS.md). The passwords stay; everybody signs in once more.
"""
from __future__ import annotations

import sys
from datetime import timedelta

from school import db

from . import guard
from .api import START_DAYS, stop_all


def platform(email: str, name: str) -> str:
    with db.pool().connection() as c:  # as the owner: nobody else may make people of UAvatar
        row = c.execute("""insert into core.platform_person (shown_name, email) values (%s, %s) on conflict (email) do update set shown_name = excluded.shown_name
                           returning id, uid""", (name, email.strip().lower())).fetchone()
        code = guard.new_code(3)
        c.execute("""insert into people.platform_secret (id, start_code, start_until) values (%s, %s, now() + %s)
                     on conflict (id) do update set start_code = excluded.start_code, start_until = excluded.start_until""",
                  (row["id"], guard.keyed("start", str(row["id"]), code), timedelta(days=START_DAYS)))
    return f"{row['uid']}  {email}  start code {code}  (once, {START_DAYS} days)"


if __name__ == "__main__":
    if sys.argv[1:] == ["stop-all"]:
        print(f"{stop_all()} sign-ins were ended.")
        sys.exit(0)
    if len(sys.argv) != 4 or sys.argv[1] != "platform":
        sys.exit(__doc__)
    db.migrate()
    print(platform(sys.argv[2], sys.argv[3]))
