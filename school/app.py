"""The service. It finds the modules by itself: every folder in modules/ with an api.py that has a `router`. So nobody has to change this file for a new module."""
from __future__ import annotations

import importlib
import logging
from functools import cache
from typing import get_args

import psycopg
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic_core.core_schema import ErrorType
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException

from . import db
from .limits import LOOKS, BodyLimit, NotSignedIn, TooLarge, TurnedAway, too_large, FROM_OUTSIDE
from .people import LOOKED, NO_RIGHT, Person, need
from .problems import Refused
from .settings import MODULES, call_headers, host, page, port, practice

EVERYONE = ("student", "teacher", "school_admin", "guardian", "platform_admin")


def names() -> list[str]:
    return sorted(f.parent.name for f in MODULES.glob("*/api.py") if practice() or f.parent.name != "pattern")  # pattern: only the example to copy from


@cache
def _names(_: bool) -> frozenset[str]:
    return frozenset(names())


def application() -> FastAPI:
    app = FastAPI(title="UAvatar school", docs_url="/docs" if practice() else None, redoc_url=None, openapi_url="/openapi.json" if practice() else None)
    for name in names():
        app.include_router(importlib.import_module(f"school.modules.{name}.api").router, prefix=f"/{name}", tags=[name])
    app.add_exception_handler(Refused, _refused)
    app.add_exception_handler(RequestValidationError, _wrong)
    app.add_exception_handler(HTTPException, _failed)
    app.add_exception_handler(psycopg.DataError, _not_for_the_database)
    app.add_exception_handler(psycopg.errors.InsufficientPrivilege, _the_wall)
    app.add_exception_handler(Exception, _failed)
    app.add_middleware(BodyLimit)
    app.middleware("http")(_door)

    @app.get("/health")
    def health() -> dict:
        return {"ok": True, "modules": names()}

    @app.get("/me")
    def me(who: Person = need(*EVERYONE)) -> dict:
        school = ""
        if who.school_id:
            with db.school(who) as c:
                school = c.execute("select name from core.school").fetchone()["name"]
        return {"uid": who.uid, "name": who.name, "roles": sorted(who.roles), "positions": sorted(who.positions), "language": who.language, "school": school, "practice": practice()}

    return app


def _call(request: Request) -> str:
    """The address as the service writes it, "/lessons/{id}": the route of a module does not know the name in front."""
    module, route = request.url.path.split("/")[1], request.scope.get("route")
    return (f"/{module}" if module in _names(practice()) else "") + getattr(route, "path", "") if route else ""


def _refused(request: Request, no: Refused) -> JSONResponse:
    if no.status == 403 and no.problem.code == "no_right" and (person := getattr(request.state, "person", None)):
        path = _call(request)
        for tell in NO_RIGHT:
            try:
                tell(person, request.method, path)
            except Exception:  # noqa: BLE001 - counting never changes the answer
                logging.getLogger("school").exception("a refused call could not be counted")
    return _answer(no)


def _not_for_the_database(request: Request, e: psycopg.DataError) -> JSONResponse:
    """What somebody typed and PostgreSQL cannot keep (a NUL byte in a text, a number that is too large): his input is wrong, the service is not.
    Only the kind of the fault goes into the log, never the value: it may be somebody's text."""
    logging.getLogger("school").error("the database refused a value: %s at %s %s", type(e).__name__, request.method, _call(request))
    return _answer(Refused(422, "Something is not filled in right.", "Check it and send it again.", code="wrong_input"))


def _the_wall(request: Request, e: psycopg.Error) -> JSONResponse:
    """The database itself said no (row-level security, or the wall of a role of the school's own): nothing was changed, and it is no mistake of the service."""
    logging.getLogger("school").warning("the database refused: %s at %s %s", type(e).__name__, request.method, _call(request))
    return _refused(request, Refused(403, "You may not do this.", "Ask the administrator of your school.", code="no_right"))


def _answer(no: Refused) -> JSONResponse:
    body = no.problem.model_dump()
    for name in ("field", "wait"):
        if not body[name]:
            del body[name]
    return JSONResponse(body, no.status, {"Retry-After": str(no.problem.wait)} if no.problem.wait else None)


BUILT_IN = frozenset(get_args(ErrorType))  # the checks of pydantic itself; their words are for programmers, never for a page


def _wrong(_: Request, e: RequestValidationError) -> JSONResponse:
    """A form that does not fit. A module's own check (raise PydanticCustomError("year_order", "The year ...")) gives its code and sentence;
    every other gives wrong_input and the name of the field, and the page says it in its own words and language."""
    first = e.errors()[0]
    names = [p for p in first["loc"][1:] if isinstance(p, str)]
    field = names[-1] if names else ""
    if first["type"] not in BUILT_IN:
        return _answer(Refused(422, f"{first['msg']}.", code=first["type"], field=field))
    return _answer(Refused(422, f"{field or 'Something'} is not filled in right.", "Check it and send it again.", code="wrong_input", field=field))


def _failed(_: Request, e: Exception) -> JSONResponse:
    if isinstance(e, TooLarge):
        return _answer(too_large(e.most))
    if isinstance(e, TurnedAway):
        return _answer(e.no)
    if isinstance(e, NotSignedIn):
        return _answer(Refused(401, "Please sign in.", code="sign_in"))
    if isinstance(e, HTTPException):
        return _answer(Refused(e.status_code, "There is no such call." if e.status_code in (404, 405) else "This cannot be read.", code="no_call"))
    logging.getLogger("school").exception("a mistake in the code", exc_info=e)
    return _answer(Refused(500, "The service made a mistake.", "Try it again. If it stays, tell your administrator.", code="mistake"))


async def _door(request: Request, go):
    """A change may only come from our own pages, or from a program without a browser (it sends no Origin). No answer is kept anywhere."""
    for look in LOOKS:
        if no := await look(request):
            return _answer(no)
    if (own := "" if practice() else host()) and request.url.path != "/health" and request.headers.get("host", "").lower() != own:
        return _answer(Refused(421, "This is not the address of the service.", code="wrong_address"))
    origin = request.headers.get("origin")
    if origin and request.method not in ("GET", "HEAD") and origin not in _ours(request) and not any(p.fullmatch(request.url.path) for p in FROM_OUTSIDE):
        return _answer(Refused(403, "This page may not do that.", code="strange_page"))
    answer = await go(request)
    if request.method == "GET" and answer.status_code == 200 and (person := getattr(request.state, "person", None)):
        for look in LOOKED:
            if work := look(person, _call(request), request.scope.get("path_params", {})):
                await run_in_threadpool(work)
    for name, value in call_headers().items():
        if name != "Content-Security-Policy" or not (practice() and request.url.path == "/docs"):  # the list of the calls on a PC is a page, from elsewhere
            answer.headers.setdefault(name, value)
    return answer


def _ours(request: Request) -> set[str]:
    own = {f"{scheme}://{request.headers.get('host', '')}" for scheme in (["http", "https"] if practice() else ["https"])}
    return own | ({f"http://{host}:{p}" for host in ("127.0.0.1", "localhost") for p in (page(), port())} if practice() else set())
