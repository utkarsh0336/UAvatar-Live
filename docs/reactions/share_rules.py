"""Writes the rules of backend/uav_backend/clause_rules.json into frontend/src/session/clauses.js: python docs/reactions/share_rules.py
The page needs them in one file. tests/test_clauses.py fails when the two are not the same."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RULES, PAGE = ROOT / "backend/uav_backend/clause_rules.json", ROOT / "frontend/src/session/clauses.js"


def shared(page: str, rules: dict) -> str:
    text = "// <rules>\nexport const RULES = " + json.dumps(rules, ensure_ascii=False, separators=(", ", ": ")) + ";\n// </rules>"
    return re.sub(r"// <rules>.*?// </rules>", lambda _: text, page, flags=re.S)


if __name__ == "__main__":
    PAGE.write_text(shared(PAGE.read_text("utf-8"), json.loads(RULES.read_text("utf-8"))), "utf-8", newline="\n")
    print("written")
