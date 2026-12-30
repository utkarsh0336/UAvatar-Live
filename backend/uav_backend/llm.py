"""LLM interface plus the Groq (streaming) and offline fixture implementations.

Only the conversation messages are sent to Groq. The API key is used in one
request header and is never logged, echoed, or returned.
"""
from __future__ import annotations

import json
import re
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Iterator, Protocol

requests_sent = 0  # to Groq, since the start of the server (costs.py)

Message = dict  # {"role": "system"|"user"|"assistant", "content": str}


class Cancelled(Exception):
    pass


class LLMError(Exception):
    """Provider error with a message that is safe to show (no secrets)."""


@dataclass
class StreamStats:
    request_sent_at: float = 0.0
    first_token_at: float | None = None
    finished_at: float | None = None
    model: str = ""
    chunks: int = 0
    reply_source: dict[str, str] | None = None  # deterministic local KB evidence, never spoken

    @property
    def first_token_ms(self) -> float | None:
        if self.first_token_at is None:
            return None
        return (self.first_token_at - self.request_sent_at) * 1000


class LLM(Protocol):
    name: str

    def stream(self, messages: list[Message], cancel: threading.Event, stats: StreamStats) -> Iterator[str]:
        ...


def parse_sse_lines(lines: Iterator[bytes]) -> Iterator[str]:
    """Yield text deltas from OpenAI-compatible SSE lines (`data: {...}` ... `data: [DONE]`).

    Reasoning fields (e.g. `delta.reasoning`) are ignored: only `choices[0].delta.content` is spoken.
    """
    for raw in lines:
        line = raw.decode("utf-8", errors="replace").strip() if isinstance(raw, bytes) else raw.strip()
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            return
        try:
            obj = json.loads(data)
        except json.JSONDecodeError:
            continue
        if "error" in obj:
            raise LLMError(f"provider error: {str(obj['error'].get('message', 'unknown'))[:200]}")
        for choice in obj.get("choices") or []:
            delta = (choice or {}).get("delta") or {}
            content = delta.get("content")
            if content:
                yield content


class GroqLLM:
    name = "groq"

    def __init__(self, api_key: str, model: str, base_url: str, reasoning_effort: str = "",
                 max_completion_tokens: int = 400, timeout_s: float = 30.0, temperature: float = 0.6):
        self._key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.reasoning_effort = reasoning_effort
        self.max_completion_tokens = max_completion_tokens
        self.timeout_s = timeout_s
        self.temperature = temperature

    def __repr__(self) -> str:  # never show the key
        return f"GroqLLM(model={self.model!r})"

    def build_body(self, messages: list[Message]) -> dict:
        body = {"model": self.model, "messages": messages, "stream": True,
                "max_completion_tokens": self.max_completion_tokens, "temperature": self.temperature}
        if self.reasoning_effort:
            body["reasoning_effort"] = self.reasoning_effort
        return body

    def stream(self, messages: list[Message], cancel: threading.Event, stats: StreamStats) -> Iterator[str]:
        if not self._key or self._key.startswith("your-"):
            raise LLMError("GROQ_API_KEY is not set in backend/.env")
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(self.build_body(messages)).encode("utf-8"),
            headers={"Authorization": f"Bearer {self._key}", "Content-Type": "application/json",
                     "Accept": "text/event-stream", "User-Agent": "uavatar-live-backend/0.1"},
            method="POST",
        )
        stats.model = self.model
        stats.request_sent_at = time.perf_counter()
        global requests_sent
        requests_sent += 1
        try:
            resp = urllib.request.urlopen(req, timeout=self.timeout_s)
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = json.loads(e.read().decode("utf-8", "replace")).get("error", {}).get("message", "")
            except Exception:
                pass
            which = re.search(r"\((?:RPM|RPD|TPM|TPD)\)[^.]*", detail)  # which of the limits, first: the log shows only the beginning
            raise LLMError(f"Groq HTTP {e.code}: {which[0] + '; ' if which else ''}{detail[:200]}") from None
        except urllib.error.URLError as e:
            raise LLMError(f"Groq unreachable: {e.reason}") from None
        try:
            for delta in parse_sse_lines(iter(resp.readline, b"")):
                if cancel.is_set():
                    raise Cancelled()
                if stats.first_token_at is None:
                    stats.first_token_at = time.perf_counter()
                stats.chunks += 1
                yield delta
            if cancel.is_set():
                raise Cancelled()
        finally:
            resp.close()  # closing the stream stops generation on our side
            stats.finished_at = time.perf_counter()


