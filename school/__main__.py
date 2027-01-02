"""The one command of the school part. In the folder of the repository:

    python -m school            the service and the pages, with two practice schools; ends with Ctrl+C
    python -m school test       all tests; `test quizzes` only the module of this name; `test -k word` only tests with this word;
                                `test --part 1/3` the first of three parts that together are all of them, for computers that work side by side
    python -m school status     which module is how far, read from docs/school/status
    python -m school fresh      throws the practice database of THIS session away; the next start builds a new one
    python -m school sql "..."  asks this session's own database
    python -m school backup     a sealed copy of the database and the files; `backup list`, `backup prove`, and `restore [<copy>] <folder>` for the way back (backup.py)
    python -m school seal       seals the files that people brought, where they still lie in plain; `seal new-key` changes the key (vault.py)

    python -m school release    may this version go to a server? `release secrets`: keys in the whole history of git; it says where, never what (module safety)

A server (docs/school/security/SERVER.md):

    python -m school server             what this server still lacks (it ends with 1), and the lines for the server in front of the pages
    python -m school keys <new file>    a file with all keys of a new server, once; nothing is shown
    python -m school migrate            builds the tables with the owner's login, and the login of the service
    python -m school serve              the service alone, without practice schools and without the pages; it does not start while something is missing
    python -m school keeper             the program beside the service that makes the copies and does the work of the night (keeper.py); `night`: that work once, now

Every session has its own database, ports and pages, by the name of its folder (.claude/worktrees/M05-quizzes). A new PC first needs school/setup.ps1 or school/setup.sh, once.
"""
from __future__ import annotations

import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import prepare
from .settings import REPO, data, name, page, port, postgres

UTF8 = {"PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"}

SERVICE = """import os, sys, threading
threading.Thread(target=lambda: (sys.stdin.buffer.read(), os._exit(0)), daemon=True).start()
import uvicorn
from school.settings import serving
uvicorn.run("school.app:application", factory=True, port=int(os.environ["SCHOOL_PORT"]), log_level="warning", **serving())"""

# It waits until the program that started it is gone, however that ended (a window that is closed asks nobody), and stops the database.
AFTER = """import subprocess, sys
sys.stdin.buffer.read()
subprocess.run([sys.argv[1], "-D", sys.argv[2], "-m", "fast", "stop"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)"""


def pg_ctl() -> str:
    return str(postgres() / ("pg_ctl.exe" if os.name == "nt" else "pg_ctl"))


def database_ends_with_me() -> subprocess.Popen | None:
    """Keep what it returns: the open line to it says that this program is still here."""
    if os.environ.get("SCHOOL_DATABASE"):
        return None
    apart = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}  # the end of the window is not its end
    return subprocess.Popen([sys.executable, "-c", AFTER, pg_ctl(), str(data() / "database")], stdin=subprocess.PIPE, **apart)


def run() -> int:
    from . import db, demo, keeper
    here = database_ends_with_me()
    new = db.migrate()
    demo.build()
    demo.modules()
    print(f"{name()}: the database is ready" + (f", new: {', '.join(Path(f).name for f in new)}" if new else ""), flush=True)
    env, node = os.environ | UTF8 | {"SCHOOL_PORT": str(port()), "SCHOOL_PAGE": str(page()), "SCHOOL_DATABASE": db.address()}, shutil.which("node")
    env.pop("SCHOOL_DATABASE_OWNER", None)  # the service gets its own login and never the owner's (fault F2)
    # both read their input and end when it closes: nothing is left behind if this program is killed hard
    both = [subprocess.Popen([sys.executable, "-c", SERVICE], cwd=REPO, env=env, stdin=subprocess.PIPE)]
    if node and (REPO / "frontend/node_modules/vite").is_dir():
        both.append(subprocess.Popen([node, "--import", "data:text/javascript,process.stdin.on('end',()=>process.exit()).resume()", "node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--port", str(page()), "--strictPort", "--logLevel", "warn"], cwd=REPO / "frontend", env=env, stdin=subprocess.PIPE))
        print(f"The pages: http://127.0.0.1:{page()}/school.html", flush=True)
    else:
        print("The pages do not start: their packages are missing. Run the setup in this folder once, see school/README.md.", flush=True)
    print(f"The calls:  http://127.0.0.1:{port()}/docs", flush=True)
    keeps = keeper.beside()
    try:
        while all(p.poll() is None for p in both):
            time.sleep(0.3)
    except KeyboardInterrupt:
        pass
    keeps.stopping.set()
    for p in both:
        p.terminate()
    if here:
        db.close()
        here.stdin.close()
    return max(abs(p.wait() or 0) for p in both) if any(p.returncode for p in both) else 0


