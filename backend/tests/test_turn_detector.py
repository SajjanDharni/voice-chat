from app.voice.audio import resample, rms
from app.voice.turn_detector import LoudnessTurnDetector, Noise, Pause, SpeechStarted, Turn
from tests.audio_fixtures import silence, tone


def detector() -> LoudnessTurnDetector:
    return LoudnessTurnDetector(threshold=500, end_of_speech_ms=700)


def test_speech_then_quiet_is_one_turn_with_a_pause_first() -> None:
    events = detector().feed(silence(200) + tone(600) + silence(800))

    assert [type(event) for event in events] == [SpeechStarted, Pause, Turn]
    pause, turn = events[1], events[2]
    assert isinstance(pause, Pause) and isinstance(turn, Turn)
    assert turn.pcm.startswith(pause.pcm)
    assert len(turn.pcm) > len(tone(600))  # keeps the pre-roll before speech was recognised


def test_a_click_is_noise() -> None:
    events = detector().feed(tone(80) + silence(800))

    assert [type(event) for event in events] == [SpeechStarted, Noise]


def test_speaking_again_after_a_pause_continues_the_same_turn() -> None:
    events = detector().feed(tone(600) + silence(400) + tone(400) + silence(800))

    assert [type(event) for event in events] == [SpeechStarted, Pause, SpeechStarted, Pause, Turn]


def test_frames_can_arrive_in_any_size() -> None:
    audio = tone(600) + silence(800)
    split = detector()
    events = [event for start in range(0, len(audio), 333) for event in split.feed(audio[start : start + 333])]

    assert [type(event) for event in events] == [SpeechStarted, Pause, Turn]


def test_resample_and_rms() -> None:
    assert len(resample(tone(100, rate=24_000), 24_000, 48_000)) == 2 * len(tone(100, rate=24_000))
    assert rms(silence(20)) == 0.0
    assert rms(tone(20)) > 500
