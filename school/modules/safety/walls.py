"""The walls of the database, looked at directly (module 14, task 14.3, PDF 9.1 and 9.6: secure database architecture, database security testing).

Every table of every module, whatever comes later:
- a table with a column school_id has row level security, switched on and forced, and every policy that lets the service of a school (school_app) in
  names the school of the caller (core.this_school());
- a table without row level security gives school_app no right at all;
- school_app has no right that it does not need: no TRUNCATE, REFERENCES or TRIGGER, no CREATE in any schema, it owns nothing, is not a superuser,
  cannot get past row level security, and is no member of another of our roles;
- school_cleaner, the role of the clean-up, may only read and delete, only rows of the own school, and only rows older than the shortest time of the data map;
- school_app runs no function with the rights of its owner (SECURITY DEFINER), except a trigger function, which nobody can call directly;
- school_service, the login of the service (fault F2), owns nothing, inherits nothing, has no right of its own beyond the list of the files that have run, and is a member
  only of the roles above, none of which can log in, owns anything or stands above the walls. leaves() tries the ways out of it one by one.
"""
from __future__ import annotations

import psycopg

from school import db

SYSTEM = ("pg_catalog", "information_schema", "pg_toast")
OURS = ("school_app", "school_platform", "school_door", "school_knowledge", "school_cleaner", "school_machines", "school_visitor")
# Tables that hold a school_id but are not forced, each with its reason. A module names its own here only with a reason beside it.
NOT_FORCED = {
    "core.tombstone": "core.mark_gone writes here as the owner of the table (a trigger); school_app may only read the rows of its school (policy own_school)",
    "safety.log_end": "the trigger safety.note_end writes here as the owner of the table; school_app may only read the row of its school (policy own_school)",
}
# Tables with a school_id that the service of a school never reads: only the door (module 3).
DOOR_ONLY = {"people.session", "people.attempt", "links.step"}


def problems(c: psycopg.Connection) -> list[str]:
    """Read with the owner's connection. Empty: every wall stands."""
    wrong: list[str] = []
    tables = c.execute("""select n.nspname || '.' || c.relname as name, c.oid, c.relrowsecurity as rls, c.relforcerowsecurity as forced,
                                 exists (select from pg_attribute a where a.attrelid = c.oid and a.attname = 'school_id' and not a.attisdropped) as has_school
                          from pg_class c join pg_namespace n on n.oid = c.relnamespace
                          where c.relkind in ('r', 'p') and n.nspname <> all(%s) and n.nspname not like 'pg\\_%%' order by 1""", (list(SYSTEM),)).fetchall()
    rights = ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER")
    for t in tables:
        name = t["name"]
        may = {r for r in rights if c.execute("select has_table_privilege('school_app', %s, %s) as ok", (t["oid"], r)).fetchone()["ok"]}
        if bad := may & {"TRUNCATE", "REFERENCES", "TRIGGER"}:
            wrong.append(f"{name}: school_app may {', '.join(sorted(bad))}")
        if not t["rls"]:
            if may:
                wrong.append(f"{name} has no row level security, and yet school_app may {', '.join(sorted(may))}")
            continue
        if t["has_school"]:
            if not t["forced"] and name not in NOT_FORCED:
                wrong.append(f"{name}: row level security is not forced (alter table ... force row level security; core.protect does it)")
            if name in DOOR_ONLY:
                if may:
                    wrong.append(f"{name}: only the door reads it, and yet school_app may {', '.join(sorted(may))}")
                continue
            for p in c.execute("""select policyname, permissive, roles::text[] as roles, cmd, coalesce(qual, '') as qual, coalesce(with_check, '') as checks
                                  from pg_policies where schemaname || '.' || tablename = %s""", (name,)).fetchall():
                if p["permissive"] != "PERMISSIVE" or not ({"school_app", "public"} & set(p["roles"])):
                    continue
                if "this_school()" not in p["qual"] and p["cmd"] != "INSERT":
                    wrong.append(f"{name}: the policy {p['policyname']} lets school_app see rows without core.this_school()")
                if p["cmd"] in ("ALL", "INSERT", "UPDATE") and p["checks"] and "this_school()" not in p["checks"]:
                    wrong.append(f"{name}: the policy {p['policyname']} lets school_app write rows without core.this_school()")
                if p["cmd"] == "INSERT" and "this_school()" not in p["checks"]:
                    wrong.append(f"{name}: the policy {p['policyname']} lets school_app add rows of another school")
    for t in c.execute("""select n.nspname || '.' || c.relname as name, c.oid from pg_class c join pg_namespace n on n.oid = c.relnamespace
                          where c.relkind in ('r', 'p') and has_any_column_privilege('school_cleaner', c.oid, 'SELECT, INSERT, UPDATE') and n.nspname <> all(%s) order by 1""", (list(SYSTEM),)).fetchall():
        may = {r for r in rights if c.execute("select has_table_privilege('school_cleaner', %s, %s) as ok", (t["oid"], r)).fetchone()["ok"]}
        if may != {"SELECT", "DELETE"}:
            wrong.append(f"{t['name']}: the clean-up may {', '.join(sorted(may))}, and not only read and delete")
        for p in c.execute("""select policyname, cmd, coalesce(qual, '') as qual from pg_policies where schemaname || '.' || tablename = %s and 'school_cleaner' = any(roles::text[])""", (t["name"],)).fetchall():
            if p["cmd"] not in ("SELECT", "DELETE") or "this_school()" not in p["qual"] or p["cmd"] == "DELETE" and "make_interval" not in p["qual"]:
                wrong.append(f"{t['name']}: the policy {p['policyname']} gives the clean-up more than old rows of the own school (select safety.may_clean(...))")
    for r in c.execute("""select rolname, rolsuper, rolbypassrls, rolcreaterole, rolcreatedb, rolreplication, rolcanlogin from pg_roles where rolname = any(%s)""",
                       (list(OURS),)).fetchall():
        for what in ("rolsuper", "rolbypassrls", "rolcreaterole", "rolcreatedb", "rolreplication", "rolcanlogin"):
            if r[what]:
                wrong.append(f"the role {r['rolname']} has {what.removeprefix('rol')}")
    member = c.execute("""select b.rolname as of from pg_auth_members m join pg_roles a on a.oid = m.member join pg_roles b on b.oid = m.roleid
                          where a.rolname = 'school_app'""").fetchall()
    wrong += [f"school_app is a member of {m['of']} and has its rights" for m in member]
    for s in c.execute("select nspname from pg_namespace where nspname <> all(%s) and nspname not like 'pg\\_%%'", (list(SYSTEM),)).fetchall():
        if c.execute("select has_schema_privilege('school_app', %s, 'CREATE') as ok", (s["nspname"],)).fetchone()["ok"]:
            wrong.append(f"school_app may create objects in the schema {s['nspname']}")
    owns = c.execute("""select n.nspname || '.' || c.relname as name from pg_class c join pg_namespace n on n.oid = c.relnamespace
                        where pg_get_userbyid(c.relowner) = any(%s)""", (list(OURS),)).fetchall()
    wrong += [f"{o['name']} belongs to one of the roles of the service: its owner gets past every policy" for o in owns]
    for f in c.execute("""select p.oid::regprocedure::text as name, t.typname as returns from pg_proc p join pg_namespace n on n.oid = p.pronamespace join pg_type t on t.oid = p.prorettype
                          where p.prosecdef and n.nspname <> all(%s) and has_function_privilege('school_app', p.oid, 'EXECUTE')""", (list(SYSTEM),)).fetchall():
        if f["returns"] != "trigger":
            wrong.append(f"school_app may run {f['name']}, which runs with the rights of its owner")
    return wrong + _login(c)


