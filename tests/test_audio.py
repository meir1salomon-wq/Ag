import numpy as np
import pytest

from sochen.audio.pcm import FRAME, RATE, Resampler, from_pcm, resample, to_pcm, trim
from sochen.audio.pitch import median_pitch, voice_gender
from sochen.audio.record import Recorder, compress


def tone(hz, rate, seconds=1.0):
    return 0.5 * np.sin(2 * np.pi * hz * np.arange(int(rate * seconds)) / rate).astype(np.float32)


def voice(hz, seconds=1.5):
    """קול סינתטי: צלילים עיליים שדועכים, בלי התדר היסודי, כמו בקו טלפון."""
    t = np.arange(int(RATE * seconds)) / RATE
    return sum(0.3 / k * np.sin(2 * np.pi * hz * k * t) for k in range(3, 12)).astype(np.float32)


@pytest.mark.parametrize("src,dst", [(8000, 16000), (44100, 8000), (48000, 16000), (44100, 16000), (16000, 8000), (16000, 44100)])
def test_resampler_keeps_the_sound_and_stays_fast(src, dst):
    r, out, worst = Resampler(src, dst), [], 0.0
    x = tone(700, src)
    step = src // 50
    for i in range(0, len(x), step):
        out.append(r(x[i: i + step]))
        worst = max(worst, (i + step) / src - sum(map(len, out)) / dst)
    y = np.concatenate(out)
    assert worst < 0.001 and abs(len(y) - dst) <= 2
    spectrum = np.abs(np.fft.rfft(y[dst // 10:] * np.hanning(len(y) - dst // 10)))
    peak = spectrum.argmax() * dst / (len(y) - dst // 10)
    assert abs(peak - 700) < 3 and 0.48 < np.abs(y[dst // 10:]).max() < 0.52


def test_downsampling_removes_what_would_fold_back():
    y = resample(tone(6500, 44100), 44100, 8000)
    assert np.abs(y[400:-400]).max() < 0.001              # בלי הקצוות, ששם הצליל מתחיל בבת אחת


def test_whole_recording_stays_aligned():
    x = np.zeros(16000, np.float32)
    x[8000] = 1.0
    assert abs(int(np.abs(resample(x, 16000, 44100)).argmax()) - 22050) <= 2
    assert len(resample(x, 16000, 8000)) == 8000


def test_pcm_round_trip():
    x = tone(300, RATE, 0.1)
    assert np.allclose(from_pcm(to_pcm(x)), x, atol=1e-3)
    assert len(from_pcm(b"\x01\x00\x02")) == 1


def test_trim():
    x = np.concatenate([np.zeros(8000, np.float32), tone(300, RATE, 0.5), np.zeros(8000, np.float32)])
    assert abs(len(trim(x, RATE)) - (8000 + 2 * 640)) < 20
    assert len(trim(np.zeros(100, np.float32), RATE)) == 0


@pytest.mark.parametrize("hz,expected", [(110, "m"), (130, "m"), (160, None), (205, "f"), (235, "f")])
def test_voice_gender_is_careful(hz, expected):
    found, _ = median_pitch(voice(hz))
    assert abs(found - hz) < 4 and voice_gender(voice(hz)) == expected


def test_voice_gender_needs_enough_voice():
    assert voice_gender(voice(110, 0.3)) is None
    assert voice_gender(np.random.default_rng(1).normal(0, 0.1, RATE).astype(np.float32)) is None


def test_recording_is_stereo_and_small(tmp_path):
    r = Recorder(tmp_path / "2026" / "call")
    x = tone(300, RATE, 3.0)
    for i in range(0, len(x) - FRAME, FRAME):
        r.write(x[i: i + FRAME], 0.2 * x[i: i + FRAME])
    wav = r.close()
    size = wav.stat().st_size
    out = compress(wav)
    assert out.exists() and (out.suffix == ".wav" or out.stat().st_size < size / 4)


def test_chunk_boundary_prefers_quiet_and_never_loses_samples():
    from sochen.voice.ear import Ear, TICK

    ear = Ear(lambda frame: 0.99)
    frames = np.arange(1, 61, dtype=np.float32)[:, None] * np.ones((1, 512), np.float32)
    frames[24] = 0
    for frame in frames:
        ear.push(frame)
    chunk, spoken = ear.take_chunk(30 * TICK)
    assert len(chunk) == 25 * 512 and spoken > 0.6
    np.testing.assert_array_equal(np.concatenate([chunk, ear.audio()]), frames.flatten())
