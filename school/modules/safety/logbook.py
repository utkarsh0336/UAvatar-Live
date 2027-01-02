"""Reading the audit log (module 14, PDF 9.5): lines with filters, what is unusual, whether the chain is whole, and the counting of refused calls.

The office of a school reads its own log, UAvatar's admin only the log of UAvatar itself: each in its own table, behind its own role of the database.
Nobody finds the words of an answer, a question or a voice here: of the details of a line only what is on the list SHOWN comes out, numbers and yes or no apart.
What is not on it is counted ("not shown"), so a new module can never put somebody's words on this page by accident; the search does not look there either.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

import psycopg

from school import db
from school.people import Person

PAGE = 50
UNUSUAL_DAYS = 14  # how far back "unusual" looks
WRONG_SIGN_INS = 5  # by one person on one day
WRONG_FROM_ADDRESS = 20  # from one address on one day, whatever name was typed (only UAvatar sees it)
REFUSED_CALLS = 10  # by one person on one day
EXPORTS = 5  # by one person on one day

# Which words of a line belong to which part of the platform. A word that nobody named here stands for itself.
PARTS: dict[str, tuple[str, ...]] = {
    "people": ("people",), "masters": ("masters",), "classroom": ("session",), "learning": ("quiz", "question", "mark", "marks", "answer"), "lessons": ("lesson",),
    "knowledge": ("knowledge",), "library": ("library",), "studio": ("avatar", "consent", "training", "lead"), "reports": ("report",), "licences": ("licence", "plan", "switch", "invoice"),
    "languages": ("language",), "access": ("access",), "box": ("box",), "camera": ("camera",), "links": ("key", "roster", "account", "school", "year", "class", "student", "source", "lti", "known", "client", "rooms", "person", "teacher", "students", "seats"), "machines": ("machines",),
    "safety": ("safety",), "um": ("um",), "pattern": ("notice",), "professions": ("professions",)}

# Details that may be read: names of things, fixed words, dates. Never the text of an answer, a question, a remark or a talk.
SHOWN = {"step", "kind", "language", "languages", "by", "version", "because", "name", "title", "set", "book", "pages", "before", "after", "role", "roles", "school", "plan", "starts_on", "ends_on",
         "functions", "number", "total", "currency", "paid_on", "paid_was", "key", "place", "person", "why", "verdict", "address", "rows", "days", "format", "scope", "domain", "about", "on",
         "since", "until", "day", "settings", "models", "kinds", "module", "action", "who", "from", "to", "year", "at"}
# Where even a number says too much: which mark a student had before and after is for his teacher.
NOT_OF = {"mark.corrected": {"before", "after"}}
CHANGED_KNOWLEDGE = ("knowledge.set_book_added", "knowledge.set_book_removed", "knowledge.attached", "knowledge.taken_away", "knowledge.withdrawn", "knowledge.avatar_deleted")
CHANGED_RIGHTS = ("masters.rights_changed", "masters.guardian_changed")
# The four questions of the simple pages (/sm/audit, /um/audit), as patterns of LIKE. "changes" is everything that is neither looked at nor a sign-in.
SEEN = ("report.%", "access.seen", "safety.seen", "%.exported", "safety.copy_made", "safety.log_exported", "safety.looked", "safety.school_file_taken")
SIGN_INS = ("people.sign%", "people.factor%", "people.password%", "people.start%", "people.spare%", "people.unlocked")
GROUPS = {"seen": SEEN, "signins": SIGN_INS, "rights": ("%.rights%", "key.%", "switch.%", "um.%", "camera.switched", "safety.may_changed")}
NOBODY = "00000000-0000-0000-0000-000000000000"  # the clean-up from the command line, a test


@dataclass
class Filters:
    module: str = ""
    what: str = ""
    who: str = ""
    text: str = ""
    since: date | None = None
    until: date | None = None
    group: str = ""  # a word of GROUPS, or "changes"

    def values(self) -> dict[str, Any]:
        like = lambda s: "%" + s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        return {"module": self.module, "parts": list(PARTS.get(self.module, (self.module,))), "what": self.what, "who": self.who.strip(), "who_like": like(self.who.strip()),
                "text": self.text.strip(), "text_like": like(self.text.strip()), "since": self.since, "until": self.until, "shown": sorted(SHOWN),
                "group": self.group, "of_group": list(GROUPS.get(self.group, ())), "no_change": [*SEEN, *SIGN_INS]}


@dataclass
class Unusual:
    kind: str  # wrong_sign_ins, wrong_from_address, refused, exports, rights, knowledge
    day: date
    n: int
    last: datetime
    who: str = ""
    who_uid: str = ""
    by: str = ""  # when there is no name: doers()
    address: str = ""
    calls: list[str] = field(default_factory=list)
    module: str = ""  # with this filter the log shows the lines themselves
    what: str = ""
    practice: bool = False


def zone(c: psycopg.Connection, uavatar: bool) -> str:
    """The clock of the school; for UAvatar the clock of the computer on which it runs."""
    return c.execute("select current_setting('TimeZone') as z" if uavatar else "select time_zone as z from core.school").fetchone()["z"]


def _from(uavatar: bool) -> str:
    log, people = ("core.platform_audit", "core.platform_person") if uavatar else ("core.audit", "core.person")
    return f"""from {log} a left join {people} p on p.id = a.person_id
               where (%(module)s = '' or split_part(a.what, '.', 1) = any(%(parts)s)) and (%(what)s = '' or a.what = %(what)s)
                 and (%(group)s = '' or (%(group)s = 'changes' and not a.what like any(%(no_change)s)) or a.what like any(%(of_group)s))
                 and (%(since)s::date is null or a.at >= %(since)s::date::timestamp at time zone %(zone)s)
                 and (%(until)s::date is null or a.at < (%(until)s::date + 1)::timestamp at time zone %(zone)s)
                 and (%(who)s = '' or p.shown_name ilike %(who_like)s or p.uid = upper(%(who)s))
                 and (%(text)s = '' or a.target ilike %(text_like)s
                      or exists (select from jsonb_each_text(a.detail) d where d.key = any(%(shown)s) and d.value ilike %(text_like)s and a.what <> 'mark.corrected'))"""


def lines(c: psycopg.Connection, uavatar: bool, f: Filters, limit: int, offset: int) -> tuple[list[dict], int]:
    values = f.values() | {"zone": zone(c, uavatar), "limit": limit, "offset": offset}
    count = c.execute(f"select count(*) as n {_from(uavatar)}", values).fetchone()["n"]
    rows = c.execute(f"""select a.n, a.at, coalesce(p.shown_name, '') as who, coalesce(p.uid, '') as who_uid, a.person_id::text as doer, a.what, a.target, a.detail {_from(uavatar)}
                         order by a.n desc limit %(limit)s offset %(offset)s""", values).fetchall()
    named(c, uavatar, rows)
    for r in rows:
        r["detail"], r["hidden"] = readable(r["what"], r["detail"])
        r["practice"] = r["detail"].pop("practice", "") == "yes"
    names = _names(c, uavatar, {r["target"] for r in rows} | {i for r in rows for i in _ids(r["detail"])})
    for r in rows:
        r["detail"] = {k: v for k, value in r["detail"].items() if (v := _named(value, names)) not in ("", None, [], {})}
        r["target_name"] = names.get(r["target"]) or next((str(r["detail"][k]) for k in ("title", "name", "set") if AN_ID.fullmatch(r["target"]) and r["detail"].get(k)), "")
        r["module"] = module_of(r["what"])
    return rows, count


def named(c: psycopg.Connection, uavatar: bool, rows: list[dict]) -> None:
    """Rows with `who` and `doer` (the id that the line holds): who stands behind a line without a name, each only when it is true. `by` is
    "" somebody of this list, with his name; itself: the program, no person at all; key: another program, with the name of its key; uavatar: somebody of UAvatar;
    deleted: a person of this school whose data has been deleted; unknown: nothing of the kind, so the page does not say who it was."""
    lost = sorted({r["doer"] for r in rows if not r["who"] and r["doer"] and r["doer"] != NOBODY})
    by: dict[str, tuple[str, str]] = {}
    if lost and not uavatar:
        ids = lambda c, ask: c.execute(ask, (lost,)).fetchall()
        by |= {r["id"]: ("deleted", "") for r in ids(c, "select row_id::text as id from core.tombstone where of_table = 'core.person' and row_id = any(%s::uuid[])")}
        if c.execute("select to_regclass('links.key') is not null as there").fetchone()["there"]:
            by |= {r["id"]: ("key", r["name"]) for r in ids(c, "select id::text as id, name from links.key where id = any(%s::uuid[])")}
        with db.platform() as p:  # a school cannot read this list: only whether it was one of them comes out, never who
            by |= {r["id"]: ("uavatar", "") for r in ids(p, "select id::text as id from core.platform_person where id = any(%s::uuid[])")}
    for r in rows:
        doer = r.pop("doer")
        r["by"], name = ("", "") if r["who"] else ("itself", "") if not doer or doer == NOBODY else by.get(doer, ("unknown", ""))
        r["who"] = r["who"] or name


def module_of(what: str) -> str:
    word = what.split(".")[0]
    return next((m for m, words in PARTS.items() if word in words), word)


def readable(what: str, detail: dict) -> tuple[dict, int]:
    """What may be read of the details, and how many were left out."""
    out: dict[str, Any] = {}
    for key, value in detail.items():
        if key == "practice" and value in ("yes", True):
            out[key] = "yes"
        elif key in NOT_OF.get(what, ()):
            continue
        elif key in SHOWN or key.endswith("_id") or _only_numbers(value):
            out[key] = value if _only_numbers(value) else _short(value)
    return out, len(detail) - len(out)


def _only_numbers(value: Any) -> bool:
    return value is None or isinstance(value, (bool, int, float)) or isinstance(value, dict) and all(_only_numbers(v) for v in value.values())


def _short(value: Any) -> Any:
    if isinstance(value, str):
        return value if len(value) <= 200 else value[:200] + "…"
    if isinstance(value, list):
        return [_short(v) for v in value[:20]]
    if isinstance(value, dict):
        return {k: _short(v) for k, v in list(value.items())[:20]}
    return value


AN_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def _ids(value: Any) -> set[str]:
    if isinstance(value, dict):
        return {i for v in value.values() for i in _ids(v)}
    if isinstance(value, list):
        return {i for v in value for i in _ids(v)}
    return {value} if isinstance(value, str) and AN_ID.fullmatch(value) else set()


def _named(value: Any, names: dict[str, str]) -> Any:
    """An id tells nobody anything: its name stands there, or nothing."""
    if isinstance(value, dict):
        return {k: v for k, one in value.items() if (v := _named(one, names)) not in ("", [], {})}
    if isinstance(value, list):
        return [v for one in value if (v := _named(one, names)) != ""]
    return names.get(value, "") if isinstance(value, str) and AN_ID.fullmatch(value) else value


def _names(c: psycopg.Connection, uavatar: bool, targets: set[str]) -> dict[str, str]:
    """A target is an id or a U Avatar ID: the name that belongs to it, as far as the reader may see it anyway."""
    wanted = [t for t in targets if t]
    if not wanted:
        return {}
    ask = ("""select id::text as id, uid, name from core.school where id::text = any(%(t)s) or uid = any(%(t)s)
              union all select id::text, uid, shown_name from core.platform_person where id::text = any(%(t)s) or uid = any(%(t)s)""" if uavatar else
           """select id::text as id, uid, trim(given_name || ' ' || family_name) as name from core.person where id::text = any(%(t)s) or uid = any(%(t)s)
              union all select id::text, uid, name from core.class where id::text = any(%(t)s) or uid = any(%(t)s)
              union all select id::text, uid, name from core.avatar where id::text = any(%(t)s) or uid = any(%(t)s)
              union all select id::text, uid, name from core.device where id::text = any(%(t)s) or uid = any(%(t)s)
              union all select id::text, '', title from core.lesson where id::text = any(%(t)s)
              union all select s.id::text, '', k.name from core.session s join core.class k on k.id = s.class_id where s.id::text = any(%(t)s)""")
    if not uavatar:  # what other modules keep themselves, as far as they are there
        for table, title in (("learning.quiz", "title"), ("studio.avatar", "name")):
            if c.execute("select to_regclass(%s) is not null as there", (table,)).fetchone()["there"]:
                ask += f" union all select id::text, '', {title} from {table} where id::text = any(%(t)s)"
    found: dict[str, str] = {}
    for r in c.execute(ask, {"t": wanted}).fetchall():
        found |= {r["id"]: r["name"], **({r["uid"]: r["name"]} if r["uid"] else {})}
    return found


def kinds(c: psycopg.Connection, uavatar: bool) -> list[str]:
    """The kinds that stand in this log, for the filter. Jumps from one to the next through the index instead of reading every line."""
    return [r["what"] for r in c.execute(f"select distinct what from core.{'platform_audit' if uavatar else 'audit'} order by 1").fetchall()]


def whole(c: psycopg.Connection, uavatar: bool) -> bool:
    """The chain of hashes is unbroken: no line was changed, and none was taken away between two others. And the newest line is the one that the database
    noted beside the log when it was written (safety.log_end): so lines taken away at the end show too."""
    table, one, end = ("core.platform_audit", "core.platform_audit_hash", "safety.platform_log_end") if uavatar else ("core.audit", "core.audit_hash", "(select * from safety.log_end where school_id = core.this_school())")
    start = "safety.platform_log_start" if uavatar else "(select * from safety.log_start where school_id = core.this_school())"  # where it begins since its oldest lines were archived (marks.py)
    return c.execute(f"""select coalesce((select (a.n, a.hash) from {table} a order by a.n desc limit 1) = (select (e.n, e.hash) from {end} e), not exists (select from {table}) and not exists (select from {end}))
                                and not exists (select from (select a as line, a.n as at_n, a.before_hash as said, a.hash as mine,
                                                                coalesce(lag(a.hash) over (order by a.n), (select b.hash from {start} b), '') as really,
                                                                coalesce(lag(a.n) over (order by a.n), (select b.n from {start} b), 0::bigint) as last_n from {table} a) x
                                            where x.said <> x.really or x.at_n <> x.last_n + 1 or x.mine <> {one}(x.line)) as ok""").fetchone()["ok"]


# ---- what is unusual

def unusual(c: psycopg.Connection, uavatar: bool) -> list[Unusual]:
    """What somebody should look at, of the last two weeks, the heaviest first."""
    log, people, refused = ("core.platform_audit", "core.platform_person", "safety.platform_refused") if uavatar else ("core.audit", "core.person", "safety.refused")
    values = {"zone": zone(c, uavatar), "back": UNUSUAL_DAYS, "knowledge": list(CHANGED_KNOWLEDGE), "rights": list(CHANGED_RIGHTS)}
    groups = lambda where, least: c.execute(f"""
        select coalesce(p.shown_name, '') as who, coalesce(p.uid, '') as who_uid, a.person_id::text as doer, (a.at at time zone %(zone)s)::date as day, count(*) as n, max(a.at) as last,
               array_agg(distinct a.what) as whats, bool_and(coalesce(a.detail->>'practice', '') in ('yes', 'true')) as practice
        from {log} a left join {people} p on p.id = a.person_id where a.at > now() - make_interval(days => %(back)s) and {where}
        group by 1, 2, 3, 4 having count(*) >= {int(least)} order by last desc limit 20""", values).fetchall()
    found = []
    for r in c.execute(f"""select coalesce(p.shown_name, '') as who, coalesce(p.uid, '') as who_uid, (a.hour at time zone %(zone)s)::date as day, sum(a.n)::int as n, max(a.hour) as last,
                                  array_agg(a.call order by a.n desc) as calls, bool_and(a.practice) as practice
                           from {refused} a left join {people} p on p.id = a.person_id where a.hour > now() - make_interval(days => %(back)s)
                           group by 1, 2, 3 having sum(a.n) >= {REFUSED_CALLS} order by last desc limit 20""", values).fetchall():
        found.append(Unusual("refused", r["day"], r["n"], r["last"], r["who"], r["who_uid"], calls=list(dict.fromkeys(r["calls"]))[:3], practice=r["practice"]))
    wrong = groups("a.what = 'people.sign_in_failed'", WRONG_SIGN_INS)
    named(c, uavatar, wrong)
    for r in wrong:
        found.append(Unusual("wrong_sign_ins", r["day"], r["n"], r["last"], r["who"], r["who_uid"], r["by"], module="people", what="people.sign_in_failed", practice=r["practice"]))
    if uavatar:
        found += _addresses(values)
    for kind, where, least, module in (("knowledge", "a.what = any(%(knowledge)s)", 1, "knowledge"), ("rights", "a.what = any(%(rights)s)", 1, "masters"),
                                       ("exports", "a.what like '%%exported'", EXPORTS, "")):
        rows = groups(where, least)
        named(c, uavatar, rows)
        for r in rows:
            found.append(Unusual(kind, r["day"], r["n"], r["last"], r["who"], r["who_uid"], r["by"], module=module, what=r["whats"][0] if len(r["whats"]) == 1 else "", practice=r["practice"]))
    return found


def _addresses(values: dict) -> list[Unusual]:
    """Many wrong tries from one network address, whatever name was typed. The names are kept only as a keyed hash, so nobody can read them here either."""
    with db.door() as c:
        rows = c.execute(f"""select address, (at at time zone %(zone)s)::date as day, count(*) as n, max(at) as last from people.attempt
                             where not ok and at > now() - make_interval(days => %(back)s) group by 1, 2 having count(*) >= {WRONG_FROM_ADDRESS} order by last desc limit 20""", values).fetchall()
    return [Unusual("wrong_from_address", r["day"], r["n"], r["last"], address=r["address"], practice=r["address"].startswith("203.0.113.")) for r in rows]  # 203.0.113.x: only for examples (RFC 5737)


# ---- counting refused calls (people.NO_RIGHT)

def count_refused(person: Person, method: str, path: str) -> None:
    """One more for this person, this hour and this call. Only the address as the service writes it, never an id or what was sent."""
    call = f"{method} {path or '?'}"[:200]
    soon = "set local synchronous_commit = off"  # nobody waits for the disk: after a power cut a few of these may be missing
    if person.school_id:
        with db.school(person) as c:
            c.execute(soon)
            c.execute("""insert into safety.refused (school_id, person_id, hour, call) values (%s, %s, date_trunc('hour', now()), %s)
                         on conflict (school_id, person_id, hour, call) do update set n = safety.refused.n + 1""", (person.school_id, person.id, call))
    elif person.is_a("platform_admin"):
        with db.platform() as c:
            c.execute(soon)
            c.execute("""insert into safety.platform_refused (person_id, hour, call) values (%s, date_trunc('hour', now()), %s)
                         on conflict (person_id, hour, call) do update set n = safety.platform_refused.n + 1""", (person.id, call))
