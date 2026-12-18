import numpy as np

RATE = 16_000


def tone(ms: int, amplitude: int = 6_000, rate: int = RATE) -> bytes:
    """A 220 Hz tone: loud enough to count as speech."""
    samples = np.arange(rate * ms // 1000)
    wave = amplitude * np.sin(2 * np.pi * 220 * samples / rate)
    return bytes(wave.astype("<i2").tobytes())


def silence(ms: int, rate: int = RATE) -> bytes:
    return bytes(2 * (rate * ms // 1000))
