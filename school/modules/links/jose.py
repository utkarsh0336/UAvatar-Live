"""Signed tokens of other programs (JSON Web Tokens), for LTI 1.3 and OpenID Connect: read and checked, and signed with a key of our own.

The mathematics is not ours: it is done by OpenSSL, the same library that Python itself carries for https (the module `ssl`), called through ctypes. No package is needed.
Only one way to sign is known here, RS256 (RSA with SHA-256): LTI 1.3 demands it, and Google and Microsoft use it. What a token says about its own way is never followed:
"none", HS256 with a public key as the secret, a key or an address of a key inside the token (jwk, jku, x5u) are refused.

    claims = read(token, keys, issuer=..., audience=..., nonce=...)     the claims of a token whose signature, sender, receiver, time and nonce are right; else Wrong
    token = sign({...}, key)                                            signed with one of our keys
    key = make()                                                        a new key of 2048 bits: private (PEM, to be sealed) and public (JWK, for everybody)
"""
from __future__ import annotations

import base64
import binascii
import ctypes
import ctypes.util
import hashlib
import json
import re
import secrets
import ssl  # noqa: F401 - loads OpenSSL into this program
import time
from dataclasses import dataclass
from functools import cache

LONGEST = 32_000  # signs of a token: one of a school with many groups has about 4,000
LEEWAY = 60  # seconds that two clocks may differ
OLDEST = 600  # seconds since a token was made; it is made for this very moment
PART = re.compile(r"[A-Za-z0-9_-]+")
_BITS = (2048, 8192)


