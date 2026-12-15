"""Deterministic critic (#72): find a brand's banned words in a generated post.

No LLM: the same post and word list always give the same answer.

    violations = find_banned_words(text_post, ["cheap", "זול"])
    if violations:  # the post fails the check
        ...
"""

from collections.abc import Iterable, Iterator
from typing import Any

from pydantic import BaseModel


class Violation(BaseModel):
    word: str  # the banned word as the brand wrote it
    field: str  # where it was found, e.g. "body" or "slides[1].text"


def _text_fields(value: Any, path: str = "") -> Iterator[tuple[str, str]]:
    """Every string inside the post, with its path. Works on dicts, lists and Pydantic models."""
    if isinstance(value, BaseModel):
        value = value.model_dump()
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from _text_fields(item, f"{path}.{key}" if path else str(key))
    elif isinstance(value, (list, tuple)):
        for i, item in enumerate(value):
            yield from _text_fields(item, f"{path}[{i}]")


def find_banned_words(post: Any, banned_words: Iterable[str]) -> list[Violation]:
    """Each banned word found in any text field of the post, case-insensitive.

    shortcut: plain substring match, so "cheap" also flags "cheaper" and Hebrew
    words with prefixes/suffixes ("הזול", "מבצעים"). Stricter is safer for brand
    rules; switch to word boundaries if owners complain about false alarms.
    """
    words = [w.strip() for w in banned_words if w.strip()]
    violations = []
    for field, text in _text_fields(post):
        folded = text.casefold()
        for word in words:
            if word.casefold() in folded:
                violations.append(Violation(word=word, field=field))
    return violations
