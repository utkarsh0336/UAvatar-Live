"""Keys in the key store of the system (the package keyring; on Windows the Credential Manager). Never in a file, a log, an error text, the chat or git.

Names: modal-token-id, modal-token-secret (the API token of Modal), modal-proxy-key, modal-proxy-secret (the proxy token of the live bridge), runpod-key, acecloud-key.
TRAINER_KEYS=memory keeps them in this process only: for the tests. TRAINER_KEYS=made-up does the same and says words that are no keys for the two tokens of Modal, also in the
programs that a test starts: for the Modal of the tests (tests/fake_modal).
"""
from __future__ import annotations

import os
import re

SERVICE = "uavatar-trainer"
NAMES = ("modal-token-id", "modal-token-secret", "modal-proxy-key", "modal-proxy-secret", "runpod-key", "acecloud-key", "acecloud-ssh", "amd-ssh")  # <place>-ssh: the private SSH key of a place by hand
_MEMORY: dict[str, str] = {}


class NoKeyStore(Exception):
    """In one sentence, why the key store cannot be used."""


def _store():
    if os.environ.get("TRAINER_KEYS") in ("memory", "made-up"):
        return None
    try:
        import keyring
        from keyring.backends.fail import Keyring as Fails
    except ImportError:
        raise NoKeyStore("The package keyring is missing: python -m trainer loads it.") from None
    if isinstance(keyring.get_keyring(), Fails):
        raise NoKeyStore("This system has no key store that keyring can use.")
    return keyring


def made_up() -> bool:
    """Practice: no key of Modal can be read at all, so nothing that runs now can cost anything."""
    return os.environ.get("TRAINER_KEYS") == "made-up"


def get(name: str) -> str:
    """The key, or "" when there is none."""
    if name not in NAMES:
        raise KeyError(name)
    store = _store()
    if store is None and made_up() and name.startswith("modal-"):
        return f"made-up {name}"
    return _MEMORY.get(name, "") if store is None else store.get_password(SERVICE, name) or ""


def put(name: str, value: str) -> None:
    if name not in NAMES:
        raise KeyError(name)
    if not value or not value.strip() or "\n" in value:
        raise ValueError("A key is one line of letters and signs.")
    store = _store()
    if store is None:
        _MEMORY[name] = value.strip()
    else:
        store.set_password(SERVICE, name, value.strip())


def forget(name: str) -> None:
    store = _store()
    if store is None:
        _MEMORY.pop(name, None)
        return
    try:
        store.delete_password(SERVICE, name)
    except Exception:  # noqa: BLE001 - there was none
        pass


def hide(text: str) -> str:
    """Every key that the store holds, and everything that looks like a token of Modal, becomes ***: for whatever goes onto a screen or into a log."""
    for name in NAMES:
        try:
            value = get(name)
        except NoKeyStore:
            value = ""
        if value:
            text = text.replace(value, "***")
    return re.sub(r"\b(ak|as|wk|ws)-[A-Za-z0-9]{12,}\b", r"\1-***", text)
