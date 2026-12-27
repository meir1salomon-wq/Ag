"""מלמד את sochen/brain/scene.py להבדיל בין שיחה על החיים לשיחה על העסק, מהשיחות הכתובות.

python scripts/train_scene.py <תיקיית מודל המשמעות>
"""

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sochen.brain.meaning import Meaning  # noqa: E402
from sochen.brain.scene import point  # noqa: E402

LIFE, WORK = ("life", "easyd", "easye", "simple2"), ("biz", "sell", "easya", "easyb", "easyc", "simple1")


def turns():
    talk = 0
    for file in sorted((ROOT / "training" / "talks").glob("*.txt")):
        if not file.name.startswith(LIFE + WORK):
            continue
        for block in file.read_text(encoding="utf-8").split("\n\n"):
            talk, before = talk + 1, ""
            for line in block.strip().splitlines():
                if line.startswith("א:"):
                    yield line[2:].strip(), before, file.name.startswith(LIFE), talk
                elif line.startswith("ד:"):
                    before = line[2:].strip()


def fit(x, y, ridge):
    """רגרסיה לוגיסטית בשיטת ניוטון, ששתי הקבוצות שוקלות בה אותו דבר."""
    x = np.hstack([x, np.ones((len(x), 1))]).astype(np.float64)
    weigh, w = np.where(y, 0.5 / y.mean(), 0.5 / (1 - y.mean())), np.zeros(x.shape[1])
    keep = np.full(x.shape[1], ridge)
    keep[-1] = 1e-6
    for _ in range(8):
        p = 1 / (1 + np.exp(-(x @ w)))
        w -= np.linalg.solve((x * (weigh * p * (1 - p))[:, None]).T @ x + np.diag(keep), x.T @ (weigh * (p - y)) + keep * w)
    return w


if __name__ == "__main__":
    said, before, life, talk = map(list, zip(*turns()))
    meaning = Meaning(Path(sys.argv[1]), 4)
    a, b = meaning(said), {t: v for t, v in zip(set(before) - {""}, meaning(list(set(before) - {""})))}
    x, y, talk = np.array([point(v, b.get(t)) for v, t in zip(a, before)]), np.array(life), np.array(talk)
    fold, best = np.random.default_rng(0).integers(0, 5, talk.max() + 1)[talk], (0, 0)
    for ridge in (0.3, 1, 3, 10):
        guess = np.zeros(len(y))
        for i in range(5):
            w = fit(x[fold != i], y[fold != i], ridge)
            guess[fold == i] = x[fold == i] @ w[:-1] + w[-1]
        right = (((guess > 0) == y)[y].mean() + ((guess > 0) == y)[~y].mean()) / 2
        print(f"{ridge}: {right:.3f}, {np.percentile(guess, [10, 50, 90]).round(1)}", flush=True)
        best = max(best, (right, ridge))
    w = fit(x, y, best[1])
    np.savez_compressed(ROOT / "sochen" / "brain" / "scene.npz", weights=w[:-1].astype(np.float32), bias=np.float32(w[-1]))
