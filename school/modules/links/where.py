"""Our own addresses, as another program and a browser have to write them. On a server everything of the service lies below /school-api (docs/school/security/SERVER.md)."""
from __future__ import annotations

from fastapi import Request

from school import settings
from school.settings import page, port, practice

PREFIX = "/school-api"


def _host(request: Request | None) -> str:
    """The name that stands in the setting SCHOOL_HOST; without it the one in the request, which the service then takes as it is."""
    said = getattr(settings, "host", lambda: "")()
    return said or (request.headers.get("host", "") if request else "")


def service(request: Request | None, path: str) -> str:
    return f"http://127.0.0.1:{port()}{path}" if practice() else f"https://{_host(request)}{PREFIX}{path}"


def pages(request: Request | None, path: str) -> str:
    """A page of ours: path is what stands behind the #."""
    return f"http://127.0.0.1:{page()}/school.html#{path}" if practice() else f"https://{_host(request)}/school.html#{path}"
