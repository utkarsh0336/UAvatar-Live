"""The contract of the first service, with first_contract.json. The pages still speak it. Prompt 2 puts the service, prompt 4 the pages on trainer/contract; then this goes."""
from __future__ import annotations

import json
from functools import cache
from pathlib import Path

import fastjsonschema

CONTRACT = json.loads((Path(__file__).parent / "first_contract.json").read_text("utf-8"))


class Wrong(ValueError):
    """Something does not fit the contract. The message names the place."""


@cache
def _checker(name: str):
    return fastjsonschema.compile({"$schema": "http://json-schema.org/draft-07/schema#", "$ref": f"#/definitions/{name}", "definitions": CONTRACT["definitions"]})


def check(name: str, value) -> None:
    try:
        _checker(name)(value)
    except fastjsonschema.JsonSchemaValueException as e:
        raise Wrong(e.message.replace("data.", "").replace("data ", "this ")) from None
