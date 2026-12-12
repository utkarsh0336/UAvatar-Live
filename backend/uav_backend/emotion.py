"""Per-reply emotion tag.

The LLM starts each reply with one tag such as ``[[EMO:happy]]``. The tag is stripped before
captions and TTS; the label goes to the client (metrics) and to the avatar renderer, which may
turn it into a facial-expression prompt. A reply without a valid tag counts as ``neutral``.
"""
from __future__ import annotations

EMOTIONS = ("neutral", "happy", "sad", "surprised", "excited", "angry")
TAG_OPEN, TAG_CLOSE = "[[EMO:", "]]"
_MAX_TAG = len(TAG_OPEN) + max(len(e) for e in EMOTIONS) + len(TAG_CLOSE) + 2

EMOTION_RULES = (
    "Start every reply with exactly one emotion tag that fits the visitor's words and the conversation, "
    f"written as {TAG_OPEN}label{TAG_CLOSE} with label one of: {', '.join(EMOTIONS)}. "
    "Use happy for friendly or pleased moments, excited for good news or enthusiasm, surprised for "
    "something unexpected, sad for sympathy with a problem or bad news, angry only to share mild "
    "frustration about something unfair that happened to the visitor (never at the visitor), and "
    "neutral otherwise. The tag is not spoken; write the reply right after it."
)


class EmotionTagParser:
    """Streaming parser: holds back only while the text could still be a tag."""

    def __init__(self) -> None:
        self.buf = ""
        self.emotion: str | None = None  # set once decided

    @property
    def decided(self) -> bool:
        return self.emotion is not None

    def feed(self, delta: str) -> str:
        """Returns text that is safe to pass on (tag removed)."""
        if self.decided:
            return delta
        self.buf += delta
        s = self.buf.lstrip()
        if s.startswith(TAG_OPEN):
            end = s.find(TAG_CLOSE, len(TAG_OPEN))
            if end == -1:
                if len(s) <= _MAX_TAG:
                    return ""  # still inside the tag
                return self._decide("neutral", s)
            label = s[len(TAG_OPEN):end].strip().lower()
            rest = s[end + len(TAG_CLOSE):].lstrip()
            return self._decide(label if label in EMOTIONS else "neutral", rest)
        if TAG_OPEN.startswith(s):
            return ""  # could be the start of a tag ("", "[", "[[", "[[E" ...)
        return self._decide("neutral", s)

    def flush(self) -> str:
        """End of stream: whatever is held back is plain text."""
        if self.decided:
            return ""
        s = self.buf.lstrip()
        if s.startswith(TAG_OPEN) and TAG_CLOSE in s:
            return self.feed("")
        return self._decide("neutral", s)

    def _decide(self, emotion: str, text: str) -> str:
        self.emotion = emotion
        self.buf = ""
        return text
