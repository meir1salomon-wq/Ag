"""כל המשפטים שהסוכן של עסק מסוים צפוי לומר מילה במילה, כדי להקריא אותם מראש."""

from __future__ import annotations

import re
from collections.abc import Iterator

from ..hebrew.numbers import FEM, MASC
from ..hebrew.parse import spoken_digits
from ..hebrew.sentences import split_sentences
from ..hebrew.speech import to_speech
from .business import Business, fill
from .playbook import LINES, OBJECTIONS

_WHEN = re.compile(r"\d{1,2}[:.]\d\d|\d{1,2}[./]\d{1,2}|(?<![א-ת])ב?יום (?:ראשון|שני|שלישי|רביעי|חמישי|שישי)|(?<![א-ת])בשעה ")


def pace(text: str) -> float:
    """מהירות ההקראה: מספר טלפון לאט, כדי שאפשר יהיה לרשום. יום ושעה מעט לאט. וכל השאר בקצב רגיל."""
    if sum(c.isdigit() for c in spoken_digits(text)) >= 7:
        return 0.85
    return 0.94 if _WHEN.search(text) else 1.0


# מה שנאמר בכל שיחה קודם לכול, ורק אחריו השאר
_FIRST = ("greeting", "notice", "filler", "how_help", "not_heard", "still_there", "ask_", "bot_yes", "goodbye", "hold", "calm")


def _templates(b: Business) -> Iterator[str]:
    keys = sorted(LINES, key=lambda k: not k.startswith(_FIRST))
    for k in keys:
        v = b.lines.get(k) or LINES[k]
        yield from [v] if isinstance(v, str) else v
    yield from (b.pitch, *b.discovery, *(say for _, say in b.needs))
    yield from (a for _, a in b.faq)
    for p in b.problems:
        for st in p.steps:
            yield from st.parts
    yield from (o.say for o in b.offers if getattr(o, "say", ""))
    for kind, o in OBJECTIONS.items():
        for step in o["steps"]:
            said = step.get("say") or []
            if b.arguments.get(kind) or not step.get("needs_argument"):
                yield from (x.replace("$argument", b.arguments.get(kind, "")) for x in ([said] if isinstance(said, str) else said))


def predictable(b: Business) -> list[tuple[str, str | None]]:
    """זוגות של (טקסט להקראה, מין הלקוח). משפט שיש בו ערך שעוד לא ידוע, כמו מועד או שם, לא נכלל."""
    cheap = b.cheapest
    known = {"business": b.name, "agent": b.agent.name, "reason": b.outbound_reason or "", "notice": "",
             "cheapest": f"{cheap.name} ב-{cheap.price:g} ₪" if cheap and cheap.price else (cheap.name if cheap else "האפשרות הבסיסית")}
    seen: dict[tuple[str, str | None], None] = {}
    for who in (None, FEM, MASC):
        for t in _templates(b):
            for part in split_sentences(" ".join(fill(t, b.agent.gender, who, **known).split())) if t else ():
                if "$" not in part:
                    seen[to_speech(part, who, b.pronounce), who] = None
    return list(seen)
