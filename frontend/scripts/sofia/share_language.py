"""Copies the rules of backend/uav_backend/language.py that her page needs as well into public/assets/sofia/v4/language.js: who is in danger, which language somebody asks for, the sure words
of Spanish. Run it after a change of language.py; backend/tests/test_sofia_interaction.py is red while the copy is old.

    python frontend/scripts/sofia/share_language.py
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "backend"))
from uav_backend import language as L  # noqa: E402

OUT = ROOT / "frontend/public/assets/sofia/v4/language.js"
# What \w is in Python, for the four languages only: with every letter of the world (\p{L}) the browser needs over a second to get these rules ready.
LETTER = r"\w\u00c0-\u00d6\u00d8-\u00f6\u00f8-\u02af\u05d0-\u05ea\u0904-\u0939\u0958-\u0961\u0966-\u096f"


def js(pattern):
    """The same rule for JavaScript with the flag u: there a letter is only a Latin one unless it is told otherwise."""
    s, out, inside, i = pattern if isinstance(pattern, str) else pattern.pattern, [], False, 0
    while i < len(s):
        if s[i] == "\\":
            c, i = s[i + 1], i + 2
            out.append({"w": "~w" if inside else "[~w]", "W": "[^~w]", "b": "~b", "d": r"\d", "s": r"\s", "S": r"\S"}.get(c) or ("\\" + c if c in ".?*+()[]{}|^$\\/1234567890-" and (inside or c != "-") else c))
            continue
        assert s[i] != "~"  # it stands for a letter (~w) and for the edge of a word (~b) in language.js
        inside = s[i] == "[" or inside and s[i] != "]"
        out.append(s[i])
        i += 1
    return "".join(out)


def text():
    data = {"danger": [js(p) for p, _ in L._DANGER], "danger_too": [js(p) for p, _ in L._DANGER_TOO], "wish": [js(p) for p in L._WISH], "lost": js(L._LOST), "no_wish": js(L._NOT_A_WISH), "named": L._NAMED,
            **{k: " ".join(sorted(v)) for k, v in {"spanish": L._SPANISH, "spanish_too": L._SPANISH_TOO, "beside": L._NEIGHBOUR, "polite": L._POLITE, "both": L._BOTH, "english": L._ENGLISH, "yiddish": L._YIDDISH}.items()}}
    return ("// Made by scripts/sofia/share_language.py from backend/uav_backend/language.py. Do not change it here. In the rules ~w is a letter and ~b the edge of a word.\n"
            f"const W = {json.dumps(LETTER)}, B = `(?:(?<![${{W}}])(?=[${{W}}])|(?<=[${{W}}])(?![${{W}}]))`;\nexport const rule = (x) => new RegExp(x.replaceAll('~b', B).replaceAll('~w', W), 'iu');\n"
            "export const L = " + json.dumps(data, ensure_ascii=False, indent=0) + ";\n")


if __name__ == "__main__":
    OUT.write_text(text(), "utf-8", newline="\n")
    print(OUT.name, OUT.stat().st_size, "bytes", len(re.findall("\n", text())), "lines")
