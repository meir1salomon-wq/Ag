"""כל המשפטים שהסוכן של עסק מסוים צפוי לומר מילה במילה, כדי להקריא אותם מראש."""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

from ..hebrew import gender
from ..hebrew.numbers import FEM, MASC
from ..hebrew.parse import spoken_digits
from ..hebrew.register import colloquial
from ..hebrew.sentences import split_sentences
from ..hebrew.speech import to_speech
from ..tts import TAKES, Phrase
from .business import Business, _num, fill
from .ideas import Ideas
from .meaning import read
from .discovery import joined, parts
from .playbook import LINES, OBJECTIONS
from .skills.fixing import fixes
from .stage import STAGE_LINES

_WHEN = re.compile(r"\d{1,2}[:.]\d\d|\d{1,2}[./]\d{1,2}|(?<![א-ת])ב?יום (?:ראשון|שני|שלישי|רביעי|חמישי|שישי)|(?<![א-ת])בשעה ")


def pace(text: str) -> float:
    """מהירות ההקראה: מספר טלפון לאט, כדי שאפשר יהיה לרשום. יום ושעה מעט לאט. וכל השאר בקצב רגיל."""
    if sum(c.isdigit() for c in spoken_digits(text)) >= 7:
        return 0.85
    return 0.94 if _WHEN.search(text) else 1.0


# מה שנאמר בכל שיחה: מוכן ראשון, ומוקלט כמה פעמים
_OFTEN = ("greeting", "notice", "filler", "wait_", "nod", "how_help", "not_heard", "still_there", "ask_", "bot_yes", "goodbye", "hold", "calm",
          "anything_else", "lead_", "slot_", "support_", "advance_", "hello", "ack", "good_time", "outbound_go", "repair", "how_sounds")


# נאמר פעם בהמון שיחות: מוכן אחרון, ומוקלט פעם אחת
_SELDOM = ("support_go_on", "support_gift", "support_account", "support_lost", "support_upgrade", "support_request", "support_no_show", "support_complaint")


# רק אצל עסק שמזמינים אצלו בטלפון
_ORDERS = ("order_", "ask_address", "ask_street", "ask_city", "shipping_", "link_", "done_payment", "next_ordered",
           "pay_by_link", "pay_usually", "ships_", "collect_yes", "not_today", "stock_checked")


# יש ניסוח לכל סוג של עסק, ואומרים רק את שלו
_BY_GOAL = [f"{kind}_{goal}" for kind in ("advance", "thanked", "how") for goal in ("book", "lead", "order")]


def _often(key: str) -> bool:
    return key.startswith(_OFTEN) and not key.startswith(_SELDOM)


def _needless(b: Business) -> set[str]:
    """מה שאומרים רק אצל סוג אחד של עסק: "אוי, מסכן" אצל וטרינר, ותאונה אצל סוכן ביטוח."""
    said, out = f"{b.name} {b.category}", set() if b.free else {"filler_free", "free_lost"}
    if not re.search("וטרינר", said):
        out |= {"trouble_pet", "pet_now", "pet_now_go", "pet_now_not"}
    if "ביטוח" not in said:
        out |= {"sorry_claim", "support_claim"}
    if b.goal != "lead" or all(p.price is not None for p in b.products if not p.addon):
        out |= {"quote_ready", "all_clear"}
    if not fixes(b, clinic=False):
        out |= {"trouble_thing", "recommend_check"}
        if not re.search("מרפא|רופא|קליניקה|פיזיו", said):
            out |= {"trouble_body", "see_it"}
    return out


