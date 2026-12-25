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


# --- check_rules (#73) ---
from app.ai.critic import check_rules  # noqa: E402


def test_check_rules_passes_a_good_text_post():
    assert check_rules({"hook": "x" * 10, "body": "y" * 40, "cta": "z" * 5}, "text") == []


def test_check_rules_flags_length_edges_and_missing_cta():
    issues = check_rules({"hook": "x" * 9, "body": "y" * 2201, "cta": " "}, "text")
    assert [(i.field, i.code) for i in issues] == [("cta", "missing_cta"), ("hook", "too_short"), ("body", "too_long")]


def test_check_rules_checks_every_carousel_slide_and_reel_scene():
    carousel = {"hook": "x" * 10, "slides": [{"headline": "a", "text": "y" * 10}, {"headline": "b", "text": "short"}], "cta": "Order now"}
    assert [i.field for i in check_rules(carousel, "carousel")] == ["slides[1].text"]
    reel = {"hook": "Watch", "scenes": ["tiny", "y" * 10], "caption": "c" * 20}
    assert [i.field for i in check_rules(reel, "reel")] == ["scenes[0]"]


def test_check_rules_does_not_need_a_cta_for_image_posts():
    assert check_rules({"image_prompt": "p" * 20, "caption": "c" * 20, "cta": ""}, "image") == []


def test_check_rules_reports_banned_words():
    issues = check_rules({"hook": "x" * 10, "body": "Cheap bread " * 4, "cta": "Order now"}, "text", ["cheap"])
    assert [i.code for i in issues] == ["banned_word"]