class FixtureLLM:
    """Offline scripted replies for tests. Makes no network calls."""

    name = "fixture"
    model = "fixture-scripted"

    def __init__(self, first_token_delay_s: float = 0.15, token_delay_s: float = 0.02, reply: str | None = None):
        self.first_token_delay_s = first_token_delay_s
        self.token_delay_s = token_delay_s
        self.reply = reply or (
            "Thanks for asking. For small clinics we offer a starter plan with onboarding, staff training, "
            "and friendly support. Most teams are up and running within a week. We can also tailor a package "
            "to your patient volume and the services you provide. Would you like me to walk you through pricing, "
            "or would a short demo be more helpful?"
        )

    def stream(self, messages: list[Message], cancel: threading.Event, stats: StreamStats) -> Iterator[str]:
        stats.model = self.model
        stats.request_sent_at = time.perf_counter()
        if cancel.wait(self.first_token_delay_s):
            raise Cancelled()
        words = self.reply.split(" ")
        for i, w in enumerate(words):
            if cancel.is_set():
                raise Cancelled()
            if stats.first_token_at is None:
                stats.first_token_at = time.perf_counter()
            stats.chunks += 1
            yield w if i == 0 else " " + w
            if cancel.wait(self.token_delay_s):
                raise Cancelled()
        stats.finished_at = time.perf_counter()


def parse_ndjson_lines(lines) -> Iterator[str]:
    """Content deltas from an Ollama /api/chat stream (one JSON object per line)."""
    for raw in lines:
        line = raw.decode("utf-8", "replace").strip() if isinstance(raw, bytes) else str(raw).strip()
        if not line:
            continue
        obj = json.loads(line)
        if obj.get("error"):
            raise LLMError(f"Ollama: {str(obj['error'])[:200]}")
        piece = (obj.get("message") or {}).get("content") or ""
        if piece:
            yield piece
        if obj.get("done"):
            return


class OllamaChat:
    """A model served by the local Ollama daemon (127.0.0.1). Used for the router only; nothing leaves the PC."""

    name = "ollama"

    def __init__(self, base_url: str, model: str, *, num_predict: int = 40, timeout_s: float = 4.0):
        self.base_url, self.model, self.num_predict, self.timeout_s = base_url.rstrip("/"), model, num_predict, timeout_s

    def __repr__(self) -> str:
        return f"OllamaChat(model={self.model!r})"

    def stream(self, messages: list[Message], cancel: threading.Event, stats: StreamStats) -> Iterator[str]:
        body = {"model": self.model, "messages": messages, "stream": True, "think": False, "keep_alive": "30m",
                "options": {"temperature": 0, "num_predict": self.num_predict, "num_ctx": 1024}}
        req = urllib.request.Request(f"{self.base_url}/api/chat", data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"}, method="POST")
        stats.model = self.model
        stats.request_sent_at = time.perf_counter()
        try:
            resp = urllib.request.urlopen(req, timeout=self.timeout_s)
        except urllib.error.HTTPError as e:
            raise LLMError(f"Ollama HTTP {e.code}") from None
        except (urllib.error.URLError, OSError) as e:
            raise LLMError(f"Ollama unreachable: {getattr(e, 'reason', e)}") from None
        try:
            for delta in parse_ndjson_lines(iter(resp.readline, b"")):
                if cancel.is_set():
                    raise Cancelled()
                if stats.first_token_at is None:
                    stats.first_token_at = time.perf_counter()
                stats.chunks += 1
                yield delta
        finally:
            resp.close()
            stats.finished_at = time.perf_counter()


def make_llm(settings) -> LLM:
    if settings.llm_provider == "sales-pilot-local":
        from .sales_pilot import LocalSalesPilot, validate_local_settings
        validate_local_settings(settings)
        return LocalSalesPilot()
    if settings.llm_provider == "fixture":
        return FixtureLLM()
    if settings.llm_provider == "groq-sales-local":
        from .sales_pilot import validate_local_settings
        validate_local_settings(settings)
        return GroqLLM(settings.groq_api_key, settings.groq_model, settings.groq_base_url,
                       settings.groq_reasoning_effort, min(400, settings.groq_max_completion_tokens), timeout_s=12)
    if settings.llm_provider == "groq-sales":
        from .sales_pilot import validate_hosted_sales
        validate_hosted_sales(settings)
        return GroqLLM(settings.groq_api_key, settings.groq_model, settings.groq_base_url,
                       settings.groq_reasoning_effort, min(400, settings.groq_max_completion_tokens), timeout_s=12)
    if settings.llm_provider == "groq":
        return GroqLLM(settings.groq_api_key, settings.groq_model, settings.groq_base_url,
                       settings.groq_reasoning_effort, settings.groq_max_completion_tokens,
                       temperature=0.1 if settings.knowledge else 0.6)  # with cards it names a topic: the same question gets the same answer
    raise ValueError(f"unknown LLM_PROVIDER {settings.llm_provider!r}")
