"""python -m trainer.contract: writes openapi.json and examples.json. A test fails while they are older than the models."""
import json
from pathlib import Path

from .calls import app
from .examples import EXAMPLES
from .schema import openapi

HERE = Path(__file__).parent


def files() -> dict[str, str]:
    examples = {name: example.model_dump(mode="json") for name, example in EXAMPLES.items()}
    return {name: json.dumps(data, ensure_ascii=False, indent=1) + "\n" for name, data in (("openapi.json", openapi(app)), ("examples.json", examples))}


if __name__ == "__main__":
    for name, text in files().items():
        (HERE / name).write_text(text, "utf-8", newline="\n")
        print(f"{HERE / name}: {len(text) // 1000} KB")
