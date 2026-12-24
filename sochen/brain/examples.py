"""דוגמאות לסגנון: מה אדם טוב היה עונה ברגע כזה.

מודל קטן לומד מדוגמה קרובה יותר מאשר מעשר הוראות. לכן בכל תור נבחרות מתוך המאגר הדוגמאות שהכי דומות
למה שהלקוח אמר עכשיו: אותו רגע (כאב, התלבטות, כעס), אותו סוג שיחה, ומילים דומות.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .business import fill
from .knowledge import tokens
from .playbook import EXAMPLES

# איזה רגע במאגר מתאים לכל סימן שזוהה בדברי הלקוח
_MOMENTS = {
    "greeting_only": "greeting smalltalk", "question": "question_fit", "price_question": "question_value", "best_value": "question_value compares_options",
    "advice": "compares_options question_fit", "buy": "ready_to_buy", "yes": "small_yes", "discount": "asks_discount", "bye": "closing", "repair": "repair confused",
    "not_fixed": "step_failed", "lost": "step_confused elderly_polite", "fixed": "solved", "stay": "considers_staying", "firm_no": "insists_on_leaving",
    "cancel": "leaving", "mood:angry": "angry insult", "mood:happy": "thanks", "mood:sad": "sad cancel_life_event",
    "life:wait": "frustrated_wait", "life:pain": "shares_pain", "life:birth": "good_news shares_personal", "life:expecting": "good_news shares_personal",
    "life:good": "good_news", "life:moving": "shares_personal cancel_moving", "life:hard": "sad", "life:reserve": "cancel_life_event",
    "obj:price": "objection_price", "obj:no_money": "objection_price", "obj:think": "objection_think hesitates", "obj:consult": "objection_consult",
    "obj:competitor": "objection_competitor", "obj:cheaper": "objection_competitor compares_options", "obj:shopping_around": "compares_options objection_competitor", "obj:trust": "objection_trust suspicious",
    "obj:bad_reviews": "objection_trust", "obj:bad_experience": "objection_trust angry", "obj:commitment": "objection_trust", "obj:time": "objection_time in_a_hurry",
    "obj:busy_life": "objection_time", "obj:later": "objection_later", "obj:tried_before": "tried_before", "obj:not_for_me": "question_fit hesitates",
}


@dataclass(frozen=True)
class Example:
    mode: str
    moments: frozenset[str]
    customer: str
    agent: str
    words: frozenset[str] = field(repr=False)


BANK = [Example(e["mode"], frozenset(e["moment"]), e["customer"], e["agent"], frozenset(tokens(e["customer"]))) for e in EXAMPLES]


def pick(text: str, mode: str, sig: set[str], extra: str = "", skip: set[str] = frozenset(), k: int = 2) -> list[Example]:
    """הדוגמאות הכי קרובות לרגע הזה, בלי אלה שכבר הוצגו בשיחה. ריק אם שום דבר לא באמת דומה."""
    now = set(extra.split()).union(*(_MOMENTS[s].split() for s in sig if s in _MOMENTS))
    if not now:
        now = {"shares_personal", "vague_interest"} if len(text.split()) >= 4 else {"unclear"}
    said = set(tokens(text))
    ranked = sorted(((2.0 * len(now & e.moments) + 1.5 * min(2, len(said & e.words)) + (1.0 if e.mode == mode else 0.0), -i, e)
                     for i, e in enumerate(BANK) if e.customer not in skip), reverse=True)
    out: list[Example] = []
    for score, _, e in ranked:
        if score < 2.5 or len(out) == k:
            break
        if not any(len(e.words & o.words) >= 3 for o in out):        # שתי דוגמאות כמעט זהות מלמדות פחות משתיים שונות
            out.append(e)
    return out


def show(chosen: list[Example], agent: str, customer: str | None) -> str:
    return "\n".join(f"לקוח: {e.customer}\nתשובה: {fill(e.agent, agent, customer)}" for e in chosen)
