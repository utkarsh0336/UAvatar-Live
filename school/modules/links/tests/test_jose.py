"""Signed tokens (jose.py): the example of the standard, our own keys looked at with plain numbers, and everything that must not get through."""
from __future__ import annotations

import base64
import hashlib
import json
import time

import pytest

from school.modules.links import jose

# RFC 7515, appendix A.2: a token that others made, with its public key.
RFC = ("eyJhbGciOiJSUzI1NiJ9.eyJpc3MiOiJqb2UiLA0KICJleHAiOjEzMDA4MTkzODAsDQogImh0dHA6Ly9leGFtcGxlLmNvbS9pc19yb290Ijp0cnVlfQ."
       "cC4hiUPoj9Eetdgtv3hF80EGrhuB__dzERat0XF9g2VtQgr9PJbu3XOiZj5RZmh7AAuHIm4Bh-0Qc_lF5YKt_O8W2Fp5jujGbds9uJdbF9CUAr7t1dnZcAcQjbKBYNX4BAynRFdiuB--f_nZLgrnbyTyWzO75vRK5h6xBArLIARNPvkSjtQBMHlb1L07Qe7K"
       "0GarZRmB_eSN9383LcOLn6_dO--xi12jzDwusC-eOkHWEsqtFZESc6BfI7noOPqvhJ1phCnvWh6IeYI2w9QOYEUipUTI8np6LbgGY9Fs98rqVt5AXLIhWkWywlVmtVrBp0igcN_IoypGlUPQGe77Rw")
RFC_KEY = {"kty": "RSA", "e": "AQAB", "n": ("ofgWCuLjybRlzo0tZWJjNiuSfb4p4fAkd_wWJcyQoTbji9k0l8W26mPddxHmfHQp-Vaw-4qPCJrcS2mJPMEzP1Pt0Bm4d4QlL-yRT-SFd2lZS-pCgNMsD1W_YpRPEwOWvG6b32690r2jZ47soMZo9wGzjb_7OMg0LOL-bSf63kpaSHSXndS5z5rexMdbBYUsLA9e-"
                                            "KXBdQOS-UTo7WTBEMa2R2CapHg665xsmtdVMTBQY4uDZlxvb3qCo5ZwKh9kG4LT6_I5IhlJH7aGhyxXFvUK-DWNmoudF8NAco9_h9iaGNj8q2ethFkMLs91kzk2PAcDTW9gb54h4FRWyuXpoQ")}


@pytest.fixture(scope="module")
def key() -> jose.Own:
    return jose.make()


def claims(**more) -> dict:
    return {"iss": "https://moodle.example", "aud": "client", "sub": "person-7", "iat": time.time(), "exp": time.time() + 300, "nonce": "once"} | more


def signed(key: jose.Own, **more) -> str:
    return jose.sign({k: v for k, v in claims(**more).items() if v is not None}, key.private, key.kid)


def read(token: str, *keys: dict) -> dict:
    return jose.read(token, list(keys), issuer="https://moodle.example", audience="client", nonce="once")


def why(token: str, *keys: dict) -> str:
    with pytest.raises(jose.Wrong) as no:
        read(token, *keys)
    return no.value.code


def test_the_example_of_the_standard():
    assert jose.checked(RFC, [RFC_KEY])["iss"] == "joe"
    changed = RFC.replace("eyJpc3MiOiJqb2Ui", "eyJpc3MiOiJqb2Uj")
    with pytest.raises(jose.Wrong):
        jose.checked(changed, [RFC_KEY])


def test_our_signature_with_plain_numbers(key):
    """The same rule written out (RFC 8017, 8.2.2), without OpenSSL: signature^e mod n is 00 01 ff... 00, the name of SHA-256, and the hash."""
    text, _, signature = signed(key).rpartition(".")
    n = int.from_bytes(jose.unpacked(key.public["n"]), "big")
    assert n.bit_length() == 2048
    block = pow(int.from_bytes(jose.unpacked(signature), "big"), 65537, n).to_bytes(256, "big")
    assert block == b"\0\1" + b"\xff" * 202 + b"\0" + bytes.fromhex("3031300d060960864801650304020105000420") + hashlib.sha256(text.encode()).digest()


