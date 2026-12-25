"""Deterministic critic (#72): find a brand's banned words in a generated post.

No LLM: the same post and word list always give the same answer.

    violations = find_banned_words(text_post, ["cheap", "זול"])
    if violations:  # the post fails the check
        ...
"""

from collections.abc import Iterable, Iterator
from typing import Any, Literal

from pydantic import BaseModel


class Violation(BaseModel):
    word: str  # the banned word as the brand wrote it
    field: str  # where it was found, e.g. "body" or "slides[1].text"


class Issue(BaseModel):
    """One rule a draft broke (#73), worded so the Creator can fix it."""

    field: str
    code: Literal["too_short", "too_long", "missing_cta", "banned_word"]
    message: str


# (min, max) characters per field. "x[]" checks every item of list x, "x[].y" field y of every item.
LENGTH_RULES: dict[str, dict[str, tuple[int, int]]] = {
    "text": {"hook": (10, 200), "body": (40, 2200), "cta": (5, 200)},
    "carousel": {"hook": (10, 200), "slides[].text": (10, 400), "cta": (5, 200)},
    "image": {"image_prompt": (20, 1000), "caption": (20, 2200)},
    "reel": {"hook": (5, 200), "scenes[]": (10, 400), "caption": (20, 2200)},
}
CTA_REQUIRED = {"text", "carousel"}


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


def _rule_values(post: dict, rule: str) -> list[tuple[str, str]]:
    if rule.endswith("[]"):
        name = rule[:-2]
        return [(f"{name}[{i}]", str(v)) for i, v in enumerate(post.get(name) or [])]
    if "[]." in rule:
        name, sub = rule.split("[].")
        return [(f"{name}[{i}].{sub}", str(item.get(sub) or "")) for i, item in enumerate(post.get(name) or [])]
    return [(rule, str(post.get(rule) or ""))]


def check_rules(post: Any, post_type: str, banned_words: Iterable[str] = ()) -> list[Issue]:
    """Length, CTA and banned-word problems in a draft. Empty list = the draft passes."""
    if isinstance(post, BaseModel):
        post = post.model_dump()
    issues: list[Issue] = []
    missing_cta = post_type in CTA_REQUIRED and not str(post.get("cta") or "").strip()
    if missing_cta:
        issues.append(Issue(field="cta", code="missing_cta", message=f"A {post_type} post needs a call to action."))
    for rule, (low, high) in LENGTH_RULES.get(post_type, {}).items():
        for field, value in _rule_values(post, rule):
            length = len(value.strip())
            if field == "cta" and missing_cta:
                continue
            if length < low:
                issues.append(Issue(field=field, code="too_short", message=f"{field} is {length} characters; write at least {low}."))
            elif length > high:
                issues.append(Issue(field=field, code="too_long", message=f"{field} is {length} characters; keep it under {high}."))
    issues += [
        Issue(field=v.field, code="banned_word", message=f'Remove the banned word "{v.word}" from {v.field}.')
        for v in find_banned_words(post, banned_words)
    ]
    return issues
