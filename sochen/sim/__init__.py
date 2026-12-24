"""שיחות עם לקוחות מדומים: מודל השפה משחק את הלקוח, והסוכן מנהל איתו שיחה שלמה.

כך בעל העסק רואה איפה הסוכן נתקע ומה חסר לו במידע, לפני שלקוח אמיתי מגלה את זה.
"""

from __future__ import annotations

import random
import re
import statistics
from collections import Counter
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from datetime import datetime

from ..brain.business import Business
from ..brain.conversation import Conversation
from ..brain.llm import LLM
from ..hebrew.speech import clean
from ..store import Store
from .customers import Customer

_END = re.compile(r"\[\s*סוף\s*\]?")
_LABEL = re.compile(r"^\s*(?:לקוחה?|אני)\s*:\s*")


@dataclass
class Talk:
    """שיחה אחת שהסתיימה."""
    customer: Customer
    lines: list[tuple[str, str]] = field(default_factory=list)       # (agent | customer, מה נאמר)
    outcome: str = ""
    gaps: list[str] = field(default_factory=list)                    # שאלות שלא הייתה עליהן תשובה
    blocked: list[dict] = field(default_factory=list)                # משפטים של המודל שלא נאמרו
    turns: int = 0
    at_once: int = 0                                                 # תשובות שנאמרו מיד, בלי לחכות למודל

    @property
    def good(self) -> bool:
        return self.outcome in self.customer.good


async def _answer(llm: LLM, business: Business, customer: Customer, talk: Talk) -> str:
    """מה הלקוח אומר עכשיו. מבחינתו הנציג הוא הצד השני."""
    messages = [{"role": "system", "content": customer.prompt(business)}]
    messages += [{"role": "user" if who == "agent" else "assistant", "content": text} for who, text in talk.lines]
    said = "".join([p async for p in llm.stream(messages, max_tokens=60, temperature=0.9, stop=["\nנציג", "\n\n"])])
    return _LABEL.sub("", said.strip().split("\n")[0])


async def play(business: Business, llm: LLM, customer: Customer, turns: int = 14, now: Callable[[], datetime] = datetime.now,
               seed: int | None = None, tell: Callable[[str, str], None] = lambda who, text: None) -> Talk:
    """שיחה שלמה עם לקוח אחד. ``tell`` מקבל כל משפט ברגע שנאמר."""
    talk, rng = Talk(customer), random.Random(seed)
    conv = Conversation(business, llm, Store(), direction="outbound" if customer.outbound else "inbound", channel="chat", now=now, seed=seed,
                        phone=customer.phone if customer.outbound else None, name=customer.who if customer.outbound else "")

    def add(who: str, text: str) -> None:
        talk.lines.append((who, text))
        tell(who, text)
    add("agent", conv.opening().text)
    for turn in range(turns):
        said = customer.opening(business) if not turn and customer.first else await _answer(llm, business, customer, talk)
        over, said = bool(_END.search(said)), clean(_END.sub("", said)).strip()
        if said:
            add("customer", said)
            add("agent", " ".join([s.text async for s in conv.reply(said)]))
            talk.turns += 1
            talk.at_once += bool(conv.last_plan and not conv.last_plan.note)
        if conv._gave_room() and not over and rng.random() < 0.4:            # הלקוח חושב רגע, והסוכן ממשיך לבד
            add("agent", conv.silence().text)
        if conv.ended or over:
            break
    talk.outcome = (await conv.finish(summarize=False))["outcome"]
    talk.gaps, talk.blocked = [g["question"] for g in conv.store.gaps()], conv.violations
    conv.store.close()
    return talk


async def play_all(business: Business, llm: LLM, customers: list[Customer], **options) -> AsyncIterator[Talk]:
    for c in customers:
        yield await play(business, llm, c, **options)


def measure(talks: list[Talk]) -> dict:
    """איך זה נשמע במספרים, מול מה שנמדד בשיחות של נציגים טובים."""
    said = [text for t in talks for who, text in t.lines[1:] if who == "agent" and text]
    words = [len(re.findall(r"[א-ת0-9]+", x)) for x in said]
    first = Counter(m[0] for x in said if (m := re.match(r"[א-ת]+", x)))
    top = first.most_common(1)[0] if first else ("", 0)
    n = max(1, len(said))
    return {"calls": len(talks), "good": sum(t.good for t in talks), "turns": len(said), "questions": sum(x.rstrip().endswith("?") for x in said) / n,
            "short": sum(w <= 3 for w in words) / n, "words": statistics.median(words) if words else 0, "opener": top[0], "opener_share": top[1] / n,
            "at_once": sum(t.at_once for t in talks) / max(1, sum(t.turns for t in talks)),
            "gaps": [q for q, _ in Counter(g for t in talks for g in t.gaps).most_common()], "blocked": sum(len(t.blocked) for t in talks)}
