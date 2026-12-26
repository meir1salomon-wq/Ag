"""לומד מהמאגר של דניאל איך לבחור תשובה, ומודד על תשובות שלא ראה. צריך: pip install lightgbm

    python scripts/train_pick.py <replies.npz> <תיקיית מודל המשמעות> <משפטים סתם.txt>

"משפטים סתם" הוא קובץ של משפטים שלא קשורים לשום תשובה, אחד בשורה. בלעדיו הוא לא לומד מתי לשתוק,
ועל "השעון על הקיר נעצר" הוא עונה בביטחון משהו שלא קשור.
"""

import multiprocessing
import os
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lightgbm as lgb

from sochen.brain import meaning
from sochen.brain.pick import NAMES, TREES, Trees

DANIEL = Path(__file__).resolve().parents[1] / "businesses" / "daniel"
# כמה מהמשפטים שאין להם תשובה יעברו בכל זאת, בכל אחד מהציונים שהמוח משתמש בהם
SCALE = ((0.30, 0.9), (0.44, 0.45), (0.50, 0.30), (0.54, 0.22), (0.62, 0.11), (0.66, 0.08), (0.74, 0.04), (0.80, 0.02), (0.88, 0.005))


def _call(case):
    return _one(case)                                        # מה שכל תהליך עושה, אחרי שהוא קיבל את כל המאגר


