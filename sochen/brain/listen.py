"""מה לקוח של העסק הזה צפוי לומר. מזה יודעים לתקן מילה שהתמלול שמע לא נכון (hebrew/mend.py)."""

from __future__ import annotations

import re
import threading
from collections.abc import Iterator
from functools import cache
from importlib import resources
from typing import Any

import yaml

from ..hebrew.mend import Mender
from .business import Business
from .playbook import _load


def _texts(x: Any) -> Iterator[str]:
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from _texts(v)
    elif isinstance(x, list):
        for v in x:
            yield from _texts(v)


@cache
def _everyone() -> tuple[tuple[str, float], ...]:
    """מה שלקוחות אומרים בכל עסק. ביטוי רגולרי הוא לא משפט, אבל המילים שבו הן מילים שאנחנו מחכים להן."""
    out = [(x, 3.0) for v in _load("said").values() for x in v.splitlines() if x.strip()]
    kinds = [yaml.safe_load(f.read_text(encoding="utf-8")) for f in resources.files("sochen.kinds").iterdir() if f.name.endswith(".yaml")]
    for x in _texts([*kinds, *(_load(n) for n in ("topics", "objections", "examples"))]):
        if re.search(r"[|\\]|\(\?", x):
            out += [(w, 0.3) for w in re.findall(r"[א-ת]{3,}", x)]
        else:
            out.append((x, 1.0))
    return tuple(out)


def _own(b: Business) -> Iterator[tuple[str, float]]:
    for p in b.products:
        yield p.name, 6.0
        yield from ((x, 3.0) for x in (p.details, p.benefit, *p.match) if x)
    for question, answer in b.faq:
        yield question, 6.0
        yield answer, 2.0
    for p in b.problems:
        yield from ((x, 3.0) for x in (p.name, *p.match))
    yield from ((x, 3.0) for x in (b.name, b.category, *b.policies, *b.discovery) if x)


_ready: dict[str, tuple[tuple, Mender]] = {}
_lock = threading.Lock()


def mender(b: Business) -> Mender:
    """נבנה פעם אחת לעסק, ומחדש כשהמידע שלו משתנה."""
    own = tuple(_own(b))
    with _lock:
        if b.id not in _ready or _ready[b.id][0] != own:
            _ready[b.id] = own, Mender([*_everyone(), *own])
        return _ready[b.id][1]
