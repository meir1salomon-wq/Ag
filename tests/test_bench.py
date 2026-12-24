import wave

import pytest

from sochen.bench import _errors, _words, speech
from sochen.stt import Heard


def test_hebrew_word_errors():
    assert _words('שָׁלוֹם, מד"א!') == ["שלום", "מדא"]
    assert _errors(["א", "ב"], ["ג", "ד", "ה"]) == 3
    assert _errors(["א", "ב"], []) == 2


@pytest.mark.parametrize("codec", ["original", "alaw", "ulaw"])
async def test_weighted_wer_and_phone_roundtrip(tmp_path, codec):
    class Model:
        device = "fake"

        async def warm(self):
            pass

        async def transcribe(self, audio):
            assert len(audio) == 16000
            return Heard("שלום")

    for i, text in enumerate(("שלום", "שלום לך דנה")):
        with wave.open(str(tmp_path / f"{i}.wav"), "wb") as f:
            f.setparams((1, 2, 16000, 0, "NONE", ""))
            f.writeframes(bytes(32000))
        (tmp_path / f"{i}.txt").write_text(text, encoding="utf-8")
    result = await speech(Model(), tmp_path, codec)
    assert result["wer_pct"] == 50 and result["utterances"] == 2 and "דנה" not in str(result)
    (tmp_path / "0.txt").unlink()
    with pytest.raises(ValueError):
        await speech(Model(), tmp_path, codec)