def _templates(b: Business) -> Iterator[tuple[str, int]]:
    """כל המשפטים, ולכל אחד כמה פעמים להקליט אותו: מה שנאמר בכל שיחה ואין לו הרבה ניסוחים, יותר."""
    needless = _needless(b)
    for k in sorted(LINES, key=lambda k: not _often(k)):
        if b.goal != "order" and k.startswith((*_ORDERS, "how_order")) or k in _BY_GOAL and not k.endswith(f"_{b.goal}") or k in needless:
            continue
        v = b.lines.get(k) or LINES[k]
        options = [v] if isinstance(v, str) else v
        takes = max(1, TAKES - (len(options) - 1) // 2) if _often(k) else 1
        yield from ((x, takes) for x in options)
    leads = b.lines.get("discovery_lead") or LINES["discovery_lead"]
    yield from ((f"{lead} {q}", 2) for q in b.discovery[:1] for lead in leads)         # משפט אחד, אז גם מקריאים אותו כמשפט אחד
    halves = [joined([bit], opens) for q in b.discovery if len(bits := parts(q)) > 1 for bit in bits for opens in (False, True)]      # "ומתי זה התחיל?", כשחצי מהשאלה כבר נענה
    rest = [b.pitch, *b.discovery, *halves, *(say for _, say in b.needs), *(a for _, a in b.faq)]
    rest += [x for p in b.problems for st in p.steps for x in (*st.parts, *(st.hint(i) for i in range(len(st.parts))))]
    rest += [x for o in b.offers for x in (o.say, o.more) if x]
    for kind, o in OBJECTIONS.items():
        for step in o["steps"]:
            said = step.get("say") or []
            if b.arguments.get(kind) or not step.get("needs_argument"):
                rest += [x.replace("$argument", b.arguments.get(kind, "")) for x in ([said] if isinstance(said, str) else said)]
    yield from ((x, 1) for x in rest)


# בשיחה חופשית המודל מדבר, ואלה המשפטים היחידים שהם תמיד אותם משפטים
_FREE = ("greeting_inbound", "greeting_outbound", "notice_inbound", "notice_outbound", "notice_late", "filler_free", "filler_question", "nod", "wait_short", "wait_long", "still_there", "silence_goodbye", "not_heard",
         "free_lost", "fallback_trouble", "ask_phone_missing", "ask_phone_again", "fix_phone", "card_details", "hold", "opt_out")


def ready_lines(b: Business) -> list[Phrase]:
    """מה להקריא מראש לסוכן שמדבר חופשי: פתיחה, מילות גישור, "שומעים אותי?"."""
    from .free import FREE_LINES                             # free משתמש במודולים שמשתמשים כאן

    def lines() -> Iterator[tuple[str, int]]:
        for k in _FREE:
            v = b.lines.get(k) or LINES[k]
            for x in [v] if isinstance(v, str) else v:
                yield x, 2 if k.startswith(("filler", "nod")) else 1
                if "$notice" in x:                           # משפט קצר מתחבר לשכנו בהקראה, אז מקליטים אותם גם יחד
                    yield from ((x.replace("$notice", n), 1) for n in LINES[k.replace("greeting", "notice")])
        yield from ((x, 1) for x in (*STAGE_LINES, *FREE_LINES))
        yield from ((x, 1) for name in ("replies.txt", "core.txt") for r in read(Path(b.path or ".") / name) for x in r.lines)
        yield from ((x, 1) for x in Ideas.load(Path(b.path or ".") / "hints.yaml").lines())
    return _phrases(b, lines(), said_to=lambda t, who: gender.adapt(colloquial(t), who or MASC))


def predictable(b: Business) -> list[Phrase]:
    """מה להקריא מראש. משפט שיש בו ערך שעוד לא ידוע, כמו מועד או שם, לא נכלל."""
    return _phrases(b, _templates(b))


def _phrases(b: Business, templates: Iterator[tuple[str, int]], said_to=lambda text, who: text) -> list[Phrase]:
    cheap = b.cheapest
    known = {"business": b.name, "agent": b.agent.name, "reason": b.outbound_reason or "", "notice": "",
             "cheapest": f"{cheap.name} ב-{_num(cheap.price)} ₪" if cheap and cheap.price else (cheap.at if cheap else "האפשרות הבסיסית")}
    seen: dict[tuple[str, str | None], Phrase] = {}
    for t, takes in templates:
        for who in (None, FEM, MASC):
            for part in split_sentences(said_to(" ".join(fill(t, b.agent.gender, who, **known).split()), who)) if t else ():
                speech = to_speech(part, who, b.pronounce)
                if "$" not in part:
                    seen.setdefault((speech, who), Phrase(speech, who, pace(part), takes))
    return list(seen.values())
