"""Local-only Sales reference navigator. Returns a document and page, never raw text."""
from contextlib import closing
from pathlib import Path
import sqlite3
import re

_REQUEST = re.compile(r"^\s*(?:please\s+)?(?:find|search)\s+(?:the\s+)?(?:local\s+)?sales\s+(?:notes|references|pdfs)\s+(?:for|about)\s+(.{2,160})[.?!]?\s*$",re.I)


def requested_topic(text: str) -> str | None:
    match = _REQUEST.fullmatch(text)
    return match[1].rstrip(".?!").strip() if match else None


_PRACTICE = re.compile(r"^\s*(?:please\s+)?(?:find|search)\s+(?:the\s+)?(?:local\s+)?(synthetic sales|retail)\s+examples?\s+(?:for|about)\s+(.{2,160})[.?!]?\s*$", re.I)
_PRACTICE_KIND = {"synthetic sales": ("synthetic_sales_examples", "01"), "retail": ("retail_examples", "02")}


def practice_topic(text: str) -> tuple[str, str] | None:
    request = _PRACTICE.fullmatch(text)
    return (request[1].lower(), request[2].rstrip(".?!").strip()) if request else None


def locate(index_path: str, query: str, *, practice: str | None = None) -> tuple[str,int] | None:
    if not index_path:
        return None
    kind, ds_id = _PRACTICE_KIND.get(practice, ("reference_pdf", None))
    if practice is not None and ds_id is None:
        return None
    terms = [t for t in re.findall(r"[a-z0-9]{3,}",query.lower())
             if t not in {"for","about","the","and","with","from","how","what","when"}][:8]
    if not terms:
        return None
    expression = " OR ".join('"' + t + '"' for t in terms)
    try:
        with closing(sqlite3.connect(Path(index_path).resolve().as_uri()+"?mode=ro",uri=True,timeout=0.1)) as db:
            row = db.execute(
                "select member,location from docs where docs match ? and kind=? "
                "order by bm25(docs) limit 1", (expression, kind),
            ).fetchone()
    except (OSError, sqlite3.Error, ValueError):
        return None
    if not row:
        return None
    if ds_id:
        expected = "01_Text/DS" + ds_id + "/"
        return (ds_id, int(row[1])) if row[0].startswith(expected) and str(row[1]).isdigit() else None
    short = re.match(r"^DS(\d{2})(?:_|-)",row[0].split("/")[-1])
    if not short or not str(row[1]).isdigit():
        return None
    return short[1],int(row[1])