def test_folders() -> list[str]:
    """All of them: the foundation, every module, the package for a server and the load test."""
    return ["school/tests", *(p.relative_to(REPO).as_posix() for p in sorted((REPO / "school/modules").glob("*/tests"))), "deploy/school/tests", "school/load/tests"]


def part(k: int, n: int) -> list[str]:
    """Part k of n. Each folder with tests is in exactly one part, whole: the tests of a module may lean on what the ones before them made. The largest first, each into the part
    that has the least so far; how large it is say its files, so a new module or a new test needs no line here."""
    if not 1 <= k <= n:
        raise SystemExit(f"--part {k}/{n}: the parts are 1/{n} to {n}/{n}")
    size = {f: sum(len(re.findall(r"^\s*(?:async )?def test_", t.read_text("utf-8"), re.M)) for t in (REPO / f).rglob("test_*.py")) for f in test_folders()}
    parts: list[list[str]] = [[] for _ in range(n)]
    for f in sorted(size, key=lambda f: (-size[f], f)):
        min(parts, key=lambda p: sum(size[x] for x in p)).append(f)
    return sorted(parts[k - 1])


def notes(result: Path) -> list[str]:
    """One line for each test that failed, in the form that GitHub shows beside the run. Its log opens only for somebody who is signed in, these notes for everybody;
    it keeps ten of them for a step, so the tenth says how many more there are."""
    import xml.etree.ElementTree as tree
    if not result.is_file():
        return ["::error title=No test ran::The program of the tests ended before the first one."]
    safe = lambda text: text.replace("%", "%25").replace("\r", "").replace("\n", "%0A")
    found = []
    for case in tree.parse(result).iter("testcase"):
        for bad in [x for x in case if x.tag in ("failure", "error")]:
            where = f"{case.get('classname', '')}.{case.get('name', '')}".strip(".").replace(":", " ").replace(",", " ")
            found.append(f"::error title={safe(where)}::{safe((bad.get('message') or '')[:600] + chr(10) + (bad.text or '')[-900:])}")
    return found if len(found) <= 10 else [*found[:9], f"::error title={len(found) - 9} more::{safe(chr(10).join(x[14:].split('::')[0] for x in found[9:]))}"]


