"""The headers of the pages for the server in front, and the look whether the built pages load only what they allow.

    SCHOOL_LIVE=1 python deploy/school/headers.py <folder of the built pages>     prints the block `header { ... }` for Caddy, or stops with what does not fit

The values come from school/settings.py (module 14); here nothing is decided. Looked at is what stands in the files: scripts, styles, fonts and pictures of school.html, and every
address inside of the programs that a page could call. What a page does only while it runs is tried in a browser (docs/school/security/SERVER.md).
"""
from __future__ import annotations

import base64
import hashlib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
# Addresses that only stand in a text, a licence or a link that a person clicks; the policy stops a page from loading from them all the same
WORDS_ONLY = {"www.w3.org", "react.dev", "web.dev", "rolldown.rs", "github.com", "huggingface.co", "creativecommons.org"}
OUTSIDE = re.compile(r"""(?:fetch|importScripts|import|Worker|WebSocket|EventSource|sendBeacon)\(\s*["'`](?:https?:|wss?:)?//([^/"'`]+)""")


def misfits(site: Path, policy: str) -> list[str]:
    allowed = {k: v.split() for k, _, v in (p.strip().partition(" ") for p in policy.split(";"))}
    found = []
    page = (site / "school.html").read_text("utf-8").replace("\r\n", "\n")
    for words, text in re.findall(r"<script([^>]*)>(.*?)</script>", page, re.S):
        if src := re.search(r'src="([^"]+)"', words):
            if not src[1].startswith("/") or src[1].startswith("//") or not (site / src[1].lstrip("/")).is_file():
                found.append(f"school.html loads {src[1]}")
        elif f"'sha256-{base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()}'" not in allowed.get("script-src", []):
            found.append("school.html has a script of its own whose hash is not in the policy")
    for href in re.findall(r'<link[^>]*href="([^"]+)"', page):
        if not href.startswith("/") or href.startswith("//") or not (site / href.lstrip("/")).is_file():
            found.append(f"school.html links {href}")
    if re.search(r"\son[a-z]+=", page):
        found.append("school.html has a handler inside of a tag")
    for file in sorted([*site.rglob("*.js"), *site.rglob("*.mjs"), *site.rglob("*.css")]):
        text, name = file.read_text("utf-8", errors="replace"), file.relative_to(site).as_posix()
        found += [f"{name} calls {host}" for host in sorted(set(OUTSIDE.findall(text)))]
        found += [f"{name} loads {url}" for url in sorted(set(re.findall(r"""url\(\s*["']?((?:https?:)?//[^"')]+)""", text))) if file.suffix == ".css"]
        found += [f"{name} names {host}" for host in sorted(set(re.findall(r"https?://([a-zA-Z0-9.-]+\.[a-z]{2,})", text)) - WORDS_ONLY)]
    return found


def block(headers: dict[str, str]) -> str:
    return "\n".join(["header {", *(f'\t{name} "{value}"' for name, value in headers.items()), "}"]) + "\n"


def main() -> None:
    from school.settings import page_headers
    headers = page_headers()
    if "Strict-Transport-Security" not in headers:
        sys.exit("These are the headers of a PC. Say SCHOOL_LIVE=1.")
    if wrong := misfits(Path(sys.argv[1]), headers["Content-Security-Policy"]):
        sys.exit("The pages want more than their policy allows:\n" + "\n".join(f"- {w}" for w in wrong))
    print(block(headers), end="")


if __name__ == "__main__":
    main()
