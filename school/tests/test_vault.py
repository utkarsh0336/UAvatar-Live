"""What people bring lies sealed on the disk (vault.py), with a key that is neither in the database nor in the repository, and the key can be changed."""
from __future__ import annotations

import base64
import io
import os
import time

import pytest

from school import keys, vault


@pytest.fixture
def own(tmp_path, monkeypatch):
    """A data folder of its own, so that no other test sees another key."""
    monkeypatch.setenv("UAVATAR_SCHOOL_DATA", str(tmp_path / "data"))
    for setting in (*keys.NAMES.values(), keys.SIGN_IN, "SCHOOL_BACKUP"):
        monkeypatch.delenv(setting, raising=False)
    monkeypatch.setattr(vault, "SEALED", vault.PLACES)
    return tmp_path / "data"


def test_sealed_on_the_disk_and_whole_again(own):
    for n in (0, 1, vault.PIECE - 1, vault.PIECE, vault.PIECE + 1, 2 * vault.PIECE, 3_000_001):
        content, path = (b"A name in a book. " * (n // 18 + 1))[:n], own / "library/s/file"
        vault.write(path, content)
        raw = path.read_bytes()
        assert vault.read(path) == content and raw.startswith(vault.FIRST) and b"A name" not in raw
        vault.write(path, content)
        assert n == 0 or path.read_bytes() != raw, "the same file twice does not look the same"
    assert [p.name for p in own.glob("library/s/*")] == ["file"], "nothing half is left"


def test_a_changed_file_does_not_open(own):
    path = own / "studio/forms/a.form"
    vault.write(path, os.urandom(2 * vault.PIECE + 500))
    raw = path.read_bytes()
    piece = vault.PIECE + vault.SEAL
    head, one, two, rest = raw[:34], raw[34:34 + piece], raw[34 + piece:34 + 2 * piece], raw[34 + 2 * piece:]
    wrong = {"one bit": raw[:100] + bytes([raw[100] ^ 1]) + raw[101:], "cut at a piece": head + one + two, "cut anywhere": raw[:-1], "pieces exchanged": head + two + one + rest,
             "something behind it": raw + b"x", "another salt": raw[:20] + b"x" + raw[21:], "only the head": head, "a piece twice": head + one + one + two + rest}
    for how, bad in wrong.items():
        path.write_bytes(bad)
        with pytest.raises(vault.Locked):
            vault.read(path)
            pytest.fail(how)
    path.with_name("b.form").write_bytes(raw)  # the form of one avatar laid in the place of another
    with pytest.raises(vault.Locked):
        vault.read(path.with_name("b.form"))


def test_nothing_comes_out_before_its_seal_was_checked():
    key, out = os.urandom(32), io.BytesIO()
    vault.seal(io.BytesIO(b"a" * vault.PIECE + b"b" * 10).read, out, key, "x")
    raw = bytearray(out.getvalue())
    raw[-40] ^= 1  # the second piece
    pieces = vault.unseal(io.BytesIO(bytes(raw)).read, [key], "x")
    assert next(pieces) == b"a" * vault.PIECE
    with pytest.raises(vault.Locked):
        next(pieces)


def test_old_files_are_taken_over_and_the_key_is_changed(own):
    old = own / "knowledge/files/abc"
    old.parent.mkdir(parents=True)
    old.write_bytes(b"%PDF- a book from before")
    vault.write(own / "library/uavatar/def", b"a new one")
    assert vault.read(old) == b"%PDF- a book from before" and vault.key_of(old) is None
    assert vault.take_over() == 1 and vault.take_over() == 0
    assert b"book" not in old.read_bytes() and vault.read(old) == b"%PDF- a book from before"
    first = keys.ring("files")[0]
    assert vault.new_key() == 2
    assert keys.ring("files") != [first] and len(keys.ring("files")) == 1
    assert vault.read(old) == b"%PDF- a book from before" and vault.read(own / "library/uavatar/def") == b"a new one"
    (own / "keys/files.key").write_text(base64.b64encode(first).decode())  # with the old key nothing opens any more
    with pytest.raises(vault.Locked):
        vault.read(old)


def test_a_file_that_its_module_opens_by_itself_stays_as_it_is(own, monkeypatch):
    monkeypatch.setattr(vault, "SEALED", ("studio/forms",))
    for place in ("library/uavatar", "studio/forms"):
        (own / place).mkdir(parents=True)
        (own / place / "x").write_bytes(b"plain")
    assert vault.take_over() == 1 and (own / "library/uavatar/x").read_bytes() == b"plain" and vault.key_of(own / "studio/forms/x")


def test_a_server_needs_its_keys_from_outside(own, monkeypatch, tmp_path):
    monkeypatch.setenv("SCHOOL_LIVE", "1")
    for name, setting in keys.NAMES.items():
        with pytest.raises(keys.NoKey, match=setting):
            keys.ring(name)
        with pytest.raises(keys.NoKey):
            keys.add(name)
        monkeypatch.setenv(setting, "c2hvcnQ=")
        with pytest.raises(keys.NoKey, match="32 random bytes"):
            keys.ring(name)
    assert not (own / "keys").exists(), "nothing is made by itself on a server"
    one, two = os.urandom(32), os.urandom(32)
    monkeypatch.setenv("SCHOOL_FILE_KEY", base64.b64encode(one).decode())
    vault.write(own / "library/a", b"text")
    monkeypatch.setenv("SCHOOL_FILE_KEY", f"{base64.b64encode(two).decode()},{base64.b64encode(one).decode()}")  # the new one in front: both open, the first seals
    assert vault.read(own / "library/a") == b"text" and vault.take_over() == 1
    monkeypatch.setenv("SCHOOL_FILE_KEY", base64.b64encode(two).decode())
    assert vault.read(own / "library/a") == b"text"
    file = tmp_path / "new-server.env"
    keys.make(file)
    lines = dict(line.split("=", 1) for line in file.read_text().split())
    assert set(lines) == {keys.SIGN_IN, *keys.NAMES.values()} and all(len(base64.b64decode(v)) == 32 for v in lines.values()) and len(set(lines.values())) == 4
    with pytest.raises(FileExistsError):
        keys.make(file)


def test_a_server_takes_no_open_file_in_the_place_of_a_sealed_one(own, monkeypatch):
    path = own / "knowledge/files/abc"
    vault.write(path, b"the real page")
    path.write_bytes(b"another page")
    assert vault.read(path) == b"another page", "a PC reads what lies there from before"
    monkeypatch.setattr(vault, "practice", lambda: False)
    with pytest.raises(vault.Locked):
        vault.read(path)
    assert vault.read(path, old=True) == b"another page", "only the command that seals old files and the copies take it"


def test_it_is_fast_enough_for_the_pages(own):
    """A book of 20 MB opens in well under two seconds, also on a full laptop (measured there: about 0.16 s)."""
    path = own / "library/book"
    vault.write(path, os.urandom(20 * 1024 * 1024))
    began = time.perf_counter()
    vault.read(path)
    took = time.perf_counter() - began
    print(f"20 MB opened in {took:.2f} s")
    assert took < 2
