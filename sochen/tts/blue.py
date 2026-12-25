"""BlueV3: דיבור עברי טבעי, רץ מקומית גם בלי כרטיס מסך."""

from __future__ import annotations

import contextlib
import io
import os
import threading
from pathlib import Path

import numpy as np

DRAFT = 5                 # צעדים למשפט שהלקוח מחכה לו. ברור באותה מידה, ומוכן מהר יותר בשליש
_HINT = {None: 0, "m": 1, "f": 2}
FEMALE = ("noa", "maya", "lily", "tamar", "shira", "yael", "emma", "sara")
MALE = ("adam", "daniel", "david", "jonathan", "ethan", "michael", "ariel")


@contextlib.contextmanager
def _calm(threads: int):
    """כשהקול חולק את המעבד עם מודל השפה: מעט חוטים, שישנים כשאין להם עבודה. הספרייה לא מאפשרת לבקש את זה, אז קובעים את זה סביב הטעינה."""
    import onnxruntime as ort
    if not threads:
        yield
        return
    calm: dict[int, object] = {}
    make, before = ort.InferenceSession, os.environ.get("ORT_NUM_THREADS")

    def session(path, sess_options=None, **kw):
        sess_options = sess_options or ort.SessionOptions()
        sess_options.intra_op_num_threads = threads
        if id(sess_options) in calm:                          # כמה מודלים חולקים אותן הגדרות, ופעם אחת מספיקה
            return make(path, sess_options=sess_options, **kw)
        calm[id(sess_options)] = sess_options
        sess_options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        return make(path, sess_options=sess_options, **kw)
    ort.InferenceSession, os.environ["ORT_NUM_THREADS"] = session, str(threads)
    try:
        yield
    finally:
        ort.InferenceSession = make
        if before is None:
            os.environ.pop("ORT_NUM_THREADS", None)
        else:
            os.environ["ORT_NUM_THREADS"] = before


class Blue:
    name = "blue3"

    def __init__(self, folder: Path, steps: int = 8, cfg: float = 4.0, gpu: bool = False, threads: int = 0):
        from blue_onnx import BlueTTS

        self.folder, self.steps, self.cfg = Path(folder), steps, cfg
        self._styles: dict[str, object] = {}
        self._lock = threading.Lock()
        self.name = f"blue3-{steps}-{cfg}"
        with _calm(threads), contextlib.redirect_stdout(io.StringIO()):          # הספרייה מדפיסה למסך בכל טעינה
            self._tts = BlueTTS(onnx_dir=str(self.folder / "onnx"), style_json=str(self._path(self.voices()[0])),
                                providers=["CUDAExecutionProvider", "CPUExecutionProvider"] if gpu else None)
        from renikud_onnx import G2P
        self._g2p = self._tts.tts.g2p
        with _calm(threads):
            self._g2p.renikud = G2P(self.reading(self.folder), niqqud="use")      # מילה שנכתבה עם ניקוד נקראת לפי הניקוד
        self.rate = self._tts.sample_rate
        self.quick = 0 if gpu else min(DRAFT, steps)

    @staticmethod
    def reading(folder: Path) -> Path | None:
        """המודל שיודע איך קוראים כל מילה. בהתקנות ישנות הוא יושב במקום אחר, בגרסה הכבדה."""
        places = (Path(folder) / "reading" / "model_int8.onnx", Path(folder) / "frontend" / "renikud" / "model.onnx")
        return next((p for p in places if p.exists()), None)

    def _path(self, voice: str) -> Path:
        return self.folder / "voices" / f"{voice}.json"

    def voices(self) -> list[str]:
        found = sorted(p.stem for p in (self.folder / "voices").glob("*.json"))
        if not found:
            raise FileNotFoundError(f"לא נמצאו קולות בתיקייה {self.folder}. מריצים שוב את ההתקנה.")
        return found

    def _style(self, voice: str):
        if voice not in self._styles:
            from blue_onnx import load_voice_style
            if not self._path(voice).exists():
                raise ValueError(f"אין קול בשם {voice}. הקולות הקיימים: {', '.join(self.voices())}")
            self._styles[voice] = load_voice_style([str(self._path(voice))])
        return self._styles[voice]

    def phonemes(self, text: str, voice: str, listener: str | None) -> str:
        with self._lock:                                         # רמזי המין נשמרים על האובייקט עצמו
            self._g2p.speaker = 1 if voice in MALE else 2
            self._g2p.target_speaker = _HINT[listener]
            return self._g2p.phonemize(text, lang="he")

    def draft(self, text: str, voice: str, listener: str | None, speed: float) -> np.ndarray:
        """משפט שהלקוח מחכה לו עכשיו."""
        return self.synthesize(text, voice, listener, speed, self.quick)

    def synthesize(self, text: str, voice: str, listener: str | None, speed: float, steps: int = 0) -> np.ndarray:
        audio, _ = self._tts.synthesize(self.phonemes(text, voice, listener), lang="he", style=self._style(voice), speed=speed,
                                        total_step=steps or self.steps, cfg_scale=self.cfg, text_is_phonemes=True, normalize_text=False)
        return audio