def main(saved: Path) -> None:
    random.seed(1)
    bank = meaning.Replies(meaning.read(DANIEL / "replies.txt"), meaning.Meaning(Path(sys.argv[2]), 1), saved, meaning.read(DANIEL / "core.txt"))
    odd = [x for x in Path(sys.argv[3]).read_text(encoding="utf-8").split("\n") if x.strip()]
    kept = Path(sys.argv[3]).with_suffix(".npz")              # החישוב נשמר ליד הקובץ, לפעם הבאה
    known: dict[str, np.ndarray] = dict(zip(*np.load(kept).values())) if kept.exists() else {}

    def raw(new: list[str]) -> None:
        if new := [x for x in dict.fromkeys(new) if x not in known]:
            with ThreadPoolExecutor(4) as pool:
                known.update(zip(new, pool.map(lambda x: bank.meaning([x])[0], new)))

    raw(odd)
    p, blocks = bank.picker, [*bank.replies, *bank.core]
    odd = [x for x in odd if (p.points @ bank._center(known[x][None])[0]).max() < 0.8]      # "אני עייף" דווקא יש לו תשובה
    texts = [a for r in blocks for a in r.asks]
    use = [j for j, t in enumerate(texts) if p.size[g := p.group[j]] >= 4 and not blocks[g].after and (not blocks[g].about or blocks[g].about.search(t))]
    fold = np.random.default_rng(1).integers(0, 3, p.n)
    middle = p.total / np.linalg.norm(p.total, axis=1, keepdims=True)
    # שתי תשובות כמעט על אותו דבר: "מי החברה שלך" ו"מי עומד מאחוריך". כל אחת מהן נכונה, ולא נלמד שהשנייה היא טעות
    twin = (middle @ middle.T >= 0.6) | (p.says @ p.says.T >= 0.55) | np.eye(p.n, dtype=bool)

    def spoken(t: str) -> str:
        return f"{t}{'?' if meaning._waits(t) else '.'}"

    def case(j: int, foreign: list[str]) -> tuple[int, str, frozenset]:
        """משפט כמו בטלפון: לפעמים לבד, ולפעמים עם עוד משהו לפניו או אחריו. ``j`` שלילי: אין בו שום דבר שיש לו תשובה."""
        mine, how = texts[j] if j >= 0 else random.choice(foreign), random.random()
        before, after = (random.choice(foreign).rstrip(".!? ") for _ in "ab")
        if how < 0.45:
            return j, mine, frozenset()
        return j, f"{before}. {spoken(mine)}" if how < 0.75 else f"{spoken(mine)} {after}." if how < 0.9 else f"{before}. {spoken(mine)} {after}.", frozenset((before, after))

    def rows(cases, gone):
        global _one
        def _one(c):
            j, text, noise = c
            may = np.array([not r.after and (not r.about or bool(r.about.search(text))) for r in blocks])
            said = np.array([bool(r.about and not r.about.pattern.startswith("^(?!") and r.about.search(text)) for r in blocks], float)
            right = twin[p.group[j]] if j >= 0 and not gone else np.zeros(p.n, bool)
            if j >= 0 and gone:
                may &= ~twin[p.group[j]]
            out = []
            for t, share, waits in meaning.pieces(text):
                some, f = p.features(t, bank._center(known[t][None])[0], may, said, j if j >= 0 else -1, share, waits)
                out.append((f, right[some] & (t.rstrip(".!? ") not in noise), some))
            return np.vstack([a for a, _, _ in out]), np.concatenate([b for _, b, _ in out])
        with multiprocessing.get_context("fork").Pool(4) as pool:
            got = pool.map(_call, cases, chunksize=40)
        return np.vstack([a for a, _ in got]), np.concatenate([b for _, b in got]).astype(float), np.cumsum([0, *(len(b) for _, b in got)])

    def learn(sets, rounds=300):
        return lgb.train({"objective": "binary", "learning_rate": 0.05, "num_leaves": 24, "min_data_in_leaf": 60, "feature_fraction": 0.8, "bagging_fraction": 0.8, "bagging_freq": 1, "verbose": -1, "num_threads": 4, "seed": 1},
                         lgb.Dataset(np.vstack([x[0] for x in sets]), np.concatenate([x[1] for x in sets])), rounds)

    def top(score, n):
        return np.array([score[a:b].argmax() + a if b > a else -1 for a, b in zip(n, n[1:])])

    t = time.time()
    out, inside = odd[::3], [x for k, x in enumerate(odd) if k % 3]
    test = [case(j, out) for j in random.sample([j for j in use if fold[p.group[j]] == 0], 900)]
    alien = [case(-1, out) for _ in range(400)]
    train = [case(j, inside) for j in random.sample([j for j in use if fold[p.group[j]]], 2600)]
    strange = [case(-1, inside) for _ in range(700)]
    more = [case(j, inside) for j in random.sample([j for j in use if fold[p.group[j]] == 0], 1400)]
    raw([x for _, text, _ in (*test, *alien, *train, *strange, *more) for x, *_ in meaning.pieces(text)])
    np.savez(kept, texts=np.array(list(known)), vectors=np.array(list(known.values())))
    print("וקטורים", round(time.time() - t))
    learned = [rows(train, False), rows(train, True), rows(strange, True)]
    model = learn(learned)
    a, b, c = rows(test, False), rows(test, True), rows(alien, True)
    single = np.array([len(meaning.pieces(x[1])) == 1 for x in test])
    for name, score in (("הכי דומה", lambda x: x[:, 0]), ("עצים", lambda x: model.predict(x, raw_score=True))):
        sa, sb, sc = score(a[0]), score(b[0]), score(c[0])
        first, wrong, strangers = top(sa, a[2]), sb[top(sb, b[2])], sc[top(sc, c[2])]
        right = a[1][first] > 0
        print(name, f"ראשונה נכונה {right.mean():.3f} (לבד {right[single].mean():.3f}, בתוך דיבור {right[~single].mean():.3f})",
              *(f"| {f:.0%} שגויות: {np.mean((sa[first] >= (q := np.quantile(wrong, 1 - f))) & right):.3f}, זרים {np.mean(strangers >= q):.3f}" for f in (0.05, 0.1, 0.2, 0.3)))
    xa = a[0]
    like = np.array([s for s, _ in SCALE])
    chance = np.maximum.accumulate([np.quantile(wrong, 1 - f) for _, f in SCALE]) + np.arange(len(SCALE)) * 1e-6
    full = learn([*learned, rows(more, False), rows(more, True), a, b, c], 340)
    parts = [t_["tree_structure"] for t_ in full.dump_model()["tree_info"]]
    size = 24
    part, cut, left, right, value = (np.zeros((len(parts), size), d) for d in (np.int16, np.float32, np.int16, np.int16, np.float32))
    for i, tree in enumerate(parts):
        stack = [tree]
        while stack:
            x = stack.pop()
            if "leaf_value" in x:
                value[i, x.get("leaf_index", 0)] = x["leaf_value"]
                continue
            k = x["split_index"]
            part[i, k], cut[i, k] = x["split_feature"], x["threshold"]
            left[i, k], right[i, k] = (c["split_index"] if "split_index" in c else ~c.get("leaf_index", 0) for c in (x["left_child"], x["right_child"]))
            stack += [x["left_child"], x["right_child"]]
    np.savez_compressed(TREES, part=part, cut=cut, left=left, right=right, value=value, chance=chance.astype(np.float32), like=like.astype(np.float32))
    mine = Trees()
    raw = mine.value[mine.all, 0].sum()
    print("גודל", TREES.stat().st_size, "| ההפרש מהמקור:", float(np.abs(mine(xa[:300]) - np.interp(full.predict(xa[:300], raw_score=True), chance, like)).max()), "| זמן", round(time.time() - t))
    print(sorted(zip(full.feature_importance("gain").astype(int).tolist(), NAMES))[::-1])


if __name__ == "__main__":
    main(Path(sys.argv[1]))
