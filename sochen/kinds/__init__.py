"""סוגי עסקים מוכנים: מה לקוחות שואלים במספרה, ומה צריך לדעת כדי לענות להם.

כל קובץ yaml כאן הוא סוג אחד. רק מה שתחת ``start`` נכנס לעסק החדש, וזה מה שנכון לכל עסק כזה: מה לברר עם הלקוח, ואיך קוראים לתור.
כל השאר הוא שאלות לבעל העסק ודוגמאות לתשובה (server/interview.py). הסוכן אומר רק מה שבעל העסק ענה.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cache
from importlib import resources
from typing import Any

import yaml


@dataclass(frozen=True)
class Kind:
    id: str
    label: str
    start: dict[str, Any]                                    # נכנס לקובץ העסק כמו שהוא
    pitch: str = ""                                          # מכאן והלאה: דוגמאות בלבד
    area: str = ""
    address: str = ""
    travel: bool = False                                     # הם מגיעים ללקוח, או עובדים מרחוק. אין לאן לבוא
    shipping: str = ""                                       # שולחים הביתה: דוגמה לתשובה "לאן, ותוך כמה זמן"
    hours: dict[str, str] = field(default_factory=dict)      # שעות מקובלות, כשהן לא תשע עד חמש. מסעדה פתוחה בערב
    capacity: dict[str, Any] = field(default_factory=dict)
    services: list[dict] = field(default_factory=list)
    asks: list[dict] = field(default_factory=list)           # q, eg, about, says, written, tells, more: כמו ב-playbooks/topics.yaml, ורק לענף הזה
    needs: list[dict] = field(default_factory=list)
    does: str = ""                                           # איך לקוחות קוראים למה שבאים בשבילו לענף הזה: "להסתפר", "צוואה". מי שאמר אחת מאלה כבר סיפר מה הוא צריך
    arguments: dict[str, str] = field(default_factory=dict)
    leaving: dict[str, str] = field(default_factory=dict)    # הטבות לדוגמה למי שרוצה לעזוב
    problems: list[dict] = field(default_factory=list)       # תקלות שאפשר לפתור בטלפון, עם הצעדים
    topics: list[str] = field(default_factory=list)          # אילו שאלות מתוך topics.yaml נפוצות כאן, לפי הסדר
    examples: dict[str, str] = field(default_factory=dict)   # תשובה לדוגמה לשאלה כזאת, כשהדוגמה הכללית לא מתאימה לענף


@cache
def kinds() -> dict[str, Kind]:
    """כל הסוגים, לפי הא"ב, ו"משהו אחר" בסוף."""
    found = [Kind(id=f.name[:-5], **yaml.safe_load(f.read_text(encoding="utf-8"))) for f in resources.files(__package__).iterdir() if f.name.endswith(".yaml")]
    return {k.id: k for k in sorted(found, key=lambda k: (k.id == "other", k.label))}


def kind(key: str) -> Kind:
    return kinds().get(key) or kinds()["other"]


def trade(key: str) -> str:
    """המילים של הענף: עוגה אצל קונדיטור, ונזילה אצל אינסטלטור. ריק כשהסוג לא ידוע."""
    if not (k := kinds().get(key)):
        return ""
    return " ".join([k.label, *(f"{x['name']} {' '.join(x.get('match', ()))}" for x in k.services), *(" ".join(x["match"]) for x in k.needs)])
