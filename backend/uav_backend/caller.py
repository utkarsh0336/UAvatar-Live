"""Local-call identity; intentionally excluded from provider prompts and reconnect storage."""
import re
import unicodedata


def display_name(value: object) -> str:
    if not isinstance(value, str) or len(value) > 80:
        return ""
    if any(unicodedata.category(ch).startswith("C") for ch in value):
        return ""
    name = " ".join(unicodedata.normalize("NFC", value).split())
    if not 1 <= len(name) <= 48 or not any(ch.isalpha() for ch in name):
        return ""
    return name if all(ch in " .-'’" or unicodedata.category(ch)[0] in "LM" for ch in name) else ""


_NAME_QUESTION = re.compile(
    r"^(?:(?:hey|hi) nancy[, ]+)?(?:(?:what is|what'?s) my name|"
    r"(?:do you know|do you remember|can you tell me|tell me|say) my name)[?!. ]*$",
    re.I,
)


def asks_name(text: str) -> bool:
    return _NAME_QUESTION.fullmatch(" ".join(text.replace("’", "'").split())) is not None
