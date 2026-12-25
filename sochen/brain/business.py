"""הגדרת עסק: כל מה שהסוכן יודע ומותר לו להבטיח, בקובץ business.yaml אחד.

כל לקוח של חברת השירות הוא תיקייה תחת businesses/. אין קוד שונה בין עסקים, רק קובץ שונה.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from ..hebrew.numbers import FEM, MASC

_GENDERS = {"נקבה": FEM, "אישה": FEM, "f": FEM, "female": FEM, "זכר": MASC, "גבר": MASC, "m": MASC, "male": MASC}
GOALS = {"book": "לקבוע פגישה", "lead": "להשאיר פרטים לחזרה", "order": "לסגור הזמנה"}


class BusinessError(ValueError):
    """שגיאה בקובץ העסק, בניסוח שבעל העסק יכול להבין ולתקן."""


@dataclass
class Product:
    id: str
    name: str
    price: float | None = None
    per: str = ""                 # "לחודש", "חד פעמי"
    units: int = 0                # כמה יחידות כלולות, לחישוב מחיר ליחידה
    unit: str = ""
    benefit: str = ""             # תועלת ללקוח, בניסוח שאושר על ידי העסק
    fits: str = ""                # למי זה מתאים
    match: list[str] = field(default_factory=list)      # מה שלקוח כזה אומר על עצמו: "חמישה", "עובד מהבית". עוזר לבחור על מה להמליץ
    details: str = ""
    addon: bool = False           # תוספת למוצר אחר, לא נקודת פתיחה למכירה
    say: str = ""                 # איך אומרים את המחיר בעל פה: "פעמיים בשבוע זה 420 ₪ לחודש"
    minutes: int = 0              # כמה זמן זה לוקח. מוצר עם משך נכנס ליומן בשמו: "ניקוי אצל שיננית"

    @property
    def monthly(self) -> bool:
        return bool(re.search(r"(?<![א-ת])(?:לחודש|בחודש|חודשי|כל חודש)(?![א-ת])", self.per))

    @property
    def free(self) -> bool:
        """בחינם, כמו שיעור היכרות או פגישת ייעוץ. זה לא כמו "אין מחיר"."""
        return self.price == 0

    @property
    def spoken(self) -> str:
        """המוצר והמחיר, כמו שאומרים אותם בשיחה."""
        if self.price is None:
            return f"{self.name} זה {self.per if self.per.startswith('לפי') else 'לפי הצעת מחיר'}"
        return self.say.rstrip(".") or (f"{self.name} זה בלי תשלום" if self.free else f"{self.name} זה {_num(self.price)} ₪{f' {self.per}' if self.per else ''}")

    @property
    def at(self) -> str:
        """המוצר והמחיר בתוך משפט: "אייפון 15 ב-2,990 ₪"."""
        return self.name if self.price is None else f"{self.name} ב-{_num(self.price)} ₪{f' {self.per}' if self.per else ''}" if self.price else f"{self.name} בלי תשלום"

    def unit_price(self) -> float | None:
        return round(self.price / self.units, 1) if self.price and self.units > 1 else None

    def line(self) -> str:
        parts = [self.name]
        if self.price is not None:
            parts.append(f"{_num(self.price)} ₪{' ' + self.per if self.per else ''}" if self.price else "ללא עלות")
        if (u := self.unit_price()) and self.unit:
            parts.append(f"יוצא {_num(u)} ₪ ל{self.unit}")
        text = ", ".join(parts) + "."
        if self.benefit:
            text += f" {self.benefit.rstrip('.')}."
        if self.details:
            text += f" {self.details.rstrip('.')}."
        if self.fits:
            text += f" מתאים ל{self.fits.rstrip('.')}."
        return text


@dataclass
class Offer:
    """הטבת שימור. לא נכנסת להנחיות הקבועות של הסוכן, ונחשפת לו רק כשמותר להציע אותה."""
    id: str
    say: str
    reasons: list[str] = field(default_factory=list)
    more: str = ""                # התשובה כשהלקוח שואל איך ההצעה הזאת עובדת


@dataclass
class Step:
    """צעד בפתרון תקלה. ``ask`` הוא שאלת בירור, ``do`` הוא פעולה של הלקוח ואחריה ``check``. נאמרים מילה במילה.

    פעולה ארוכה נכתבת בכמה שורות. כל שורה נאמרת לבד, והסוכן מחכה שהלקוח יסיים אותה לפני הבאה.
    """
    ask: str = ""
    do: str = ""
    check: str = ""
    id: str = ""
    answers: list[tuple[list[str], str]] = field(default_factory=list)     # (מילים בתשובה, לאן ממשיכים). "כן" ו"לא" מזוהים לפי המשמעות
    next: str = ""          # לאן ממשיכים אם זה לא עזר. ריק = הצעד הבא ברשימה
    help: str = ""          # הסבר למי שלא מוצא או לא מבין. שורה לכל שורה של do, או הסבר אחד לכל הצעד

    def hint(self, part: int) -> str:
        lines = [ln.strip() for ln in self.help.splitlines() if ln.strip()]
        return lines[part] if len(lines) == len(self.parts) else " ".join(lines)

    @property
    def parts(self) -> list[str]:
        """מה שנאמר בצעד, חלק אחר חלק. השאלה "זה עזר?" מצטרפת לחלק האחרון."""
        lines = [ln.strip() for ln in (self.ask or self.do).splitlines() if ln.strip()]
        return [*lines[:-1], f"{lines[-1]} {self.check}".strip()]

    @property
    def action(self) -> str:
        """הפעולה כולה במשפט אחד, לתיעוד."""
        return " ".join(self.do.split())


@dataclass
class Problem:
    id: str
    name: str
    match: list[str]
    steps: list[Step]
    solved: str = ""
    escalate: str = ""

    def index(self, target: str) -> int | None:
        return next((i for i, st in enumerate(self.steps) if st.id == target), None)


@dataclass
class Agent:
    name: str = "נועה"
    gender: str = FEM
    voice: str = "noa"
    style: str = "חמה, קלילה ומקצועית"
    speed: float = 1.0             # קצב הדיבור. 1.0 הוא הקצב הטבעי של הקול
    guess_gender: bool = True      # להיעזר בגובה הקול כדי לדעת אם לומר "אתה" או "את", עד שהלקוח עצמו מגלה


@dataclass
class Business:
    id: str
    name: str
    category: str
    agent: Agent
    about: str = ""
    area: str = ""
    goal: str = "lead"
    delivery_fee: float | None = None  # חנות עם איסוף חינם ומשלוח במחיר קבוע
    products: list[Product] = field(default_factory=list)
    discovery: list[str] = field(default_factory=list)
    needs: list[tuple[list[str], str]] = field(default_factory=list)       # (מילים שהלקוח אומר, מה חשוב לומר לו)
    policies: list[str] = field(default_factory=list)
    faq: list[tuple[str, str]] = field(default_factory=list)
    arguments: dict[str, str] = field(default_factory=dict)
    offers: list[Offer] = field(default_factory=list)
    cancel_policy: str = ""
    problems: list[Problem] = field(default_factory=list)
    calendar: dict[str, Any] = field(default_factory=dict)
    handoff: dict[str, Any] = field(default_factory=dict)
    compliance: dict[str, Any] = field(default_factory=dict)
    outbound_reason: str = ""
    pitch: str = ""               # ההצעה במשפט או שניים, נאמרת מילה במילה כששואלים "מה אתם מציעים?"
    first_step: str = ""          # המוצר שממליצים להתחיל ממנו
    lines: dict[str, list[str]] = field(default_factory=dict)      # החלפת משפטים קבועים לעסק הזה
    pronounce: dict[str, str] = field(default_factory=dict)
    emergencies: str = ""
    webhook: str = ""             # כתובת שמקבלת את תוצאת כל שיחה, לחיבור ל-CRM או לאוטומציה
    modes: list[str] = field(default_factory=lambda: ["sales", "support", "retention"])
    knowledge: str = ""
    kind: str = ""                # סוג העסק, מתוך sochen/kinds. לפיו יודעים מה עוד לשאול את בעל העסק
    path: Path | None = None

    # ---- נגזרות

    @property
    def free(self) -> bool:
        """שיחה חופשית: מודל השפה מנהל אותה לבדו, לפי talk.txt. בלי הקובץ הזה הקוד מנהל והמודל עוזר."""
        return bool(self.path and (self.path / "talk.txt").is_file())

    @property
    def cheapest(self) -> Product | None:
        priced = [p for p in self.products if p.price is not None and not p.addon]
        return min(priced, key=lambda p: p.price) if priced else None

    def facts(self) -> list[str]:
        """העובדות המותרות לציטוט, שורה לכל עובדה."""
        out = [p.line() for p in self.products]
        out += self.policies
        out += [say for _, say in self.needs]
        out += [f"{q} {a}" for q, a in self.faq]
        out += [ln.strip("-• \t") for ln in self.knowledge.splitlines() if ln.strip() and not ln.startswith("#")]
        return out

    def hotwords(self) -> str:
        """מילים שהתמלול צריך להכיר: שמות מותג ומוצרים."""
        words = [self.name, self.agent.name, *(p.name for p in self.products), *self.pronounce]
        return ", ".join(dict.fromkeys(w for w in words if w))[:300]


def _amount(value: object) -> bool:
    return type(value) in (int, float) and value >= 0 and (type(value) is int or math.isfinite(value)) and round(value, 2) == value


def _num(x: float) -> str:
    return f"{x:,.0f}" if float(x).is_integer() else f"{x:,.2f}".rstrip("0")


def _require(data: dict, key: str, path: Path) -> Any:
    if not data.get(key):
        raise BusinessError(f"בקובץ {path} חסר השדה '{key}'.")
    return data[key]


_KEYS = {
    "": {"name", "category", "area", "goal", "delivery_fee", "agent", "about", "outbound_reason", "products", "discovery", "needs", "policies", "faq", "arguments",
         "retention", "support", "calendar", "handoff", "compliance", "pronounce", "emergencies", "modes", "pitch", "first_step", "lines", "webhook",
         "kind", "skip"},
    "agent": {"name", "gender", "voice", "style", "speed", "guess_gender"},
    "products": {"id", "name", "price", "per", "units", "unit", "benefit", "fits", "match", "details", "addon", "say", "minutes"},
    "faq": {"q", "a"}, "offers": {"id", "say", "reasons", "more"}, "needs": {"match", "say"},
    "steps": {"id", "ask", "do", "check", "answers", "next", "help"}, "answers": {"match", "next"},
    "problems": {"id", "name", "match", "steps", "solved", "escalate"},
}


def _check_keys(section: str, items: list, file: Path) -> None:
    """פסיק בתוך {סוגריים מסולסלים} שובר תשובה לשניים ומוחק חלק ממנה בשקט. כאן זה נתפס."""
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            raise BusinessError(f"בקובץ {file}: פריט {i + 1} תחת {section or 'הקובץ'} לא במבנה הנכון.")
        if extra := set(map(str, item)) - _KEYS[section]:
            where = f"בפריט {i + 1} תחת {section}" if section else "בקובץ"
            raise BusinessError(f"בקובץ {file}: {where} יש שדה לא מוכר: '{sorted(extra)[0][:40]}'. "
                                "אם זה המשך של משפט, כתבו כל שדה בשורה נפרדת ולא בתוך סוגריים מסולסלים.")


def _step(raw: Any, where: str, file: Path) -> Step:
    if isinstance(raw, str):
        return Step(ask=raw) if raw.rstrip().endswith("?") else Step(do=raw, check="זה עזר?")
    _check_keys("steps", [raw], file)
    if bool(raw.get("ask")) == bool(raw.get("do")):
        raise BusinessError(f"בקובץ {file}: לכל צעד בתקלה '{where}' צריך להיות ask (שאלה) או do (פעולה), אחד מהם בדיוק.")
    _check_keys("answers", raw.get("answers") or [], file)
    return Step(ask=str(raw.get("ask", "")), do=str(raw.get("do", "")), check=str(raw.get("check", "זה עזר?" if raw.get("do") else "")),
                id=str(raw.get("id", "")), next=str(raw.get("next", "")), help=str(raw.get("help", "")), answers=[([str(m) for m in a["match"]], str(a["next"])) for a in raw.get("answers") or []])


def _problem(raw: dict, i: int, file: Path) -> Problem:
    name = str(raw.get("name") or f"תקלה {i + 1}")
    p = Problem(id=str(raw.get("id", i)), name=name, match=[str(m) for m in raw.get("match") or []],
                steps=[_step(s, name, file) for s in raw.get("steps") or []], solved=str(raw.get("solved", "")), escalate=str(raw.get("escalate", "")))
    for st in p.steps:
        for target in [*(t for _, t in st.answers), *([st.next] if st.next else [])]:
            if target not in ("solved", "escalate", "order") and p.index(target) is None:
                raise BusinessError(f"בקובץ {file}: בתקלה '{name}' יש הפניה לצעד '{target}', אבל אין צעד עם id כזה.")
    return p


def load(path: str | Path) -> Business:
    path = Path(path)
    file = path / "business.yaml" if path.is_dir() else path
    if not file.exists():
        raise BusinessError(f"לא נמצא קובץ עסק: {file}")
    try:
        data = yaml.safe_load(file.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        line = getattr(getattr(e, "problem_mark", None), "line", None)
        where = f" בשורה {line + 1}" if line is not None else ""
        raise BusinessError(f"הקובץ {file} לא תקין{where}. בדקו רווחים בתחילת השורה ונקודתיים.") from e
    if not isinstance(data, dict):
        raise BusinessError(f"הקובץ {file} ריק או לא במבנה הנכון.")

    _check_keys("", [data], file)
    _check_keys("agent", [data.get("agent") or {}], file)
    _check_keys("products", data.get("products") or [], file)
    _check_keys("faq", data.get("faq") or [], file)
    _check_keys("needs", data.get("needs") or [], file)
    _check_keys("offers", (data.get("retention") or {}).get("offers") or [], file)
    _check_keys("problems", (data.get("support") or {}).get("problems") or [], file)

    a = data.get("agent") or {}
    gender = _GENDERS.get(str(a.get("gender", "נקבה")).strip())
    if gender is None:
        raise BusinessError(f"בקובץ {file}: agent.gender צריך להיות 'נקבה' או 'זכר'.")
    agent = Agent(name=str(a.get("name", "נועה")), gender=gender, voice=str(a.get("voice", "noa" if gender == FEM else "adam")),
                  style=str(a.get("style", Agent.style)), speed=float(a.get("speed", 1.0)), guess_gender=bool(a.get("guess_gender", True)))

    delivery_fee = data.get("delivery_fee")
    if delivery_fee is not None and not _amount(delivery_fee):
        raise BusinessError(f"בקובץ {file}: מחיר המשלוח צריך להיות סכום לא שלילי בשקלים.")
    products = []
    for i, p in enumerate(data.get("products") or []):
        if not isinstance(p, dict) or not str(p.get("name") or "").strip():
            raise BusinessError(f"בקובץ {file}: למוצר מספר {i + 1} אין שם.")
        price = p.get("price")
        if price is not None and not _amount(price):
            raise BusinessError(f"בקובץ {file}: המחיר של '{p['name']}' צריך להיות מספר בלבד, לא שלילי ועד שתי ספרות אחרי הנקודה.")
        products.append(Product(id=str(p.get("id", f"p{i + 1}")), name=str(p["name"]), price=price, per=str(p.get("per", "")),
                                units=int(p.get("units", 0)), unit=str(p.get("unit", "")), benefit=str(p.get("benefit", "")), fits=str(p.get("fits", "")), match=[str(m) for m in p.get("match") or []],
                                details=str(p.get("details", "")), say=str(p.get("say", "")), minutes=int(p.get("minutes") or 0),
                                addon=bool(p.get("addon", False))))

    if len({p.id for p in products if p.id.strip()}) != len(products):
        raise BusinessError(f"בקובץ {file}: לכל מוצר צריך להיות מזהה נפרד ולא ריק.")
    if not any(p.monthly for p in products):                 # "חד פעמי" אומרים רק כשיש ליד זה משהו שמשלמים כל חודש
        for p in products:
            p.per = "" if p.per.strip() == "חד פעמי" else p.per
    goal = str(data.get("goal", "lead"))
    if goal not in GOALS:
        raise BusinessError(f"בקובץ {file}: goal צריך להיות אחד מ: {', '.join(GOALS)}.")
    if goal == "book" and not data.get("calendar"):
        raise BusinessError(f"בקובץ {file}: כשהמטרה היא קביעת פגישה (goal: book) צריך להגדיר calendar.")
    if goal == "book" and not data["calendar"].get("hours"):
        goal = "lead"                                        # עוד לא יודעים מתי פתוח, אז אין מועדים להציע. לוקחים פרטים
    if goal == "order" and not products:
        goal = "lead"                                        # ובלי מוצרים אין מה להזמין

    first_step = str(data.get("first_step", ""))
    if first_step and first_step not in {p.id for p in products}:
        raise BusinessError(f"בקובץ {file}: first_step הוא '{first_step}', אבל אין מוצר עם id כזה.")
    from .playbook import LINES
    if unknown := set(data.get("lines") or {}) - set(LINES):
        raise BusinessError(f"בקובץ {file}: אין משפט קבוע בשם '{sorted(unknown)[0]}'. הרשימה המלאה: sochen/brain/playbooks/lines.yaml.")

    ret, sup = data.get("retention") or {}, data.get("support") or {}
    knowledge = "\n".join(f.read_text(encoding="utf-8") for f in sorted(file.parent.glob("*.md")))
    return Business(
        id=file.parent.name, name=str(_require(data, "name", file)), category=str(_require(data, "category", file)),
        agent=agent, about=str(data.get("about", "")).strip(), area=str(data.get("area", "")), goal=goal,
        products=products, delivery_fee=delivery_fee, discovery=[str(q) for q in data.get("discovery") or []],
        policies=[str(p) for p in data.get("policies") or []],
        faq=[(str(f["q"]), str(f["a"])) for f in data.get("faq") or []],
        arguments={str(k): str(v) for k, v in (data.get("arguments") or {}).items()},
        offers=[Offer(id=str(o.get("id", i)), say=str(o["say"]), reasons=[str(r) for r in o.get("reasons") or []], more=str(o.get("more", "")))
                for i, o in enumerate(ret.get("offers") or [])],
        cancel_policy=str(ret.get("cancel_policy", "")),
        problems=[_problem(p, i, file) for i, p in enumerate(sup.get("problems") or [])],
        needs=[([str(m) for m in n["match"]], str(n["say"])) for n in data.get("needs") or []],
        calendar=data.get("calendar") or {}, handoff=data.get("handoff") or {}, compliance=data.get("compliance") or {},
        outbound_reason=str(data.get("outbound_reason", "")), pitch=str(data.get("pitch", "")).strip(), first_step=first_step,
        lines={str(k): [str(x) for x in (v if isinstance(v, list) else [v])] for k, v in (data.get("lines") or {}).items()},
        pronounce={str(k): str(v) for k, v in (data.get("pronounce") or {}).items()},
        emergencies=str(data.get("emergencies", "")), webhook=str(data.get("webhook") or ""), kind=str(data.get("kind") or ""), modes=[str(m) for m in data.get("modes") or ["sales", "support", "retention"]],
        knowledge=knowledge, path=file.parent)


def load_all(root: str | Path) -> dict[str, Business]:
    return {b.id: b for b in (load(f.parent) for f in sorted(Path(root).glob("*/business.yaml")))}


_FINAL = dict(zip("כמנפצ", "ךםןףץ", strict=True))
_PLAIN = {v: k for k, v in _FINAL.items()}


def fill(template: str, agent: str = FEM, customer: str | None = None, /, **values: Any) -> str:
    """ממלא תבנית טקסט: <זכר|נקבה> לסוכן, {זכר|נקבה|לא ידוע} ללקוח, ו-$שם לערכים."""
    end = "\0"                                             # כאן נגמרה מילה בלי הסיומת: "צריכ<|ה>" בלשון זכר הוא "צריך"
    text = re.sub(r"<([^<>|]*)\|([^<>|]*)>", lambda m: (m[1] if agent == MASC else m[2]) or end, template)

    def cust(m: re.Match) -> str:
        opts = m[1].split("|")
        if customer == FEM:
            return opts[1] or end
        if customer == MASC or len(opts) < 3:
            return opts[0] or end
        return opts[2] or end
    text = re.sub(r"\{([^{}]*\|[^{}]*)\}", cust, text)
    text = re.sub(rf"([כמנפצ]){end}(?![א-ת])", lambda m: _FINAL[m[1]], text).replace(end, "")
    text = re.sub(r"[ךםןףץ](?=[א-ת])", lambda m: _PLAIN[m[0]], text)
    for k in sorted(values, key=len, reverse=True):
        text = text.replace(f"${k}", str(values[k]))
    return text
