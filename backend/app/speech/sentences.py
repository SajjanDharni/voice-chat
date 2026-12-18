import re

# A sentence ends at . ! or ? (optionally followed by closing quotes or brackets) and then whitespace.
SENTENCE_END = re.compile(r"(?<=[.!?])[\"')\]]*\s+")
# Very short pieces ("Hi.") are held back and joined to the next sentence, so speech does not sound choppy.
MIN_SENTENCE_CHARACTERS = 12


class SentenceSplitter:
    """Turns streamed text into whole sentences as soon as each one is complete, so speech can start on the first
    sentence while the rest of the reply is still being written."""

    def __init__(self) -> None:
        self._buffer = ""

    def feed(self, text: str) -> list[str]:
        self._buffer += text
        sentences: list[str] = []
        start = 0
        for match in SENTENCE_END.finditer(self._buffer):
            candidate = self._buffer[start : match.end()].strip()
            if len(candidate) >= MIN_SENTENCE_CHARACTERS:
                sentences.append(candidate)
                start = match.end()
        self._buffer = self._buffer[start:]
        return sentences

    def flush(self) -> list[str]:
        rest, self._buffer = self._buffer.strip(), ""
        return [rest] if rest else []
