"""A second decode must be able to recover from a high-confidence repetition loop."""

from types import SimpleNamespace

import numpy as np
import pytest

from sochen.stt import Heard, Whisper


@pytest.mark.parametrize("retry,expected", [
    ("25 שקל 25 שקל", "25 שקל 25 שקל"),
    ("25 שקל 25 שקל 25 שקל", ""),
])
def test_high_scoring_loop_does_not_mask_a_clean_retry(retry, expected):
    attempts = iter([Heard("25 שקל 25 שקל 25 שקל", logprob=-0.01), Heard(retry, logprob=-0.25)])
    decoder = SimpleNamespace(
        _tok=None, _m=SimpleNamespace(get_prompt=lambda *args, **kwargs: []),
        short=True, size=(4.0, 1.5), _read=lambda *args: None, _write=lambda *args: next(attempts),
    )
    result = Whisper._one(decoder, np.zeros(16000, dtype=np.float32), "", gone=None)
    assert result.text == expected
    assert result.logprob == (-0.25 if expected else -9.0)
