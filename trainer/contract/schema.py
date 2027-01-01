"""openapi.json: the calls of an app, and in the same file everything that OpenAPI has no place for: events, live messages, jobs, lessons."""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.routing import APIWebSocketRoute
from pydantic import TypeAdapter

from . import models

REF = "#/components/schemas/{model}"
MORE = [("serialization", models.Event), ("validation", models.FromBrowser), ("serialization", models.FromServer), ("serialization", models.Job),
        ("serialization", models.JobResult), ("serialization", models.Lesson)]


def openapi(app: FastAPI) -> dict:
    """The service is compared with the contract in this form: both have to give the same."""
    doc = app.openapi()
    paths, schemas = _plain(doc["paths"]), _plain(doc["components"]["schemas"])
    _, more = TypeAdapter.json_schemas([(i, mode, TypeAdapter(kind)) for i, (mode, kind) in enumerate(MORE)], ref_template=REF)
    for name, schema in _plain(more["$defs"]).items():
        if schemas.setdefault(name, schema) != schema:
            raise ValueError(f"The contract has two different things with the name {name}.")
    for route in app.routes:
        if isinstance(route, APIWebSocketRoute) and getattr(route, "include_in_schema", True):
            id = {"name": "id", "in": "path", "required": True, "schema": {"$ref": REF.format(model="AvatarId")}}
            paths[route.path] = {"get": {"operationId": route.name, "description": route.endpoint.__doc__, "parameters": [id], "responses": {"101": {"description": "A WebSocket."}}}}
    return {"openapi": doc["openapi"], "info": doc["info"], "paths": paths, "components": {"schemas": dict(sorted(schemas.items()))}}


def _plain(part):
    """Without what is empty, and without the titles that only repeat a name. A field that is itself called title stays."""
    if isinstance(part, list):
        return [_plain(p) for p in part]
    if not isinstance(part, dict):
        return part
    return {k: {name: _plain(s) for name, s in v.items()} if k == "properties" else _plain(v)
            for k, v in part.items() if v is not None and (k != "title" or not isinstance(v, str))}
