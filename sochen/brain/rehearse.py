"""חזרות: מה הסוכן הזה הכי הרבה אומר.

מחשב חלש מקריא משפט חדש לאט, אבל משפט שכבר הוקלט נשמע מיד. לכן בזמן פנוי הסוכן מנהל עשרות שיחות עם לקוחות מדומים,
בטקסט בלבד, ומה שנאמר בהן הכי הרבה מוקלט ראשון: גם מחירים, המלצות ומועדים פנויים, שלא כתובים בשום מאגר כמו שהם.
"""

from __future__ import annotations

import asyncio
import random
from collections import Counter
from collections.abc import Callable
from datetime import datetime
from typing import Any

from ..hebrew.sentences import split_sentences
from ..store import Store
from ..tts import Phrase, spoken_to
from .business import Business
from .conversation import Conversation
from .phrases import pace, predictable
from .playbook import _load
from .said import said

_NAMES = "דנה", "יוסי"
_ANSWERS = {
    "name": _NAMES, "who": _NAMES, "phone": ("0541234567",), "phone_ok": ("כן נכון", "כן"),
    "slot": ("הראשון טוב לי", "השני עדיף", "כן מתאים", "יש משהו אחר?", "מחר בבוקר", "בשבוע הבא"), "when": ("מחר בבוקר", "בשבוע הבא", "כמה שיותר מהר"),
    "choice": ("הראשון", "השני"), "pick": ("הראשון", "מה ההבדל?"), "delivery": ("משלוח", "איסוף עצמי"), "address": ("הרצל 10 חיפה",), "order_ok": ("כן", "כן נכון"),
    "callback": ("מחר בבוקר", "לא משנה מתי"), "for_whom": ("בשבילי", "לבת שלי"), "heads": ("שניים", "ארבעה"), "wrap": ("לא תודה", "לא, זה הכול"),
    "cancel_ok": ("כן", "לא, רגע"), "keep_number": ("כן",), "drop": ("כן",), "email": ("אין לי",),
}
_YES = "כן", "נשמע טוב", "יאללה בוא נתקדם", "סבבה", "כן, מתאים לי", "אוקיי"
_ABOUT_ME = "פעם ראשונה שלי", "בשביל עצמי", "כבר ניסיתי פעם", "לא משהו מיוחד", "בערך פעמיים בשבוע", "זה די דחוף לי", "לא", "עוד לא יודעת"
_DOUBTS = "price", "think", "consult", "competitor", "trust", "later", "refuse", "shopping", "not_for_me", "busy", "far", "discount", "send", "human"
_TROUBLE = "fixed", "not_fixed", "did", "stuck", "wait"
_CALLS, _TURNS = 120, 9


class _Customer:
    """לקוח מדומה אחד. מה שהוא אומר תלוי במה ששאלו אותו, ובמה שכתוב על העסק."""

    def __init__(self, b: Business, rng: random.Random):
        self.b, self.r = b, rng
        self.goods = [p.name for p in b.products]
        self.asks = [q.split("?")[0] + "?" for q, _ in b.faq]
        self.usual = [t["q"].split("?")[0] + "?" for t in _load("topics").values() if t.get("q")]
        self.troubles = [m for p in b.problems for m in p.match if " " in m]

    def _said(self, *groups: str) -> str:
        return self.r.choice(said().lines[self.r.choice(groups)])

    def _of_goods(self) -> str:
        g = self.r.choice(self.goods)
        return self.r.choice((f"כמה עולה {g}?", f"כמה עולה {g}?", f"ספר לי על {g}", f"אני רוצה {g}"))

    def first(self) -> str:
        r, me = self.r, self.r.choice(("מתעניינת", "מתעניין", ""))
        ways = ["היי", "היי, כמה זה עולה?", "היי, רציתי לשאול משהו", f"שלום, אני {me}" if me else "שלום, אפשר לקבל פרטים?"]
        ways += [f"היי, {self._of_goods()}"] * 2 + [r.choice(self.goods)] if self.goods else []
        ways += ["שלום, אני רוצה לקבוע תור", "היי, מתי יש לכם מקום?"] if self.b.goal == "book" else ["שלום, אני רוצה להזמין"] if self.b.goal == "order" else []
        ways += [f"שלום, {r.choice(self.troubles)}"] * 2 if self.troubles and "support" in self.b.modes else []
        ways += ["אני רוצה לבטל"] if "retention" in self.b.modes else []
        return r.choice(ways)

    def next(self, c: Conversation) -> str:
        r, s = self.r, c.state
        if s.waiting in _ANSWERS and r.random() < 0.85:
            return r.choice(_ANSWERS[s.waiting])
        if s.mode == "support" and r.random() < 0.8:
            return self._said(*_TROUBLE)
        if s.mode == "retention" and r.random() < 0.6:
            return self._said("price", "stay", "cancel", "burned", "busy")
        ways: list[tuple[float, Callable[[], str]]] = [
            (3, lambda: r.choice(_YES)), (2.5, lambda: r.choice(_ABOUT_ME)), (2, lambda: self._said(*_DOUBTS)), (1, lambda: r.choice(self.usual)), (0.5, lambda: self._said("bye"))]
        if self.goods:
            ways.append((2, self._of_goods))
        if self.asks:
            ways.append((2.5, lambda: r.choice(self.asks)))
        if self.b.goal == "book":
            ways.append((1, lambda: r.choice(("מתי אפשר?", "יש מקום מחר?", "אפשר לקבוע?"))))
        return r.choices([w for _, w in ways], [n for n, _ in ways])[0]()


async def _call(b: Business, store: Any, seed: int, now: Callable[[], datetime], heard: Counter) -> None:
    c = Conversation(b, None, store, now=now, seed=seed)
    customer, parts = _Customer(b, random.Random(seed)), [c.opening()]
    for i in range(_TURNS):
        for say in parts:
            for part in split_sentences(say.text):
                if not any(n in part for n in _NAMES) and "$" not in part and sum(ch.isdigit() for ch in part) < 7:
                    heard[Phrase(c.speech(part), spoken_to(c.speech(part), c.state.address), pace(part))] += 1
        if c.ended:
            return
        parts = [x async for x in c.reply(customer.next(c) if i else customer.first())]


def rehearsed(b: Business, taken: Callable[..., Any], now: Callable[[], datetime] = datetime.now, stop: Callable[[], bool] = lambda: False, calls: int = _CALLS) -> list[Phrase]:
    """המשפטים להקלטה מראש, מהנפוץ לנדיר: קודם מה שחזר בחזרות, אחר כך כל שאר מה שכתוב, ובסוף מה שנאמר בהן רק פעם אחת.

    ``taken``: המועדים התפוסים ביומן האמיתי, כדי שגם "יש לי מקום מחר בתשע" יהיה מוכן. ``stop``: התחילה שיחה אמיתית, והמעבד שלה."""
    heard: Counter = Counter()

    async def go() -> None:
        for seed in range(calls):
            if stop():
                return
            store = Store()
            store.taken = taken
            try:
                await _call(b, store, seed, now, heard)
            finally:
                store.close()
    asyncio.run(go())
    written = {(p.text, spoken_to(p.text, p.listener), p.pace): p for p in predictable(b)}
    often = [written.get((p.text, p.listener, p.pace), p) for p, n in heard.most_common() if n > 1]
    once = [p for p, n in heard.items() if n == 1]
    return list(dict.fromkeys([*often, *written.values(), *once]))
