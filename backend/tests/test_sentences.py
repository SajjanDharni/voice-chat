import pytest

from app.speech.sentences import SentenceSplitter
from app.speech.tts import is_speakable


def test_sentences_come_out_as_soon_as_they_end() -> None:
    splitter = SentenceSplitter()

    assert splitter.feed("Your appointment is on Tuesday") == []
    assert splitter.feed(" at two. I'll text you a remin") == ["Your appointment is on Tuesday at two."]
    assert splitter.feed("der! Anything else?") == ["I'll text you a reminder!"]
    assert splitter.flush() == ["Anything else?"]


def test_short_sentences_join_the_next_one() -> None:
    splitter = SentenceSplitter()

    assert splitter.feed("Hi. Sure, I can help with that. ") == ["Hi. Sure, I can help with that."]


def test_flush_on_empty_is_nothing() -> None:
    assert SentenceSplitter().flush() == []


@pytest.mark.parametrize(
    ("text", "expected"), [("Hello.", True), ("...", False), ("[pause]", False), ("<laugh> ok", True)]
)
def test_has_words(text: str, expected: bool) -> None:
    assert is_speakable(text) is expected
