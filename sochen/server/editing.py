"""עריכת קובצי העסקים מתוך הממשק. קובץ לא תקין לא נשמר, והגרסה הקודמת תמיד נשמרת לצידו."""

from __future__ import annotations

import io
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any

import yaml
from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq

from ..brain.business import BusinessError, load

_ID = re.compile(r"[a-z0-9][a-z0-9-]{1,39}")

_NEW = """\
name: {name}
category: סוג העסק, למשל מספרה או חברת מיזוג
area: העיר או האזור
goal: lead                      # book = לקבוע פגישה | lead = להשאיר פרטים | order = לסגור הזמנה

agent:
  name: נועה
  gender: נקבה
  voice: noa

about: שניים או שלושה משפטים על העסק. מה עושים, למי, ומה מיוחד.
pitch: מה שהסוכן יאמר, מילה במילה, כששואלים "אז מה אתם מציעים?"

products:
  - id: first
    name: שם השירות או המוצר
    price: 100
    per: חד פעמי
    fits: מי שזה מתאים לו

discovery:                      # שאלות שהסוכן שואל כדי להבין את הלקוח
  - מה גרם לך לפנות אלינו דווקא עכשיו?

policies:
  - כלל חשוב, למשל מדיניות ביטולים.

faq:
  - q: איפה אתם נמצאים?
    a: הכתובת שלכם.

compliance:
  recording: true
  keep_days: 730
"""


def _file(root: Path, bid: str) -> Path:
    if not _ID.fullmatch(bid):
        raise BusinessError("שם התיקייה של העסק: אותיות קטנות באנגלית, ספרות ומקפים בלבד.")
    return root / bid / "business.yaml"


def read(root: Path, bid: str) -> str:
    f = _file(root, bid)
    if not f.exists():
        raise BusinessError(f"אין עסק בשם '{bid}'.")
    return f.read_text(encoding="utf-8")


def save(root: Path, bid: str, text: str) -> None:
    f = _file(root, bid)
    if not f.exists():
        raise BusinessError(f"אין עסק בשם '{bid}'.")
    _check(bid, text, f)
    shutil.copy2(f, f.with_suffix(".yaml.bak"))
    tmp = f.with_suffix(".yaml.new")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(f)


def knowledge(root: Path, bid: str) -> str:
    """המידע החופשי שנכתב בטופס. קובצי md אחרים בתיקייה נקראים גם הם, אבל לא נערכים מכאן."""
    f = _file(root, bid).with_name("knowledge.md")
    return f.read_text(encoding="utf-8") if f.exists() else ""


def save_knowledge(root: Path, bid: str, text: str) -> None:
    f = _file(root, bid).with_name("knowledge.md")
    if text.strip():
        f.write_text(text.strip() + "\n", encoding="utf-8")
    else:
        f.unlink(missing_ok=True)


def values(root: Path, bid: str) -> dict:
    """תוכן הקובץ כנתונים, לטופס העריכה. ריק אם הקובץ שבור, ואז עורכים אותו כטקסט."""
    try:
        data = yaml.safe_load(read(root, bid))
    except yaml.YAMLError:
        return {}
    return _plain(data) if isinstance(data, dict) else {}


def _plain(x: Any) -> Any:
    if isinstance(x, dict):
        return {str(k): _plain(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_plain(v) for v in x]
    return x if x is None or isinstance(x, (str, int, float, bool)) else str(x)


def save_values(root: Path, bid: str, data: dict) -> None:
    """שומר את הטופס לתוך הקובץ הקיים. הערות, סדר השורות ושדות שהטופס לא מכיר נשארים במקומם."""
    y = YAML()
    y.preserve_quotes, y.width = True, 10_000
    y.indent(mapping=2, sequence=4, offset=2)
    doc = y.load(read(root, bid))
    out = io.StringIO()
    y.dump(_merge(doc, data), out)
    save(root, bid, out.getvalue())


def _merge(old: Any, new: Any) -> Any:
    if isinstance(old, CommentedMap) and isinstance(new, dict):
        for k in [k for k in old if str(k) not in new]:
            del old[k]
        names = {str(k): k for k in old}
        for k, v in new.items():
            old[names.get(k, k)] = _merge(old.get(names.get(k, k)), v)
        return old
    if isinstance(old, CommentedSeq) and isinstance(new, list):
        same = len(old) == len(new)
        left = list(old)
        for i, v in enumerate(new):
            match = old[i] if same else next((o for o in left if _alike(o, v)), None)
            if not same and match is not None:
                left.remove(match)
            v = _merge(match, v)
            if i < len(old):
                old[i] = v
            else:
                old.append(v)
        del old[len(new):]
        return old
    return old if old == new and type(old) is not bool else new


def _alike(old: Any, new: Any) -> bool:
    """אותו פריט אחרי עריכה: אותו מזהה, אותה שאלה או אותו שם."""
    if isinstance(old, dict) and isinstance(new, dict):
        return any(old.get(k) and old.get(k) == new.get(k) for k in ("id", "q", "name")) or old == new
    return old == new


def _check(bid: str, text: str, real: Path) -> None:
    """טוען את הטקסט מתיקייה זמנית. כך קובץ שבור אף פעם לא מגיע לתיקיית העסק."""
    with tempfile.TemporaryDirectory() as d:
        trial = Path(d) / bid / "business.yaml"
        trial.parent.mkdir()
        trial.write_text(text, encoding="utf-8")
        try:
            load(trial)
        except BusinessError as e:
            raise BusinessError(str(e).replace(str(trial), real.name)) from e
        except (ValueError, TypeError, KeyError, AttributeError) as e:
            raise BusinessError(f"יש בקובץ ערך לא מתאים: {e}") from e


def create(root: Path, bid: str, name: str, copy: str = "") -> str:
    f = _file(root, bid)
    if f.parent.exists():
        raise BusinessError(f"כבר יש עסק בשם '{bid}'.")
    if not name:
        raise BusinessError("צריך לתת לעסק שם.")
    text = re.sub(r"(?m)^name:.*$", lambda _: f"name: {_quote(name)}", read(root, copy), count=1) if copy else _NEW.replace("{name}", _quote(name))
    _check(bid, text, f)
    f.parent.mkdir(parents=True)
    f.write_text(text, encoding="utf-8")
    return bid


def _quote(text: str) -> str:
    """ערך בשורה אחת, במירכאות רק אם YAML צריך אותן."""
    return yaml.safe_dump(text, allow_unicode=True, width=10_000).split("\n")[0]


def add_faq(folder: Path, question: str, answer: str) -> None:
    """מוסיף שאלה ותשובה לקובץ, בלי לגעת בשאר השורות ובהערות."""
    f = folder / "business.yaml"
    lines = f.read_text(encoding="utf-8").rstrip("\n").split("\n")
    start = next((i for i, x in enumerate(lines) if re.match(r"faq:\s*(#.*)?$", x)), None)
    if start is None:
        lines += ["", "faq:"]
        start = len(lines) - 1
    end = next((i for i in range(start + 1, len(lines)) if re.match(r"[^\s#-]", lines[i])), len(lines))
    while end > start + 1 and (not lines[end - 1].strip() or lines[end - 1].startswith("#")):
        end -= 1
    pad = next((re.match(r"\s*", x).group(0) for x in lines[start + 1: end] if re.match(r"\s*- ", x)), "  ")
    lines[end:end] = [f"{pad}- q: {_quote(question)}", f"{pad}  a: {_quote(answer)}"]
    save(folder.parent, folder.name, "\n".join(lines) + "\n")