def test_a_right_token_gets_in(key):
    assert read(signed(key), key.public)["sub"] == "person-7"
    assert read(signed(key, aud=["client", "other"], azp="client"), key.public)


def test_a_changed_token_does_not(key):
    head, body, signature = signed(key).split(".")
    other = jose.packed(json.dumps(claims(sub="person-1")).encode())
    assert why(f"{head}.{other}.{signature}", key.public) == "signature"
    assert why(f"{head}.{body}.{signature[:-4]}AAAA", key.public) == "signature"
    assert why(f"{head}.{body}.", key.public) == "form"
    assert why(f"{head}.{body}", key.public) == "form"


def test_what_the_token_says_about_its_own_way_is_never_followed(key):
    body = jose.packed(json.dumps(claims()).encode())
    for alg in ("none", "None", "HS256", "RS512", "ES256", ""):
        head = jose.packed(json.dumps({"alg": alg, "kid": key.kid}).encode())
        assert why(f"{head}.{body}.{jose.packed(b'x' * 256)}", key.public) == "alg"
    # the public key as the secret of HS256, and a key of his own inside the token
    import hmac
    head = jose.packed(json.dumps({"alg": "HS256", "kid": key.kid}).encode())
    assert why(f"{head}.{body}.{jose.packed(hmac.new(key.public['n'].encode(), f'{head}.{body}'.encode(), 'sha256').digest())}", key.public) == "alg"
    his = jose.make()
    head = jose.packed(json.dumps({"alg": "RS256", "kid": key.kid, "jwk": his.public}).encode())
    from school.modules.links.jose import _signed
    assert why(f"{head}.{body}.{jose.packed(_signed(his.private.encode(), f'{head}.{body}'.encode()))}", key.public) == "signature"


def test_sender_receiver_time_nonce(key):
    now = time.time()
    for more, code in (({"iss": "https://other.example"}, "issuer"), ({"aud": "somebody else"}, "audience"), ({"aud": ["client", "b"]}, "audience"), ({"aud": None}, "audience"), ({"azp": "b"}, "audience"),
                       ({"exp": now - 120}, "time"), ({"exp": None}, "time"), ({"exp": "tomorrow"}, "time"), ({"exp": True}, "time"), ({"iat": now + 500}, "time"), ({"iat": now - 4000}, "time"), ({"nbf": now + 500}, "time"),
                       ({"nonce": "twice"}, "nonce"), ({"nonce": None}, "nonce"), ({"nonce": 7}, "nonce"), ({"sub": ""}, "person"), ({"sub": None}, "person"), ({"sub": "x" * 300}, "person"), ({"sub": "a\x00b"}, "person")):
        assert why(signed(key, **more), key.public) == code, more


def test_keys(key):
    other = jose.make()
    assert why(signed(key), other.public) == "unknown_key"
    assert why(signed(key)) == "unknown_key"
    assert read(signed(key), other.public, key.public)
    assert why(signed(key), key.public | {"use": "enc"}) == "unknown_key"
    assert why(signed(key), other.public | {"kid": key.kid}) == "signature"
    short = key.public | {"n": jose.packed((2 ** 1023 + 1).to_bytes(128, "big"))}
    assert why(signed(key), short) == "key_weak"
    assert why(signed(key), key.public | {"e": "Aw"}) == "key_weak"
    assert why(signed(key), {"kty": "RSA", "kid": key.kid}) == "form"
    nameless = jose.sign(claims(), key.private, "")
    assert read(nameless, key.public) and why(nameless, key.public, other.public) == "no_kid"


def test_what_is_no_token_at_all(key):
    twice = '{"alg": "RS256", "alg": "none"}'
    for text in ("", "a", "a.b.c", "..", "é.é.é", "x" * 40_000, None, 7, f"{base64.urlsafe_b64encode(b'[1]').decode().rstrip('=')}.e30.e30", f"{jose.packed(twice.encode())}.e30.e30", f"{jose.packed(b'[' * 5000)}.e30.e30"):
        assert why(text, key.public) == "form"
