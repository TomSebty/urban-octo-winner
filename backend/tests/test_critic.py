"""Tests for the deterministic banned-words critic (#72)."""

from app.ai.critic import Violation, find_banned_words
from app.schemas.text_post import TextPostOutput

POST = TextPostOutput(
    hook="New bread this week!",
    body="Fresh sourdough, baked every morning.",
    cta="Come say hi",
)


def test_clean_post_passes():
    assert find_banned_words(POST, ["cheap", "sale"]) == []


def test_banned_word_fails_and_names_the_field():
    post = POST.model_copy(update={"body": "Our CHEAP bread is the best."})
    assert find_banned_words(post, ["cheap"]) == [Violation(word="cheap", field="body")]


def test_hebrew_word_and_prefix_are_found():
    post = {"hook": "המחיר הזול בעיר", "body": "בלי מבצעים", "cta": "בואו"}
    found = find_banned_words(post, ["זול", "מבצע"])
    assert [(v.word, v.field) for v in found] == [("זול", "hook"), ("מבצע", "body")]


def test_nested_json_is_flattened():
    carousel = {"slides": [{"text": "ok"}, {"text": "huge SALE today"}], "likes": 12}
    assert find_banned_words(carousel, ["sale"]) == [Violation(word="sale", field="slides[1].text")]


def test_blank_banned_words_are_ignored():
    assert find_banned_words(POST, ["", "   "]) == []
