from collections import deque
from dataclasses import dataclass

from app.voice.audio import BYTES_PER_SAMPLE, RECOGNITION_RATE, rms

FRAME_MS = 20
FRAME_BYTES = RECOGNITION_RATE * FRAME_MS // 1000 * BYTES_PER_SAMPLE
FRAMES_TO_START = 3  # loud frames in a row before it counts as speech, so a click is not a turn
PRE_ROLL_FRAMES = 10  # kept from before speech started, so the first syllable is not cut off
MIN_LOUD_FRAMES = 8  # fewer loud frames than this in a turn is noise, not speech
MAX_TURN_SECONDS = 30
PAUSE_FRAMES = 300 // FRAME_MS  # quiet this long is the first sign the person may be done


@dataclass(frozen=True)
class SpeechStarted:
    """The person began speaking."""


@dataclass(frozen=True)
class Pause:
    """The person went quiet and may be done: their speech so far. If they are done, the Turn that follows starts
    with exactly this audio; if they carry on, SpeechStarted follows instead."""

    pcm: bytes


@dataclass(frozen=True)
class Turn:
    """The person finished saying something: 16 kHz mono PCM of it."""

    pcm: bytes


@dataclass(frozen=True)
class Noise:
    """What sounded like speech was too short to be anything said."""


TurnEvent = SpeechStarted | Pause | Turn | Noise


class LoudnessTurnDetector:
    """Finds the person's turns in a stream of 16 kHz mono PCM by loudness: speech starts when the level stays above
    `threshold` for a few frames and ends after `end_of_speech_ms` of quiet. Simple and fine for a quiet room; a
    model-based voice detector can replace it behind the same `feed` method."""

    def __init__(self, threshold: int, end_of_speech_ms: int) -> None:
        self._threshold = threshold
        self._quiet_frames_to_end = max(1, end_of_speech_ms // FRAME_MS)
        self._max_frames = MAX_TURN_SECONDS * 1000 // FRAME_MS
        self._pending = bytearray()
        self._pre_roll: deque[bytes] = deque(maxlen=PRE_ROLL_FRAMES)
        self._loud_run = 0
        self._speaking = False
        self._turn = bytearray()
        self._turn_frames = 0
        self._loud_frames = 0
        self._quiet_run = 0
        self._paused = False

    def feed(self, pcm: bytes) -> list[TurnEvent]:
        self._pending += pcm
        events: list[TurnEvent] = []
        while len(self._pending) >= FRAME_BYTES:
            frame = bytes(self._pending[:FRAME_BYTES])
            del self._pending[:FRAME_BYTES]
            events.extend(self._frame(frame))
        return events

    def _frame(self, frame: bytes) -> list[TurnEvent]:
        loud = rms(frame) >= self._threshold
        return self._while_speaking(frame, loud) if self._speaking else self._while_waiting(frame, loud)

    def _while_waiting(self, frame: bytes, loud: bool) -> list[TurnEvent]:
        self._pre_roll.append(frame)
        self._loud_run = self._loud_run + 1 if loud else 0
        if self._loud_run < FRAMES_TO_START:
            return []
        self._speaking = True
        self._turn = bytearray(b"".join(self._pre_roll))
        self._turn_frames = len(self._pre_roll)
        self._loud_frames = self._loud_run
        self._quiet_run = 0
        self._paused = False
        self._pre_roll.clear()
        return [SpeechStarted()]

    def _while_speaking(self, frame: bytes, loud: bool) -> list[TurnEvent]:
        self._turn += frame
        self._turn_frames += 1
        if loud:
            self._loud_frames += 1
            resumed = self._paused
            self._quiet_run, self._paused = 0, False
            return [SpeechStarted()] if resumed else []
        self._quiet_run += 1
        if self._quiet_run >= self._quiet_frames_to_end or self._turn_frames >= self._max_frames:
            return [self._finish()]
        if self._quiet_run == PAUSE_FRAMES and self._loud_frames >= MIN_LOUD_FRAMES:
            self._paused = True
            return [Pause(bytes(self._turn))]
        return []

    def _finish(self) -> TurnEvent:
        self._speaking, self._loud_run = False, 0
        pcm, self._turn = bytes(self._turn), bytearray()
        return Turn(pcm) if self._loud_frames >= MIN_LOUD_FRAMES else Noise()