def test(rest: list[str]) -> int:
    """In a database of its own that is thrown away afterwards."""
    import tempfile
    mine = None
    if "--part" in rest:
        i = rest.index("--part")
        if not (said := re.fullmatch(r"(\d+)/(\d+)", rest[i + 1] if i + 1 < len(rest) else "")):
            raise SystemExit("--part 1/3: the first of three parts")
        mine, rest = part(int(said[1]), int(said[2])), rest[:i] + rest[i + 2:]
    words = [f"school/modules/{w}/tests" if (REPO / "school/modules" / w).is_dir() else w for w in rest] or []
    if not any(w.startswith("school/") for w in words):
        words += test_folders() if mine is None else mine
    # Not tempfile.TemporaryDirectory: on Windows its folder (mode 0o700) is closed to all but this user, and the initdb of an
    # administrator runs with fewer rights and then cannot look into it ("could not create directory ... File exists", GitHub's runner).
    folder = Path(tempfile.gettempdir()) / f"school-test-{secrets.token_hex(6)}"
    folder.mkdir()
    try:
        env = os.environ | UTF8 | {"UAVATAR_SCHOOL_DATA": str(folder)}
        github = [f"--junitxml={folder / 'result.xml'}"] if os.environ.get("GITHUB_ACTIONS") else []
        code = subprocess.call([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--disable-warnings", *github, *words], cwd=REPO, env=env)
        if code and github:
            print("\n".join(notes(folder / "result.xml")), flush=True)
        if code:  # the database's own log says why a server went away ("terminated by signal ..."), before the folder is gone
            for log in sorted(folder.glob("**/database/log")):
                print(f"--- {log.relative_to(folder)} (last 40 lines)")
                print("\n".join(log.read_text("utf-8", errors="replace").splitlines()[-40:]))
        return code
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def status() -> int:
    """As it is on GitHub now; without a connection, as it was the last time."""
    sys.stdout.reconfigure(encoding="utf-8")
    git = lambda *a: subprocess.run(["git", *a], cwd=REPO, capture_output=True, text=True, encoding="utf-8").stdout
    git("fetch", "--quiet", "origin", "main")
    read = lambda path: git("show", f"origin/main:{path}") or (REPO / path).read_text("utf-8")
    trainer = read("docs/avatar-trainer/STATUS.md")  # module 1 keeps its own
    prompts = re.findall(r"^\| (\d+) [^|]*\|([^|]*)\|", trainer, re.M)[:18]
    going = next((n for n, state in prompts if "done" not in state), None)
    print(f"M01  {sum('done' in state for _, state in prompts):2} of {len(prompts):2}  {f'prompt {going}' if going else 'finished'}")
    for file in sorted((REPO / "docs/school/status").glob("M*.md")):
        text = read(f"docs/school/status/{file.name}")
        done, total = len(re.findall(r"^- \[x\]", text, re.M)), len(re.findall(r"^- \[[ x]\]", text, re.M))
        now = re.search(r"^Now: *(.+)$", text, re.M)
        print(f"{file.stem}  {done:2} of {total:2}  {now[1] if now else ''}")
    return 0


def _backup(rest: list[str]) -> int:
    from . import backup
    return backup.command(rest)


def _restore(rest: list[str]) -> int:
    from . import backup
    return backup.command_restore(rest)


def _seal(rest: list[str]) -> int:
    from . import vault
    n = vault.new_key() if rest == ["new-key"] else vault.take_over()
    still = len([f for f in vault.files() if vault.key_of(f) is None])
    print(f"{n} files were sealed now; {len(vault.files(vault.SEALED))} are sealed with the newest key. {still} lie in plain: their modules do not seal yet.")
    return 0


def _keys(rest: list[str]) -> int:
    from . import keys
    if len(rest) != 1:
        print("python -m school keys <new file>")
        return 2
    keys.make(Path(rest[0]))
    print(f"{rest[0]} holds the keys of a new server. Bring them into its key store, keep SCHOOL_BACKUP_KEY a second time in another place, and delete the file.")
    return 0


def _server(_: list[str]) -> int:
    from .settings import missing, page_headers
    for line in (lacks := missing()):
        print(f"missing: {line}")
    print("For the server in front, where it sends the pages (Caddy):\n\nheader {")
    for name, value in page_headers().items():
        print(f'\t{name} "{value}"')
    print("}")
    return 1 if lacks else 0


def _release(rest: list[str]) -> int:
    from .modules.safety import release
    from .modules.safety import secrets as history
    return history.command("--here" in rest) if rest[:1] == ["secrets"] else release.command()


def _serve(_: list[str]) -> int:
    import uvicorn

    from .settings import missing, serving
    if lacks := missing():
        print("The service does not start.\n" + "\n".join(f"missing: {line}" for line in lacks))
        return 1
    uvicorn.run("school.app:application", factory=True, port=port(), log_level="warning", **serving())
    return 0


def _migrate(_: list[str]) -> int:
    from . import db
    new = db.migrate()
    print(f"The tables are built ({len(new)} new files), and the login of the service is there.")
    return 0


def _keeper(_: list[str]) -> int:
    from . import keeper
    return keeper.command("")


def _night(_: list[str]) -> int:
    from . import keeper
    return keeper.command("night")


COMMANDS = {"release": _release, "server": _server, "serve": _serve, "backup": _backup, "restore": _restore, "seal": _seal, "keys": _keys, "migrate": _migrate, "keeper": _keeper, "night": _night}


def main() -> int:
    what, rest = (sys.argv[1] if len(sys.argv) > 1 else ""), sys.argv[2:]
    if what == "status":
        return status()
    if what not in ("", "test", "fresh", "sql", *COMMANDS):
        print(__doc__)
        return 2
    if not prepare.ready():
        if sys.version_info[:2] != (3, 12):
            sys.exit(r"First run the setup once: powershell -ExecutionPolicy Bypass -File school\setup.ps1   (Linux: bash school/setup.sh)")
        prepare.packages()
    if Path(sys.prefix).resolve() != prepare.folder().resolve():
        return subprocess.call([prepare.python(), "-m", "school", *sys.argv[1:]], cwd=REPO, env=os.environ | UTF8)
    if what == "test":
        return test(rest)
    if what == "fresh":
        shutil.rmtree(data() / "database", ignore_errors=True)
        print(f"{name()}: the practice database is gone. The next start builds a new one.")
        return 0
    if what in COMMANDS:
        sys.stdout.reconfigure(encoding="utf-8")
        return COMMANDS[what](rest)
    if what == "sql":
        from . import db
        with db.pool().connection() as c:
            cursor = c.execute(rest[0])
            for row in cursor.fetchall() if cursor.description else []:
                print(row)
        return 0
    return run()


if __name__ == "__main__":
    sys.exit(main())
