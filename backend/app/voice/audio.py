import av
import numpy as np
from av.audio.resampler import AudioResampler

RECOGNITION_RATE = 16_000  # what turn detection and speech-to-text work on
CALL_RATE = 48_000  # what the outgoing WebRTC track is sent at
BYTES_PER_SAMPLE = 2


class MicDownsampler:
    """Turns received WebRTC audio frames (48 kHz, mono or stereo) into 16 kHz mono signed 16-bit PCM. Keeps the
    resampler's state between frames, so use one per track."""

    def __init__(self) -> None:
        self._resampler = AudioResampler(format="s16", layout="mono", rate=RECOGNITION_RATE)

    def convert(self, frame: av.AudioFrame) -> bytes:
        return b"".join(converted.to_ndarray().tobytes() for converted in self._resampler.resample(frame))


def resample(pcm: bytes, source_rate: int, target_rate: int = CALL_RATE) -> bytes:
    """Mono signed 16-bit PCM from one sample rate to another, by linear interpolation. Good enough for speech."""
    if source_rate == target_rate or not pcm:
        return pcm
    samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32)
    length = int(len(samples) * target_rate / source_rate)
    positions = np.linspace(0, len(samples) - 1, length)
    resampled = np.interp(positions, np.arange(len(samples)), samples)
    return bytes(np.clip(np.rint(resampled), -32768, 32767).astype("<i2").tobytes())


def rms(pcm: bytes) -> float:
    """Loudness of mono signed 16-bit PCM: the root mean square of its samples."""
    if not pcm:
        return 0.0
    samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32)
    return float(np.sqrt(np.mean(samples * samples)))
