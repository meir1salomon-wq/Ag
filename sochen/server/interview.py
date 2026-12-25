"""הראיון עם בעל העסק: שאלה אחת בכל פעם, ורק על מה שהסוכן עוד לא יודע לענות.

"צריך לבוא עם שיער חפוף?" שואלים בכל מספרה, ורק בעל המספרה יודע את התשובה. סוג העסק (kinds/) אומר מה שואלים אצלו,
וכל תשובה נכתבת מיד לקובץ העסק. מה שלא נענה הסוכן מברר ולא מנחש.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from ..brain.business import Business, BusinessError
from ..brain.director import Director
from ..brain.playbook import TOPICS
from ..kinds import Kind, kind
from ..store import Store
from ..tts.blue import MALE

Data = dict[str, Any]
_DEFAULT = ("cancel_rules", "pay_how", "installments", "parking", "invoice", "warranty", "seniority", "access")      # לעסק בלי סוג
_ARGUMENTS = {      # מה הלקוח אומר, ומה שואלים את בעל העסק
    "price": ("זה קצת יקר לי.", "מה מקבלים אצלך, ששווה את המחיר?"),
    "trust": ("אני לא מכיר אתכם. איך אני יודע שזה טוב?", "מה יגרום ללקוח חדש לסמוך עליך?"),
    "competitor": ("יש לי הצעה ממקום אחר.", "מה כדאי לו להשוות, ובמה אצלך זה אחרת?"),
    "commitment": ("אני לא רוצה להתחייב.", "למה מתחייבים אצלך, ואיך יוצאים מזה?"),
    "not_for_me": ("אני לא בטוחה שזה מתאים לי.", "מה חשוב שהיא תדע?"),
    "tried_before": ("כבר ניסיתי משהו כזה וזה לא עזר.", "מה אצלך עובד אחרת?"),
    "busy_life": ("אין לי זמן לזה.", "איך זה מסתדר גם למי שעסוק?"),
}
_LEAVING = {      # סיבת העזיבה: מה שואלים, לאילו סיבות ההטבה מתאימה, ואיך זה מופיע ברשימה
    "price": ("הוא עוזב בגלל המחיר. מה מותר להציע לו?", ["price", "competitor"], "עוזב בגלל המחיר"),
    "pause": ("הוא כמעט לא משתמש, או צריך הפסקה. מה מותר להציע?", ["pause", "not_using"], "כמעט לא משתמש"),
    "unhappy": ("הוא לא מרוצה. מה מותר להציע?", ["unhappy"], "עוזב כי הוא לא מרוצה"),
    "moving": ("הוא עובר דירה. מה אפשר לעשות?", ["moving"], "עובר דירה"),
}
_WHERE = "איפה אתם נמצאים? מה הכתובת?"
_WHERE_TO = "לאן אתם מגיעים? באילו אזורים אתם עובדים? איפה אתם נמצאים?"
_BARE = re.compile(r"^(כן|לא|יש|אין|אפשר|אי אפשר|בטח|ודאי)[\s.!]*$")


@dataclass
class Card:
    id: str
    title: str
    fields: list[dict]                        # כמו שהטופס מכיר אותם (static/js/form.js)
    read: Callable[[Data], Data]
    write: Callable[[Data, Data], None]
    quote: str = ""                           # מה הלקוח אומר
    hint: str = ""
    eg: str = ""
    asks: str = ""                            # שאלה של לקוח. אם הסוכן כבר עונה עליה, אין מה לשאול
    needed: tuple[str, ...] = ()              # אילו שדות חייבים ערך כדי שזה ייחשב תשובה
    name: str = ""                            # איך זה מופיע ברשימת השאלות. ריק: מה שהלקוח אומר


def cards(b: Business, data: Data) -> list[dict]:
    """כל השאלות לפי הסדר, ולכל אחת: האם יש עליה תשובה, ומה הסוכן אומר היום."""
    out, skipped = [], set(data.get("skip") or [])
    for c in _cards(kind(b.kind), data):
        value = c.read(data)
        says = answer_now(b, c.asks) if c.asks else ""
        done = all(value.get(k) not in (None, "", [], {}) for k in c.needed) if c.needed else bool(says)
        out.append({"id": c.id, "name": c.name or c.quote or c.title, "title": c.title, "fields": c.fields, "value": value, "quote": c.quote, "hint": c.hint, "eg": c.eg,
                    "says": says, "done": done or bool(says), "skipped": c.id in skipped})
    return out


def answer(data: Data, card: str, value: Data | None) -> Data:
    """כותב תשובה אחת לתוך הנתונים של העסק. ``None``: אצלנו זה לא רלוונטי, לא לשאול שוב."""
    found = next((c for c in _cards(kind(str(data.get("kind") or "")), data) if c.id == card), None)
    if not found:
        raise BusinessError("השאלה הזאת כבר לא קיימת. כדאי לרענן את העמוד.")
    skip = [x for x in data.get("skip") or [] if x != card]
    if value is None:
        skip.append(card)
    else:
        found.write(data, value)
    data.pop("skip", None)
    return data | ({"skip": skip} if skip else {})


def answer_now(b: Business, question: str) -> str:
    """מה הסוכן עונה היום על השאלה הזאת, בלי מודל. ריק: הוא לא יודע, או שהוא רק מבטיח לברר."""
    store = Store()
    plan = Director(b, store, "interview", now=datetime.now, seed=1).plan(f"{question.split('?')[0].strip()}?")      # הניסוח שבעל העסק רואה
    return "" if store.gaps(b.id) or store.tickets(b.id) else " ".join(plan.scripted.split())


# ------------------------------------------------------------ השאלות עצמן

def _cards(k: Kind, data: Data) -> list[Card]:
    book, modes = data.get("goal") == "book", data.get("modes") or ["sales", "support", "retention"]
    first = [
        _agent(),
        _paths("pitch", "מה היית עונה לו?", [{"key": "pitch", "type": "long", "rows": 3, "label": "התשובה שלך"}], ("pitch",), quote="מה אתם עושים, בעצם?",
               hint="משפט או שניים, כמו בטלפון. הסוכן יגיד את זה מילה במילה.", eg=k.pitch),
        _place(k), _services(k, data), _delivery(k), _hours(k, book)]
    asks = [_customer(f"ask:{_key(a['q'])}", a["q"], a.get("eg", "")) for a in k.asks]
    topics = [_customer(t, TOPICS[t]["q"], k.examples.get(t, TOPICS[t]["eg"])) for t in k.topics or _DEFAULT if t not in ("hours", "location")]
    objections = {key: _paths(f"arg:{key}", ask, [{"key": f"arguments.{key}", "type": "long", "rows": 2, "label": "התשובה שלך"}], (f"arguments.{key}",), quote=quote,
                              hint="עובדה אחת אמיתית. הסוכן לא מתווכח, הוא רק מספר.", eg=k.arguments.get(key, "")) for key, (quote, ask) in _ARGUMENTS.items() if key in (k.arguments or ("price", "trust"))}
    rest = [_need(n) for n in k.needs]
    if "retention" in modes:
        rest += [_offer(key, ask, reasons, k.leaving.get(key, ""), name) for key, (ask, reasons, name) in _LEAVING.items() if key in (k.leaving or ("price", "unhappy"))]
        rest.append(_paths("cancel_policy", "מה קורה כשלקוח מבטל? מתי זה נכנס לתוקף, ומה עם החיוב?", [{"key": "retention.cancel_policy", "type": "long", "rows": 2, "label": "התשובה שלך"}],
                           ("retention.cancel_policy",), eg=k.leaving.get("policy", ""), name="מה קורה כשמבטלים"))
    if "support" in modes and k.problems:
        rest.append(_problems(k))
    rest.append(_paths("person", "לאיזה מספר להעביר לקוח שרוצה לדבר עם אדם?", [{"key": "handoff.phone", "label": "טלפון", "dir": "ltr", "placeholder": "0521234567"},
                                                                       {"key": "handoff.hours_text", "label": "ומתי מישהו עונה שם?", "placeholder": "בימים ראשון עד חמישי, מתשע עד חמש"}],
                       ("handoff.phone",), name="לדבר עם אדם", hint="אם אף אחד לא עונה, הסוכן ירשום הודעה והיא תחכה לך במסך לטיפול."))
    price, trust = objections.pop("price", None), objections.pop("trust", None)
    return [c for c in (*first, price, *asks, trust, *topics, *objections.values(), *rest) if c]


def _key(question: str) -> str:
    """מזהה קצר ויציב לשאלה, מהמילים הראשונות שלה."""
    return "-".join(re.findall(r"[א-ת\w]+", question.split("?")[0])[:5])


def _get(data: Data, path: str) -> Any:
    for k in path.split("."):
        data = data.get(k) if isinstance(data, dict) else None
    return data


def _put(data: Data, path: str, value: Any) -> None:
    *way, last = path.split(".")
    for k in way:
        data = data.setdefault(k, {}) if isinstance(data.get(k, {}), dict) else data
    if value in (None, "", [], {}):
        data.pop(last, None)
    else:
        data[last] = value


def _tidy(text: Any) -> str:
    return " ".join(str(text or "").split())


def _paths(key: str, title: str, fields: list[dict], needed: tuple[str, ...], **more: Any) -> Card:
    """שאלה שהתשובה שלה היא שדה, או כמה שדות, בקובץ."""
    names = [f["key"] for f in fields]

    def write(data: Data, value: Data) -> None:
        for n in names:
            if n in value:
                _put(data, n, _tidy(value[n]) if isinstance(value[n], str) else value[n])
    return Card(key, title, fields, lambda d: {n: _get(d, n) for n in names}, write, needed=needed, **more)


def full(question: str, said: str) -> str:
    """"כן" לבד נשמע בטלפון קר. מ"יש חניה?" ו"כן" יוצא "כן, יש חניה."."""
    said = _tidy(said)
    m, q = _BARE.match(said), question.split("?")[0].strip()
    if not m or not (h := re.match(r"(יש|אפשר|מקבלים|נותנים|עושים)(?: לכם| אצלכם)? (.+)$", re.sub(r"^אתם ", "", q))):
        return said if not said or said[-1] in ".!?" else f"{said}."
    no = m[1] in ("לא", "אין", "אי אפשר")
    verb = {"יש": "אין", "אפשר": "אי אפשר"}.get(h[1], f"אנחנו לא {h[1]}") if no else h[1] if h[1] in ("יש", "אפשר") else f"אנחנו {h[1]}"
    return f"{'לא' if no else 'כן'}, {verb} {h[2]}."


def _faq(data: Data, question: str, said: str) -> None:
    rows = data.setdefault("faq", []) or []
    data["faq"] = rows
    old = next((r for r in rows if r.get("q") == question), None)
    if not said:
        data["faq"] = [r for r in rows if r is not old]
    elif old:
        old["a"] = full(question, said)
    else:
        rows.append({"q": question, "a": full(question, said)})


def _customer(key: str, question: str, eg: str) -> Card:
    """משהו שלקוחות שואלים. התשובה נאמרת מילה במילה."""
    def read(data: Data) -> Data:
        return {"a": next((r.get("a") for r in data.get("faq") or [] if r.get("q") == question), "")}
    return Card(key, "מה לענות?", [{"key": "a", "type": "long", "rows": 2, "label": "התשובה שלך"}], read, lambda d, v: _faq(d, question, _tidy(v.get("a"))),
                quote=f"{question.split('?')[0].strip()}?", eg=eg, asks=question)


def _agent() -> Card:
    """השם והקול. לשון הדיבור נקבעת לפי הקול, כדי שדניאל לא יאמר "אני בודקת"."""
    card = _paths("agent", "איך יקראו לסוכן שלך, ואיזה קול יהיה לו?", [{"key": "agent.name", "label": "שם", "placeholder": "נועה"}, {"key": "agent.voice", "type": "voice", "label": "קול"}], ("agent.name",), name="השם והקול",
                  hint="הסוכן מציג את עצמו בשם הזה, ואומר שהוא דיגיטלי.")
    keep = card.write

    def write(data: Data, value: Data) -> None:
        keep(data, value)
        if voice := _get(data, "agent.voice"):
            _put(data, "agent.gender", "זכר" if voice in MALE else "נקבה")
    card.write = write
    return card


def _place(k: Kind) -> Card:
    question = _WHERE_TO if k.travel else _WHERE

    def read(data: Data) -> Data:
        return {"area": data.get("area") or "", "a": next((r.get("a") for r in data.get("faq") or [] if r.get("q") == question), "")}

    def write(data: Data, value: Data) -> None:
        _put(data, "area", _tidy(value.get("area")))
        _faq(data, question, _tidy(value.get("a")))
    if k.travel:
        return Card("place", "לאילו אזורים אתם מגיעים?", [{"key": "area", "label": "האזור, בקצרה", "placeholder": k.area or "כל הארץ"},
                                                      {"key": "a", "type": "long", "rows": 2, "label": "מה לענות למי ששואל", "placeholder": k.address}],
                    read, write, quote="אתם מגיעים אליי?", needed=("a",))
    return Card("place", "איך מגיעים אליכם?", [{"key": "area", "label": "עיר", "placeholder": k.area}, {"key": "a", "type": "long", "rows": 2, "label": "הכתובת, כמו שמסבירים בטלפון", "placeholder": k.address}],
                read, write, quote="איפה אתם נמצאים?", needed=("a",))


def _services(k: Kind, data: Data) -> Card:
    """מה מוכרים. מה שנהוג אצל עסק כזה כבר רשום, ובעל העסק מסמן מה יש אצלו וכותב מחיר."""
    timed = data.get("goal") == "book"

    def read(data: Data) -> Data:
        have = [{"on": True, **p} for p in data.get("products") or []]
        names = {p.get("name") for p in have}
        return {"products": have, "suggested": [] if have else [{"on": False, **{x: v for x, v in s.items() if x not in ("price", "details")}, "eg": s.get("price"), "eg_details": s.get("details", "")}
                                                                for s in k.services if s["name"] not in names]}

    def write(data: Data, value: Data) -> None:
        rows, used, first = [], {str(p.get("id")) for p in value.get("products") or [] if p.get("id")}, ""
        for p in value.get("products") or []:
            if p.get("on") is False or not _tidy(p.get("name")):
                continue
            row = {x: v for x, v in p.items() if x not in ("on", "first", "eg", "eg_details") and v not in (None, "", [], {})}
            row["name"] = _tidy(p["name"])
            if not row.get("id"):
                row["id"] = next(f"p{i}" for i in range(1, 999) if f"p{i}" not in used)
                used.add(row["id"])
            first = first or (row["id"] if p.get("first") else "")
            rows.append({"id": row.pop("id"), **row})
        data["products"] = rows
        if data.get("first_step") not in {r["id"] for r in rows}:
            data.pop("first_step", None)
        if first and not data.get("first_step"):
            data["first_step"] = first
        if not rows:
            data.pop("products")
    return Card("services", "מה יש אצלך, וכמה זה עולה?", [{"key": "products", "type": "services", "timed": timed, "label": ""}], read, write, quote="כמה זה עולה?", needed=("products",),
                hint="מסמנים מה יש אצלך, וכותבים מחיר. מחיר שמשתנה מלקוח ללקוח משאירים ריק, והסוכן יגיד שמקבלים הצעת מחיר. שירות בחינם כותבים 0.")


def _delivery(k: Kind) -> Card | None:
    """משלוחים. "חינם" הוא 0, וריק הוא "אין משלוחים": אלה שתי תשובות שונות."""
    if not k.shipping:
        return None
    question = "אתם עושים משלוחים? לאן אתם שולחים?"

    def read(data: Data) -> Data:
        fee = data.get("delivery_fee")
        return {"ships": True if fee is not None else False if any(r.get("q") == question for r in data.get("faq") or []) else None, "fee": fee,
                "a": next((r.get("a") for r in data.get("faq") or [] if r.get("q") == question), "")}

    def write(data: Data, value: Data) -> None:
        ships, fee = value.get("ships"), value.get("fee")
        data.pop("delivery_fee", None)
        if ships:
            data["delivery_fee"] = fee if isinstance(fee, (int, float)) and not isinstance(fee, bool) and fee >= 0 else 0
        _faq(data, question, "" if ships is None and not value.get("a") else _tidy(value.get("a")) if ships or value.get("a") else "לא, רק איסוף עצמי.")
    return Card("delivery", "אתם שולחים עד הבית?", [{"key": "ships", "type": "bool", "text": "כן, יש משלוחים"}, {"key": "fee", "type": "number", "when": "ships", "label": "כמה עולה משלוח?", "placeholder": "30", "hint": "משלוח חינם כותבים 0."},
                                                   {"key": "a", "type": "long", "rows": 2, "when": "ships", "label": "לאן שולחים, ותוך כמה זמן?", "placeholder": k.shipping}], read, write, quote=question.split("?")[0] + "?", needed=("a",))


def _hours(k: Kind, book: bool) -> Card:
    fields: list[dict] = [{"key": "calendar.hours", "type": "hours", "label": "", "usual": k.hours}]
    if book:
        what = _get(k.start, "calendar.what") or "פגישה"
        fields += [{"key": "calendar.capacity", "type": "number", "step": 1, "label": k.capacity.get("ask") or "כמה לקוחות אפשר לקבל באותה שעה?", "placeholder": str(k.capacity.get("eg") or 1)},
                   {"key": "calendar.cancel_hours", "type": "number", "step": 1, "label": "עד כמה שעות לפני אפשר לבטל?", "placeholder": "24"}]
        title = f"באילו שעות אפשר לקבוע אצלך {what}?"
    else:
        title = "באילו שעות אתם עובדים?"
    fields.append({"key": "calendar.closed_on_holidays", "type": "bool", "value": True, "text": "סגור בחגים, ובערבי חג כמו ביום שישי"})
    return _paths("hours", title, fields, ("calendar.hours",), quote="מתי אתם פתוחים?",
                  hint="לפי זה הסוכן מציע מועדים. בלי שעות הוא רק ייקח פרטים, ומישהו יצטרך לחזור ללקוח." if book else "")


def _need(n: dict) -> Card:
    def read(data: Data) -> Data:
        return {"say": next((x.get("say") for x in data.get("needs") or [] if set(x.get("match") or []) & set(n["match"])), "")}

    def write(data: Data, value: Data) -> None:
        rows = [x for x in data.get("needs") or [] if not set(x.get("match") or []) & set(n["match"])]
        said = full("", value.get("say") or "")
        data["needs"] = [*rows, {"match": list(n["match"]), "say": said}] if said else rows
        if not data["needs"]:
            data.pop("needs")
    return Card(f"need:{n['match'][0]}", "מה חשוב לך שהוא ישמע?", [{"key": "say", "type": "long", "rows": 2, "label": "התשובה שלך"}], read, write, needed=("say",),
                hint=f"לקוח מזכיר {n['about']}.", eg=n.get("eg", ""), name=f"מזכיר {n['about']}")


def _offer(key: str, ask: str, reasons: list[str], eg: str, name: str) -> Card:
    def read(data: Data) -> Data:
        return {"say": next((o.get("say") for o in _get(data, "retention.offers") or [] if set(o.get("reasons") or []) & set(reasons)), "")}

    def write(data: Data, value: Data) -> None:
        rows = [o for o in _get(data, "retention.offers") or [] if not set(o.get("reasons") or []) & set(reasons)]
        said = _tidy(value.get("say"))
        _put(data, "retention.offers", [*rows, {"id": key, "reasons": list(reasons), "say": full("", said)}] if said else rows)
        if not data.get("retention"):
            data.pop("retention", None)
    return Card(f"leaving:{key}", ask, [{"key": "say", "type": "long", "rows": 2, "label": "ההצעה, במילים שהלקוח ישמע"}], read, write, quote="אני רוצה לבטל.",
                hint="זה נאמר רק ללקוח שביקש לעזוב, ורק אם זו הסיבה שלו.", eg=eg, needed=("say",), name=name)


def _problems(k: Kind) -> Card:
    """תקלות שפותרים בטלפון. הצעדים כבר כתובים, ובעל העסק מחליט אילו מתאימים לו."""
    def read(data: Data) -> Data:
        have = [str(p.get("id")) for p in _get(data, "support.problems") or []]
        return {"ids": [p["id"] for p in k.problems if p["id"] in have]}

    def write(data: Data, value: Data) -> None:
        want, ours = set(value.get("ids") or []), {p["id"] for p in k.problems}
        rows = [p for p in _get(data, "support.problems") or [] if str(p.get("id")) not in ours or p["id"] in want]
        have = {str(p.get("id")) for p in rows}
        _put(data, "support.problems", [*rows, *(p for p in k.problems if p["id"] in want - have)])
        if not data.get("support"):
            data.pop("support", None)
    steps = [[p["id"], p["name"], [_tidy(s.get("ask") or s.get("do")) for s in p["steps"]]] for p in k.problems]
    return Card("problems", "אילו תקלות הסוכן ינסה לפתור עם הלקוח בטלפון?", [{"key": "ids", "type": "problems", "options": steps, "label": ""}], read, write,
                quote=f"{k.problems[0]['name']}.", needed=("ids",), hint="הצעדים מוכנים, ואפשר לשנות אותם בטופס. מה שלא נפתר עובר אליך עם כל מה שכבר ניסו.")
