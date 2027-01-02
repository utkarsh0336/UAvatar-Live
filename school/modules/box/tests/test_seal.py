"""What lies on the disk of a box is encrypted, and what was changed there does not open."""
from __future__ import annotations

import io
import os

import pytest

from school.boxed import seal

try:
    seal.cipher(bytes(32))
except RuntimeError:
    pytest.skip("no AES-GCM here: no Windows, and the package cryptography is not there", allow_module_level=True)


def test_it_is_aes_256_gcm():
    """A known answer (NIST's GCM test vectors, 256 bits, with data beside it): so it is the real thing, and the package and Windows read each other's files."""
    c = seal.cipher(bytes.fromhex("feffe9928665731c6d6a8f9467308308feffe9928665731c6d6a8f9467308308"))
    plain = bytes.fromhex("d9313225f88406e5a55909c5aff5269a86a7a9531534f7da2e4c303d8a318a721c3c0c95956809532fcf0e2449a6b525b16aedf5aa0de657ba637b39")
    about, nonce = bytes.fromhex("feedfacedeadbeeffeedfacedeadbeefabaddad2"), bytes.fromhex("cafebabefacedbaddecaf888")
    sealed = c.seal(nonce, plain, about)
    assert sealed.hex() == "522dc1f099567d07f47f37a32a84427d643a8cdcbfe5c0c97598a2bd2555d1aa8cb08e48590dbb3da7b08b1056828838c5f61e6393ba7a0abcc9f662" + "76fc6ece0f4e1768cddf8853bb2d551b"
    assert c.open(nonce, sealed, about) == plain
    with pytest.raises(seal.Broken):
        c.open(nonce, sealed[:-1] + bytes([sealed[-1] ^ 1]), about)
    with pytest.raises(seal.Broken):
        c.open(nonce, sealed, b"another")


@pytest.mark.parametrize("size", [0, 1, seal.PIECE - 1, seal.PIECE, seal.PIECE + 1, 3 * seal.PIECE + 17])
def test_a_file_comes_back_as_it_was(tmp_path, size):
    key, data = seal.Key.new(tmp_path / "key"), os.urandom(size)
    seal.copy(io.BytesIO(data), tmp_path / "a", key, "a")
    assert seal.read(tmp_path / "a", key, "a") == data and seal.Reader(tmp_path / "a", key, "a").read() == data
    assert size < 16 or data[:16] not in (tmp_path / "a").read_bytes()


def test_what_was_changed_moved_or_cut_does_not_open(tmp_path):
    key, file = seal.Key.new(tmp_path / "key"), tmp_path / "a"
    seal.write(file, key, "a", b"Noam" * 600_000)
    whole = file.read_bytes()
    step = seal.PIECE + seal.OVER
    for wrong in (whole[:200] + bytes([whole[200] ^ 1]) + whole[201:], whole[:len(seal.MAGIC) + step], whole[:-3], whole[:len(seal.MAGIC)] + whole[len(seal.MAGIC) + step:], b"other" + whole):
        file.write_bytes(wrong)
        with pytest.raises(seal.Broken):
            seal.read(file, key, "a")
    file.write_bytes(whole)
    with pytest.raises(seal.Broken):
        seal.read(file, key, "b")  # the same bytes under another name
    with pytest.raises(seal.Broken):
        seal.read(file, seal.Key.new(tmp_path / "other"), "a")


def test_a_download_goes_on_where_it_stopped(tmp_path):
    key, data = seal.Key.new(tmp_path / "key"), os.urandom(3 * seal.PIECE + 500)
    first = seal.Writer(tmp_path / "a", key, "a")
    first.write(data[:2 * seal.PIECE + 77])
    first.stop()
    with open(tmp_path / "a", "ab") as f:
        f.write(b"half a piece")  # the power went away while it wrote
    again = seal.Writer(tmp_path / "a", key, "a", go_on=True)
    assert again.have == 2 * seal.PIECE
    again.write(data[again.have:])
    again.finish()
    assert seal.read(tmp_path / "a", key, "a") == data


def test_the_key_lies_closed_on_the_disk(tmp_path):
    key = seal.Key.new(tmp_path / "key")
    assert seal.Key.read(tmp_path / "key").raw == key.raw and key.part("a") != key.part("b")
    if os.name == "nt":
        assert key.raw not in (tmp_path / "key").read_bytes()
        (tmp_path / "key").write_bytes(b"x" * 100)
        with pytest.raises(seal.Broken):
            seal.Key.read(tmp_path / "key")