def _login(c: psycopg.Connection) -> list[str]:
    """The login of the service itself."""
    r = c.execute("select oid, rolcanlogin, rolsuper, rolbypassrls, rolcreaterole, rolcreatedb, rolreplication, rolinherit from pg_roles where rolname = %s", (db.SERVICE,)).fetchone()
    if not r:
        return [f"the login {db.SERVICE} is not there: the service would come in as the owner of the tables"]
    wrong = [f"the login {db.SERVICE} has {what.removeprefix('rol')}" for what in ("rolsuper", "rolbypassrls", "rolcreaterole", "rolcreatedb", "rolreplication", "rolinherit") if r[what]]
    for m in c.execute("""select b.rolname as name, b.rolcanlogin as login, b.rolsuper or b.rolbypassrls as strong, m.admin_option as gives, m.inherit_option as inherits from pg_auth_members m
                          join pg_roles b on b.oid = m.roleid where m.member = %s""", (r["oid"],)).fetchall():
        if m["name"] not in OURS or m["login"] or m["strong"] or m["gives"] or m["inherits"]:
            wrong.append(f"the login {db.SERVICE} gets more than a plain role to put on: {m['name']}")
    wrong += [f"{o['name']} belongs to the login {db.SERVICE}" for o in c.execute("""select n.nspname || '.' || k.relname as name from pg_class k join pg_namespace n on n.oid = k.relnamespace
                                                                                       where k.relowner = %s""", (r["oid"],)).fetchall()]
    own = {t["name"] for t in c.execute("""select distinct n.nspname || '.' || k.relname as name from pg_class k join pg_namespace n on n.oid = k.relnamespace, aclexplode(k.relacl) a
                                           where a.grantee = %s""", (r["oid"],)).fetchall()}
    return wrong + [f"the login {db.SERVICE} has a right of its own on {t}" for t in sorted(own - {"public.migration"})]


WAYS_OUT = ("set role {owner}", "set session authorization {owner}", "reset session authorization; select * from core.person", "reset role; select * from core.person", "grant {owner} to school_service",
            "alter role school_service superuser", "alter role school_service bypassrls", "create table public.mine (id int)", "create schema mine", "create role mine", "create extension dblink",
            "copy (select 1) to program 'true'", "select pg_read_file('PG_VERSION')", "alter table core.person disable row level security", "drop policy own_school on core.person",
            "set session_replication_role = replica", "update public.migration set hash = ''", "delete from core.audit", "select * from pg_authid")


def leaves(c: psycopg.Connection, owner: str) -> list[str]:
    """Which ways lead out of a line of the service, tried as SQL of an attacker would run there (db.front). Empty: none of them."""
    out = []
    for way in WAYS_OUT:
        try:
            with c.transaction(force_rollback=True):
                c.execute(way.format(owner=owner))
            out.append(way.format(owner=owner))
        except (psycopg.errors.InsufficientPrivilege, psycopg.errors.InvalidGrantOperation, psycopg.errors.FeatureNotSupported, psycopg.errors.UndefinedFile):
            pass
    return out
