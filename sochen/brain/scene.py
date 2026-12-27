"""על מה מדברים עכשיו: על החיים, או על העסק ועל המוצר.

"הבת שלי בכתה אתמול" ו"כמה זה עולה" צריכים שני סוגים של תשובה. מה שמכריע הוא המשמעות של מה שנאמר ושל המשפט שלפניו,
ולא רשימת מילים. המשקלים נלמדו מהשיחות שבתיקייה training/talks (scripts/train_scene.py), והחישוב הוא מכפלה אחת.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

BEFORE = 0.6             # כמה שוקל המשפט הקודם שלנו לעומת מה שהוא אמר עכשיו


def point(said: np.ndarray, before: np.ndarray | None) -> np.ndarray:
    return np.concatenate([said, BEFORE * (before if before is not None else np.zeros_like(said))])


class Scene:
    def __init__(self, file: Path = Path(__file__).with_name("scene.npz")):
        with np.load(file, allow_pickle=False) as z:
            self.weights, self.bias = z["weights"], float(z["bias"])

    def __call__(self, said: np.ndarray, before: np.ndarray | None = None) -> float:
        """גבוה: החיים. נמוך: העסק."""
        return float(point(said, before) @ self.weights) + self.bias
