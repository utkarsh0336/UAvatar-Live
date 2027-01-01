"""What people upload lies sealed on the disk, and every page still gets it (task 14.2; the vault itself: test_vault.py). Also a file from before, and after a new key."""
from __future__ import annotations

from school import vault
from school.modules.knowledge import read
from school.modules.studio import files as forms
from school.settings import data

WORDS = b"Only this school may read these words about equations. "


def test_every_module_opens_its_files_through_the_vault():
    assert set(vault.PLACES) <= set(vault.SEALED)


def test_a_book_of_the_library(client, as_):
    made = client.post("/library/files", headers=as_("admin@haifa"), files={"file": ("secret.txt", WORDS * 40)}, data={"name": "secret.txt"})
    assert made.status_code == 201, made.text
    get = lambda who="admin@haifa": client.get(f"/library/items/{made.json()['id']}/file", headers=as_(who))
    lying = [f for f in (data() / "library").rglob("*") if f.is_file()]
    assert lying and all(vault.key_of(f) and WORDS not in f.read_bytes() for f in lying)
    assert get().content == WORDS * 40 and get("admin@bergen").status_code == 404
    old = lying[0]
    plain = vault.read(old)
    old.write_bytes(plain)  # as it lay there before
    assert get().status_code == 200
    assert vault.take_over() == 1 and vault.key_of(old)
    vault.new_key()
    assert get().content == WORDS * 40


def test_a_paper_of_the_knowledge_and_a_signed_form():
    name = read.keep(WORDS)
    assert WORDS not in (read.folder() / name).read_bytes() and read.kept(name) == WORDS and read.keep(WORDS) == name
    forms.keep("00000000-0000-0000-0000-00000000beef", b"%PDF- signed by somebody")
    path = data() / "studio/forms/00000000-0000-0000-0000-00000000beef.form"
    assert b"signed" not in path.read_bytes() and forms.form("00000000-0000-0000-0000-00000000beef") == b"%PDF- signed by somebody"
    forms.forget("00000000-0000-0000-0000-00000000beef")
    assert not path.exists() and forms.form("00000000-0000-0000-0000-00000000beef") is None
    (read.folder() / name).unlink()