class Wrong(ValueError):
    """This token is not taken. `code` says why, for our log; the person reads only that it did not work."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class NoOpenSSL(RuntimeError):
    """OpenSSL 3 of this Python cannot be reached. Then nothing is signed or checked, and nobody gets in."""


# ---- OpenSSL

_P, _N, _C = ctypes.c_void_p, ctypes.c_size_t, ctypes.c_char_p
_CALLS = {
    "BIO_new": (_P, [_P]), "BIO_s_mem": (_P, []), "BIO_new_mem_buf": (_P, [_C, ctypes.c_int]), "BIO_ctrl": (ctypes.c_long, [_P, ctypes.c_int, ctypes.c_long, _P]), "BIO_free": (ctypes.c_int, [_P]),
    "EVP_PKEY_Q_keygen": (_P, None), "EVP_PKEY_free": (None, [_P]), "EVP_PKEY_get_bits": (ctypes.c_int, [_P]),
    "PEM_write_bio_PrivateKey": (ctypes.c_int, [_P, _P, _P, _P, ctypes.c_int, _P, _P]), "PEM_read_bio_PrivateKey": (_P, [_P, _P, _P, _P]), "d2i_PUBKEY": (_P, [_P, ctypes.POINTER(_C), ctypes.c_long]),
    "i2d_PUBKEY": (ctypes.c_int, [_P, _P]), "EVP_sha256": (_P, []), "EVP_MD_CTX_new": (_P, []), "EVP_MD_CTX_free": (None, [_P]), "ERR_clear_error": (None, []),
    "EVP_DigestSignInit": (ctypes.c_int, [_P, _P, _P, _P, _P]), "EVP_DigestSign": (ctypes.c_int, [_P, _P, ctypes.POINTER(_N), _C, _N]),
    "EVP_DigestVerifyInit": (ctypes.c_int, [_P, _P, _P, _P, _P]), "EVP_DigestVerify": (ctypes.c_int, [_P, _C, _N, _C, _N]),
}


@cache
def _lib() -> ctypes.CDLL:
    """The OpenSSL that `ssl` has loaded: on Windows by its name, elsewhere through the file of `_ssl`, whose library it is."""
    import _ssl
    tries = [getattr(_ssl, "__file__", None), "libcrypto-3-x64.dll", "libcrypto-3.dll", "libcrypto-3-arm64.dll", ctypes.util.find_library("crypto")]
    for name in filter(None, tries):
        try:
            lib = ctypes.CDLL(name)
            for call, (gives, takes) in _CALLS.items():
                function = getattr(lib, call)
                function.restype = gives
                if takes is not None:
                    function.argtypes = takes
            return lib
        except (OSError, AttributeError):
            continue
    raise NoOpenSSL("OpenSSL 3 of this Python cannot be reached, so no token can be checked.")


def possible() -> bool:
    try:
        return bool(_lib())
    except NoOpenSSL:
        return False


class _Key:
    """A key inside OpenSSL, given back to it at the end."""

    def __init__(self, pointer: int | None) -> None:
        if not pointer:
            _lib().ERR_clear_error()
            raise Wrong("key")
        self.pointer = pointer

    def __enter__(self) -> int:
        return self.pointer

    def __exit__(self, *_) -> None:
        _lib().EVP_PKEY_free(self.pointer)


def _private(pem: bytes) -> _Key:
    lib = _lib()
    bio = lib.BIO_new_mem_buf(pem, len(pem))
    try:
        return _Key(lib.PEM_read_bio_PrivateKey(bio, None, None, None))
    finally:
        lib.BIO_free(bio)


def _length(n: int) -> bytes:
    return bytes([n]) if n < 128 else (b := n.to_bytes((n.bit_length() + 7) // 8, "big")) and bytes([0x80 | len(b)]) + b


def _der(tag: int, content: bytes) -> bytes:
    return bytes([tag]) + _length(len(content)) + content


def _whole(n: int) -> bytes:
    return _der(0x02, n.to_bytes(n.bit_length() // 8 + 1, "big"))


_RSA = bytes.fromhex("300d06092a864886f70d0101010500")  # the name of an RSA key in the form SubjectPublicKeyInfo


def _public(jwk: dict) -> _Key:
    """A public key as other programs publish it: {"kty": "RSA", "n": ..., "e": ...}. Short or strange ones are refused."""
    if jwk.get("kty") != "RSA":
        raise Wrong("key")
    n, e = int.from_bytes(unpacked(jwk.get("n")), "big"), int.from_bytes(unpacked(jwk.get("e")), "big")
    if not _BITS[0] <= n.bit_length() <= _BITS[1] or n % 2 == 0 or e != 65537:
        raise Wrong("key_weak")
    der = _der(0x30, _RSA + _der(0x03, b"\0" + _der(0x30, _whole(n) + _whole(e))))
    return _Key(_lib().d2i_PUBKEY(None, ctypes.byref(ctypes.c_char_p(der)), len(der)))


def _signed(pem: bytes, text: bytes) -> bytes:
    lib, context = _lib(), _lib().EVP_MD_CTX_new()
    try:
        with _private(pem) as key:
            n = ctypes.c_size_t(1024)
            out = ctypes.create_string_buffer(n.value)
            if lib.EVP_DigestSignInit(context, None, lib.EVP_sha256(), None, key) != 1 or lib.EVP_DigestSign(context, out, ctypes.byref(n), text, len(text)) != 1:
                raise Wrong("key")
            return out.raw[:n.value]
    finally:
        lib.EVP_MD_CTX_free(context)
        lib.ERR_clear_error()


def _right(jwk: dict, text: bytes, signature: bytes) -> bool:
    lib, context = _lib(), _lib().EVP_MD_CTX_new()
    try:
        with _public(jwk) as key:
            return lib.EVP_DigestVerifyInit(context, None, lib.EVP_sha256(), None, key) == 1 and lib.EVP_DigestVerify(context, signature, len(signature), text, len(text)) == 1
    finally:
        lib.EVP_MD_CTX_free(context)
        lib.ERR_clear_error()


# ---- keys of our own

@dataclass(frozen=True)
class Own:
    kid: str
    private: str  # PEM. It is sealed before it is kept (sealed.py), and it never leaves the service
    public: dict  # JWK, for everybody


def _numbers(der: bytes) -> tuple[int, int]:
    """n and e out of the public key that OpenSSL wrote."""
    def inside(data: bytes, at: int) -> tuple[bytes, int]:
        size, at = data[at + 1], at + 2
        if size & 0x80:
            more = size & 0x7F
            size, at = int.from_bytes(data[at:at + more], "big"), at + more
        return data[at:at + size], at + size

    whole, _ = inside(der, 0)
    _, after = inside(whole, 0)
    bits, _ = inside(whole, after)
    pair, _ = inside(bits[1:], 0)
    n, after = inside(pair, 0)
    e, _ = inside(pair, after)
    return int.from_bytes(n, "big"), int.from_bytes(e, "big")


def make() -> Own:
    lib = _lib()
    with _Key(lib.EVP_PKEY_Q_keygen(None, None, _C(b"RSA"), _N(2048))) as key:
        bio = lib.BIO_new(lib.BIO_s_mem())
        try:
            if lib.PEM_write_bio_PrivateKey(bio, key, None, None, 0, None, None) != 1:
                raise NoOpenSSL("OpenSSL did not give the new key.")
            place = ctypes.c_void_p()
            size = lib.BIO_ctrl(bio, 3, 0, ctypes.byref(place))  # BIO_CTRL_INFO: where the text lies
            pem = ctypes.string_at(place, size).decode("ascii")
        finally:
            lib.BIO_free(bio)
        size = lib.i2d_PUBKEY(key, None)
        out = ctypes.create_string_buffer(size)
        lib.i2d_PUBKEY(key, ctypes.byref(ctypes.c_void_p(ctypes.addressof(out))))
    n, e = _numbers(out.raw)
    public = {"kty": "RSA", "n": packed(n.to_bytes((n.bit_length() + 7) // 8, "big")), "e": packed(e.to_bytes((e.bit_length() + 7) // 8, "big"))}
    kid = packed(hashlib.sha256(json.dumps(public, sort_keys=True, separators=(",", ":")).encode()).digest())  # the usual name of a key (RFC 7638)
    return Own(kid, pem, public | {"kid": kid, "alg": "RS256", "use": "sig"})


# ---- tokens

def packed(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def unpacked(text: object) -> bytes:
    if not isinstance(text, str) or not PART.fullmatch(text):
        raise Wrong("form")
    try:
        return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (ValueError, binascii.Error):
        raise Wrong("form") from None


def _said(text: str) -> dict:
    def once(pairs: list[tuple]) -> dict:  # a name that stands twice could be read in two ways
        if len(dict(pairs)) != len(pairs):
            raise Wrong("form")
        return dict(pairs)
    try:
        said = json.loads(unpacked(text).decode("utf-8"), object_pairs_hook=once)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
        raise Wrong("form") from None
    if not isinstance(said, dict):
        raise Wrong("form")
    return said


def sign(claims: dict, key: str, kid: str) -> str:
    """A token signed by us. `key`: the private key as PEM, opened for this moment."""
    text = ".".join(packed(json.dumps(part, separators=(",", ":"), ensure_ascii=False).encode()) for part in ({"alg": "RS256", "typ": "JWT", "kid": kid}, claims))
    return f"{text}.{packed(_signed(key.encode('ascii'), text.encode('ascii')))}"


def head(token: str) -> dict:
    """The first part of a token, not checked: only to find the key it names."""
    parts = token.split(".") if isinstance(token, str) and len(token) <= LONGEST else []
    if len(parts) != 3 or not all(PART.fullmatch(p) for p in parts):
        raise Wrong("form")
    first = _said(parts[0])
    if first.get("alg") != "RS256":
        raise Wrong("alg")
    if first.get("crit") is not None or not isinstance(first.get("kid", ""), str):
        raise Wrong("form")
    return first


def checked(token: str, keys: list[dict]) -> dict:
    """What a token says, when one of these keys signed it."""
    kid = head(token).get("kid", "")
    text, _, signature = token.rpartition(".")
    fits = [k for k in keys if isinstance(k, dict) and k.get("kty") == "RSA" and k.get("use", "sig") == "sig" and k.get("alg", "RS256") == "RS256" and (not kid or k.get("kid") == kid)]
    if not fits:
        raise Wrong("unknown_key")
    if not kid and len(fits) > 1:
        raise Wrong("no_kid")
    if not any(_right(k, text.encode("ascii"), unpacked(signature)) for k in fits[:3]):
        raise Wrong("signature")
    return _said(text.partition(".")[2])


def read(token: str, keys: list[dict], *, issuer: str, audience: str, nonce: str, now: float | None = None) -> dict:
    """The claims of a token that somebody was given for us, just now and once. Whoever gives it a nonce sees to it that the nonce counts only once."""
    claims, now = checked(token, keys), time.time() if now is None else now
    to = claims.get("aud")
    to = [to] if isinstance(to, str) else to
    if claims.get("iss") != issuer:
        raise Wrong("issuer")
    if not isinstance(to, list) or audience not in to or (len(to) > 1 or "azp" in claims) and claims.get("azp") != audience:
        raise Wrong("audience")
    times = [claims.get("exp"), claims.get("iat"), claims.get("nbf", 0)]
    if not all(isinstance(t, (int, float)) and not isinstance(t, bool) for t in times):
        raise Wrong("time")
    if times[0] <= now - LEEWAY or times[1] > now + LEEWAY or times[1] < now - OLDEST or times[2] > now + LEEWAY:
        raise Wrong("time")
    if not nonce or not isinstance(claims.get("nonce"), str) or not secrets.compare_digest(claims["nonce"].encode(), nonce.encode()):
        raise Wrong("nonce")
    if not isinstance(claims.get("sub"), str) or not 0 < len(claims["sub"]) <= 255 or not claims["sub"].isprintable():
        raise Wrong("person")
    return claims
