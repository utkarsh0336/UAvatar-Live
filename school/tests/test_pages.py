"""Front end and back end belong together: every module has both, and what its pages ask for is there in the service, with the same method.

This reads the source of the pages, so it also sees the calls behind a button that nobody has pressed: what `call("POST", `/lessons/${id}/approve`)` asks for has to be in the service,
and where `go("/lessons/new")` leads has to be a page. scripts/verify-school.mjs opens the pages themselves.
"""
from __future__ import annotations

import importlib
import re
from pathlib import Path

import pytest

from school.app import application
from school.settings import MODULES, REPO

PAGES = REPO / "frontend/src/school"
HOLE = "\0"  # a ${...} in a text: anything
ASKS = re.compile(r"""\b(call|useCall|upload|download|send|fetch|open)(?:<(?:(?!\b(?:call|useCall)\b).)*>)?\(\s*(?:"(GET|POST|PUT|PATCH|DELETE)",\s*)?$""", re.S)
LEADS = re.compile(r"\b(?:go|link)\(\s*$|\bhref: $")
METHOD = {"useCall": "GET", "download": "GET", "upload": "POST", "send": "POST"}


def texts(code: str, beside: str = "") -> list[tuple[int, str]]:
    """Every text of a page's source with its place, also the texts inside a template. `const API = "/masters"`, here or in a file `beside`, is put in where ${API} stands."""
    found, known = [], dict(re.findall(r"""const (\w+) = "([^"\n]*)";""", beside + code))

    def walk(i: int, hole: bool) -> int:
        depth = 0
        while i < len(code):
            c = code[i]
            if hole and c == "}" and not depth:
                return i
            depth += (c == "{") - (c == "}")
            if code.startswith(("//", "/*"), i):
                end = code.find("\n" if code[i + 1] == "/" else "*/", i + 2)
                i = len(code) if end < 0 else end + 2 - (code[i + 1] == "/")
                continue
            if c in "\"'" and (whole := re.compile(rf"((?:\\.|[^\\\n{c}])*){c}").match(code, i + 1)):  # an apostrophe in a sentence has no partner on its line
                found.append((i, whole[1]))
                i = whole.end()
                continue
            if c == "`":
                start, text, i = i, "", i + 1
                while i < len(code) and code[i] != "`":
                    if code.startswith("${", i):
                        end = walk(i + 2, True)
                        text, i = text + known.get(code[i + 2:end].strip(), HOLE), end + 1
                    else:
                        text, i = text + code[i], i + 1 + (code[i] == "\\")
                found.append((start, text))
            i += 1
        return i

    walk(0, False)
    return found


def fits(asked: str, there: str) -> bool:
    """Is /lessons/HOLE/board the call /lessons/{lesson_id}/board or the page /lessons/:id/board?"""
    a, b = asked.strip("/").split("/"), there.strip("/").split("/")
    for n, part in enumerate(b):
        if part.endswith(":path}"):
            return len(a) > n
        if n >= len(a) or not (a[n] and (part[:1] in "{:" or re.fullmatch(".*".join(map(re.escape, a[n].split(HOLE))), part))):
            return False
    return len(a) == len(b)


def asked(code: str, modules: set[str], beside: str = "") -> list[tuple[str, str, str]]:
    """(method or "", address, "service", "page" or "" for either) for every address of a module in one file. Either: a part of the page gets it and asks or leads there."""
    out = []
    for place, text in texts(code, beside):
        address = re.split(r"[?#]", text[text.find("/school-api/") + 11:] if "/school-api/" in text else text)[0]
        if address.startswith("/") and address.split("/")[1] in modules:
            before = code[max(0, place - 600):place]
            call = ASKS.search(before)
            out.append(((call[2] or METHOD.get(call[1], "")) if call else "", address, "service" if call or "/school-api/" in text else "page" if LEADS.search(before) else ""))
    return out


@pytest.fixture(scope="module")
def service() -> set[tuple[str, str]]:
    calls = {(method.upper(), path) for path, methods in application().openapi()["paths"].items() for method in methods}
    lines = {("", f"/{name}{r.path}") for name in modules() for r in importlib.import_module(f"school.modules.{name}.api").router.routes if "WebSocket" in type(r).__name__}
    return calls | lines | {("", path) for _, path in calls}


ROLES = {"um", "sm", "te", "st"}  # the pages of the four roles (frontend/src/school/kit/menu.ts)


def modules() -> set[str]:
    return {f.parent.name for f in MODULES.glob("*/api.py")}


def files() -> list[Path]:
    return [f for f in sorted(PAGES.rglob("*.ts*")) if ".test." not in f.name]


def dead(code: str, service: set[tuple[str, str]], pages: list[str], beside: str = "") -> list[str]:
    there = lambda method, address, where: (where != "page" and any(m == method and fits(address, path) for m, path in service)
                                            or where != "service" and any(fits(address, page) for page in pages))
    return [f"{method} {address.replace(HOLE, '${}')}".strip() for method, address, where in asked(code, modules(), beside) if not there(method, address, where)]


def test_every_module_has_a_service_and_pages():
    """A role (um, sm, te, st) has pages of its own that ask the services of the other modules; it has a service only where something of its own is needed."""
    pages = {f.parent.name for f in PAGES.glob("modules/*/pages.tsx")}
    assert modules() <= pages and pages - modules() <= ROLES


def test_what_the_pages_ask_for_is_there(service):
    code = {f.relative_to(PAGES).as_posix(): f.read_text("utf-8") for f in files()}
    beside = lambda name: "".join(c for other, c in code.items() if other.rpartition("/")[0] == name.rpartition("/")[0])
    pages = [text.replace(HOLE, ":any") for c in code.values() for place, text in texts(c) if re.search(r"\bpath: $", c[max(0, place - 20):place])]
    wrong = {name: no for name, c in code.items() if (no := dead(c, service, pages, beside(name)))}
    assert not wrong, "a page asks for what is not in the service, or leads to a page that is not there"
    for module in modules() | ROLES:  # it really has read them: every module asks its own service
        assert any(where == "service" for name, c in code.items() if name.startswith(f"modules/{module}/") for _, _, where in asked(c, modules() if module in ROLES else {module}, beside(name))), f"{module} asks nothing"


def test_it_sees_a_dead_button(service):
    """The check itself: a wrong name, a wrong method, a wrong place in a template, and a link that leads nowhere."""
    assert dead("""call("POST", "/languages/nowhere"); useCall<{ a: (string | null)[] }[]>("/people/accountz")""", service, []) == ["POST /languages/nowhere", "GET /people/accountz"]
    assert dead("""call("DELETE", "/languages/mine")""", service, []) == ["DELETE /languages/mine"] and not dead("""call("PUT", "/languages/mine")""", service, [])
    assert dead("""call("POST", `/lessons/${lesson.id}/board/${a ? `x` : "y"}/z`)""", service, []) == ["POST /lessons/${}/board/${}/z"]
    assert dead("""go("/lessons/news")""", service, ["/lessons/new"]) == ["/lessons/news"] and not dead("""link(`/lessons/${id}`)""", set(), ["/lessons/:id"])


def test_no_page_gives_a_voice_away():
    """The browser's own ear and voices send the sound or the text to the maker of the browser, unless the page asks for those that work on this device (processLocally, localService)."""
    code = {f.relative_to(PAGES).as_posix(): f.read_text("utf-8") for f in files()}
    ears = [name for name, c in code.items() if "SpeechRecognition" in c and not ("processLocally: true" in c and "processLocally = true" in c)]
    voices = [name for name, c in code.items() if "speechSynthesis" in c and "localService" not in c]
    assert not ears + voices
