"""רעיונות שהמודל מקבל באוזן ברגע הנכון.

מודל קטן יודע לדבר, ולא תמיד יודע מה כדאי לומר. הוראות ארוכות מבלבלות אותו, ורעיון אחד ליד מה שנאמר עכשיו עוזר לו מאוד.
הרעיונות כתובים בקובץ hints.yaml של העסק, והמודל מנסח אותם במילים שלו.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from ..hebrew.patterns import rx


@dataclass
class Trade:
    """סוג עסק: מתי הטלפון שלו כואב, ומה שואלים לקוח שלו."""
    name: str
    match: re.Pattern
    life: str
    asks: str


@dataclass
class Moment:
    match: re.Pattern
    ideas: list[str]
    outside: bool = False          # רק מחוץ למשחק תפקידים: "כמה זה עולה" בתוכו שואל על הפיצה


class Ideas:
    def __init__(self, trades: list[Trade], moments: list[Moment], topics: list[Moment]):
        self.trades, self.moments, self.topics = trades, moments, topics

    @classmethod
    def load(cls, file: Path) -> Ideas:
        raw = (yaml.safe_load(file.read_text(encoding="utf-8")) if file.exists() else None) or {}

        def moments(key: str) -> list[Moment]:
            return [Moment(rx(m["match"], re.I), [str(i) for i in m["idea"]], m.get("when") == "self") for m in raw.get(key) or []]
        return cls([Trade(t["name"], rx(t["match"], re.I), t["life"], t["asks"]) for t in raw.get("trades") or []], moments("moments"), moments("topics"))

    def trade(self, text: str) -> Trade | None:
        """העסק שהוזכר. כשהוזכרו כמה, הביטוי הארוך הוא המדויק: "מרפאת שיניים" ולא "מרפאה"."""
        found = [(len(m[0]), -m.start(), i) for i, t in enumerate(self.trades) if (m := t.match.search(text))]
        return self.trades[max(found)[2]] if found else None

    def find(self, text: str, acting: bool, used: dict[str, int]) -> str:
        """הרעיון שהכי מתאים למה שנאמר. ``used`` זוכר מה כבר עלה, כדי שבדיחה לא תחזור פעמיים."""
        for m in [*self.moments, *self.topics]:
            if m.outside and acting or not m.match.search(text):
                continue
            key = f"idea:{m.ideas[0][:24]}"
            n = used.get(key, 0)
            used[key] = n + 1
            return m.ideas[n % len(m.ideas)]
        return ""
