"""python -m trainer.contract: writes openapi.json, examples.json and the types of the pages. A test fails while they are older than the models."""
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .calls import app
from .examples import EXAMPLES
from .schema import openapi

HERE = Path(__file__).parent
TYPES = HERE.parents[1] / "frontend/src/studio/contract.ts"
# Free: MIT and Apache-2.0. npx loads them once and runs them. The website itself has TypeScript 7, and this program still needs 5.
MAKER = ("--package=openapi-typescript@7.13.0", "--package=typescript@5.9.3")


def files() -> dict[str, str]:
    examples = {name: example.model_dump(mode="json") for name, example in EXAMPLES.items()}
    return {name: json.dumps(data, ensure_ascii=False, indent=1) + "\n" for name, data in (("openapi.json", openapi(app)), ("examples.json", examples))}


def first_line(doc: str) -> str:
    """The types say from which openapi.json they were made."""
    return f"// Made by `python -m trainer contract` from trainer/contract/openapi.json, version {hashlib.sha256(doc.encode()).hexdigest()[:16]}. Nothing is changed here by hand."


def types(doc: str) -> str:
    if not (npx := shutil.which("npx")):
        sys.exit("The types of the pages need Node.js 22 or newer: https://nodejs.org")
    with tempfile.TemporaryDirectory() as folder:
        made = Path(folder) / "contract.ts"
        subprocess.run([npx, "--yes", *MAKER, "openapi-typescript", str(HERE / "openapi.json"), "--output", str(made)], check=True, stdout=subprocess.DEVNULL)
        return f"{first_line(doc)}\n{made.read_text('utf-8')}"


if __name__ == "__main__":
    for name, text in files().items():
        (HERE / name).write_text(text, "utf-8", newline="\n")
        print(f"{HERE / name}: {len(text) // 1000} KB")
    text = types(files()["openapi.json"])
    TYPES.write_text(text, "utf-8", newline="\n")
    print(f"{TYPES}: {len(text) // 1000} KB")
