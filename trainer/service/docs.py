"""The page /docs: every call of the service with what it takes and what it answers, written from openapi.json. It loads nothing from the internet."""
from __future__ import annotations

from html import escape

STYLE = """:root { color-scheme: light dark; font: 16px/1.5 system-ui, sans-serif }
body { max-width: 60rem; margin: 2rem auto; padding: 0 1rem }
details { border-top: 1px solid color-mix(in srgb, currentColor 20%, transparent); padding: .4rem 0 }
summary { cursor: pointer }
code { font: .95em ui-monospace, monospace }
dt { margin-top: .5rem } dd { margin: 0 0 0 1.5rem }
div { scroll-margin-top: 4rem }"""  # a link to something inside of <details> opens it


def page(doc: dict) -> str:
    calls = "".join(_call(verb, path, call) for path, verbs in doc["paths"].items() for verb, call in verbs.items())
    forms = "".join(f'<details><summary><code>{name}</code> {escape(s.get("description", ""))}</summary><div id="{name}">{_fields(s)}</div></details>'
                    for name, s in doc["components"]["schemas"].items())
    return (f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{doc["info"]["title"]}: all calls</title>'
            f'<style>{STYLE}</style><h1>{doc["info"]["title"]}</h1><p>{escape(doc["info"]["summary"])}</p><h2>Calls</h2>{calls}<h2>Forms</h2>{forms}</html>')


def _call(verb: str, path: str, call: dict) -> str:
    takes = "".join(f'<dt><code>{p["name"]}</code>: {_kind(p["schema"])}<dd>{escape(p.get("description") or p["schema"].get("description", ""))}' for p in call.get("parameters", []))
    body = " or ".join(_kind(m["schema"]) for m in call.get("requestBody", {}).get("content", {}).values())
    answers = "".join(f'<li>{status}: {escape(a["description"])} {" or ".join(_kind(m["schema"]) for m in a.get("content", {}).values() if m.get("schema"))}'
                      for status, a in call["responses"].items())
    return (f'<details><summary><code><b>{verb.upper()}</b> {escape(path)}</code> {escape(call.get("description", ""))}</summary>'
            f'{f"<dl>{takes}</dl>" * bool(takes)}{f"<p>Takes {body}" * bool(body)}<p>Answers<ul>{answers}</ul></details>')


def _fields(schema: dict) -> str:
    if "properties" not in schema:
        return f"<p>{_kind(schema)}"
    needed = schema.get("required", [])
    return "<dl>" + "".join(f'<dt><code>{name}</code>: {_kind(s)}{"" if name in needed else ", not needed"}<dd>{escape(s.get("description", ""))}' for name, s in schema["properties"].items()) + "</dl>"


def _kind(s: dict) -> str:
    """The kind of a value in words, with a link to its form."""
    if "$ref" in s:
        name = s["$ref"].rsplit("/", 1)[1]
        return f'<a href="#{name}">{name}</a>'
    if one := s.get("anyOf") or s.get("oneOf") or s.get("allOf"):
        return " or ".join(_kind(o) for o in one)
    if "enum" in s or "const" in s:
        return ", ".join(f"“{escape(str(v))}”" for v in s.get("enum", [s.get("const")]))
    if s.get("type") == "array":
        return f'list of {_kind(s.get("items", {}))}' if "items" in s else "list"
    return {"string": "file" if s.get("format") == "binary" or "contentMediaType" in s else "text", "null": "nothing", "object": "fields", "integer": "whole number",
            "boolean": "yes or no"}.get(s.get("type"), s.get("type", "anything"))
