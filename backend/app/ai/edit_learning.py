"""Learn from user edits (#109): words a user keeps deleting from AI drafts are banned-word candidates.

Pure function; the owner sees the suggestions and saves them through the brand profile, so nothing
is banned without their confirmation.
"""

import re
from collections import Counter
from collections.abc import Iterable
from typing import Any

from app.ai.critic import _text_fields

MIN_WORD_LENGTH = 3
MAX_SUGGESTIONS = 10
_WORD = re.compile(r"\w+", re.UNICODE)


def _words(post: Any) -> Counter[str]:
    return Counter(
        word.casefold()
        for _, text in _text_fields(post)
        for word in _WORD.findall(text)
        if len(word) >= MIN_WORD_LENGTH and not word.isdigit()
    )


def suggest_banned_words(before: Any, after: Any, already_banned: Iterable[str] = ()) -> list[str]:
    """Words the user removed (before -> after), most removed first, minus ones already banned.

    shortcut: no stopword list, so a rewrite that drops "the" suggests it; owners just skip those.
    """
    removed = _words(before) - _words(after)
    banned = {w.strip().casefold() for w in already_banned}
    ranked = sorted(removed.items(), key=lambda item: (-item[1], item[0]))
    return [word for word, _ in ranked if word not in banned][:MAX_SUGGESTIONS]
