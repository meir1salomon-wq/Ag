"""מועדים פנויים, וניסוח שלהם כמו שאומרים בטלפון.

המודל לא מחשב תאריכים. הוא מקבל מועדים אמיתיים מוכנים בעברית, והקוד הוא שקובע.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from statistics import mode

from ..hebrew.holidays import eve, holiday
from ..hebrew.numbers import MASC, cardinal, clock, day_part
from ..hebrew.parse import When

DAY_NAMES = ["שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת", "ראשון"]     # לפי weekday()
_MONTHS = ["ינואר", "פברואר", "מרץ", "אפריל", "מאי", "יוני", "יולי", "אוגוסט", "ספטמבר", "אוקטובר", "נובמבר", "דצמבר"]


@dataclass(frozen=True)
class Slot:
    start: datetime
    minutes: int = 60

    @property
    def key(self) -> str:
        return self.start.isoformat(timespec="minutes")

    @classmethod
    def at(cls, key: str, minutes: int = 60) -> Slot:
        return cls(datetime.fromisoformat(key), minutes)


def day_phrase(d: date, today: date) -> str:
    delta = (d - today).days
    if delta == 0:
        return "היום"
    if delta == 1:
        return "מחר"
    if delta == 2:
        return "מחרתיים"
    day = "בשבת" if d.weekday() == 5 else f"ביום {DAY_NAMES[d.weekday()]}"
    return day if delta < 7 else f"{day}, {cardinal(d.day, MASC)} ב{_MONTHS[d.month - 1]}"


def phrase(slot: Slot, now: datetime, heard: When | None = None) -> str:
    """"מחר בעשר בבוקר", "ביום ראשון בחמש וחצי אחר הצהריים". מה שהרגע נאמר (``heard``) לא נאמר שוב: "ביום ראשון, אין בעיה. יש בשש"."""
    hour = f"ב{clock(slot.start.hour, slot.start.minute, with_part=not (heard and heard.part and not heard.window))}"
    return hour if heard and heard.day == slot.start.date() else f"{day_phrase(slot.start.date(), now.date())} {hour}"


def pair(a: Slot, b: Slot, now: datetime, heard: When | None = None) -> tuple[str, str]:
    """שני מועדים בלי חזרות: "ביום ראשון בשש" או "בשבע בערב", ולא "ביום ראשון... ביום ראשון"."""
    one, two = phrase(a, now, heard), phrase(b, now, heard)
    if a.start.date() != b.start.date():
        return one, two
    two = phrase(b, now, When(day=b.start.date(), part=heard.part if heard and not heard.window else None))
    part = day_part(a.start.hour)
    if part and part == day_part(b.start.hour) and one.endswith(part):
        one = one[: -len(part)].rstrip()
    return one, two


def confirm_phrase(slot: Slot, now: datetime) -> str:
    """ניסוח לאישור סופי, עם יום בשבוע גם כשאומרים "מחר"."""
    d = slot.start.date()
    base = day_phrase(d, now.date())
    if (d - now.date()).days in (0, 1, 2):
        base += f", יום {DAY_NAMES[d.weekday()]},"
    return f"{base} ב{clock(slot.start.hour, slot.start.minute)}"


def when_phrase(w: When, now: datetime) -> str:
    """בקשת זמן של לקוח, בניסוח שאפשר לחזור עליו: "מחר בערב", "ביום שני בעשר בבוקר", "בעוד שעתיים"."""
    if w.said.startswith("בעוד "):
        return w.said
    out = [w.said] if w.said else [w.name or day_phrase(w.day, now.date())] if w.day else ["בשבוע הבא"] if w.week_offset else []
    if w.hour is not None:
        out.append(f"ב{clock(w.hour, w.minute)}")
    elif w.window:
        out.append(w.window)
    elif w.part:
        out.append({4: "מוקדם בבוקר", 7: "בבוקר", 12: "בצהריים", 15: "אחר הצהריים", 17: "לקראת ערב", 18: "בערב", 20: "בלילה"}[w.part[0]])
    return " ".join(out)


def when_due(w: When, now: datetime) -> datetime:
    """מתי באמת להתקשר: השעה שביקשו, או תחילת חלק היום."""
    day = w.day or (now.date() + timedelta(days=7) if w.week_offset else now.date())
    if w.days and not w.day:
        day = next(d for i in range(1, 8) if (d := now.date() + timedelta(days=i)).weekday() in w.days)
    hour = w.hour if w.hour is not None else (w.part[0] if w.part else 10)
    if w.window and hour < 8:                                  # "לפני שתיים": משעה שכבר נעים להתקשר בה
        hour = 9
    due = datetime.combine(day, time(int(hour), w.minute or (30 if hour % 1 >= 0.5 else 0)))
    if due <= now and w.window and w.part and day == now.date() and now.hour + 1 < w.part[1]:
        return (now + timedelta(minutes=30)).replace(second=0, microsecond=0)
    if due <= now:
        due = now + timedelta(hours=2) if w.hour is None and not w.part else due + timedelta(days=1)
    return due.replace(second=0, microsecond=0)


_WEEK = ["ראשון", "שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת"]
_HOURS_Q = re.compile(r"שעות (?:ה)?(?:פתיחה|פעילות|עבודה|שלכם|שלהם)|(?:לגבי|מה(?: עם)?|מהן|על) ה?שעות(?: שלכם| שלהם| אצלכם)?\s*(?:[?.!,]|$)|באיז[וה] שעה (?:בבוקר |בערב |בדרך כלל )?(?:אתם |אתן )?(?:פתוחים|פותחים|נפתחים|מתחילים|סוגרים|מסיימים|עובדים)|(?:מתי|עד מתי|ממתי|באיזה שעות|באילו שעות|עד איז[וה] שעה|מאיז[וה] שעה|(?:עד|מ)שעה כמה) (?:אתם |אתן |הסטודיו |החנות |המקום |המשרד |זה )?(?:פתוח(?:ים|ות|ה)?|סגור(?:ים|ות|ה)?|פותח(?:ים|ות|ת)?|סוגר(?:ים|ות|ת)?|עובד(?:ים|ות)|זמינ(?:ים|ות)|פנוי(?:ים|ות))(?! ל(?:דבר|שיחה))|"
                      r"(?:פתוחים|פתוחות|סגורים|סגורות|עובדים|עובדות) (?:גם |רק )?(?:"
                      r"ב?(?:ה?יום|מחר(?:תיים)?|ימי|ימים|שעות|שעה|סוף|סופ[\"״']?ש|מוצאי|ערבי?|בוקר|בקרים|צהריים|אחר|לילה|לילות|חג|חגים|חול|ראשון|שני|שלישי|רביעי|חמישי|שישי|שבת|שבתות|פסח|סוכות|כיפור|פורים|חנוכה|שבועות|ראש)(?![א-ת])|עכשיו)|"
                      r"(?:יש|אפשר) (?:לכם )?(?:גם )?(?:שיעור|שיעורים|תורים|תור|אימונים|פגישות|להגיע|לבוא)(?: לכם| אצלכם| גם)* (?:ב)?(?:יום )?(?:שבת|בשבת|שישי|בשישי)")


_WHICH_HOUR = re.compile(r"(?<![א-ת])(?:איז[וה] שע(?:ה|ות)|מתי|כמה)(?![א-ת])|(?<![א-ת])ב?איז[וה] שע")
_EDGE = re.compile(r"^(?:ו|אז |אוקיי,? |היי,? |שלום,? |תגיד[יו]?,? )*(?:עד (?:מתי|איז[וה] שעה)|מתי (?:סוגרים|נסגר)|(ממתי|מאיז[וה] שעה|מתי (?:פותחים|נפתח)))")
_PART = re.compile(r"(?<![א-ת])ב(בוקר|צהריים|אחר הצהריים|ערב|לילה)(?![א-ת])")
_PARTS = {"בוקר": (0, 11), "צהריים": (12, 15), "אחר הצהריים": (14, 18), "ערב": (18, 23), "לילה": (21, 24)}
_PART_Q = re.compile(r"(?:יש|אפשר|פתוחים|עובדים|קיימים|מתקיימים)(?: לכם| אצלכם| גם)* (?:שיעור|שיעורים|אימון|אימונים|תורים|תור|פגישות|טיפולים|קבוצות|חוגים|קבלה|להגיע|לבוא)?(?: לכם| אצלכם| גם)* ?ב(?:בוקר|צהריים|אחר הצהריים|ערב|לילה)(?![א-ת])")


def _span(r: tuple[time, time]) -> str:
    return f"מ{clock(r[0].hour, r[0].minute)} עד {clock(r[1].hour, r[1].minute)}"


# "בשישי אתם עובדים?", כשהיום נאמר קודם
_DAY_FIRST = re.compile(r"(?<![א-ת])(?:היום|מחר|ב?(?:יום |ימי )?(?:ראשון|שני|שלישי|רביעי|חמישי|שישי|שבת)|בחג(?:ים)?) (?:אתם |אתן )(?:גם |כן )?(?:פתוחים|פתוחות|סגורים|סגורות|עובדים|עובדות)(?! (?:על|עם))")


def hours_answer(config: dict, question: str, now: datetime) -> str:
    """"אתם פתוחים בשישי?" — תשובה מתוך שעות הפעילות שהעסק הגדיר."""
    if not config.get("hours") or not (_HOURS_Q.search(question) or _DAY_FIRST.search(question) or _PART_Q.search(question)):
        return ""
    hours = {str(k): _parse_range(v) for k, v in config["hours"].items() if v}
    if feast := re.search(r"(?<![א-ת])[בה]{0,2}(ערבי? )?ה?חג(?:ים)?(?![א-ת])", question):
        eve_of = hours.get("שישי") or next(iter(hours.values()))
        return f"בערב חג אנחנו פתוחים {_span((eve_of[0], min(eve_of[1], time(13))))}." if feast[1] else "בחג אנחנו סגורים."
    if part := _PART.search(question):
        said = _part_answer(hours, part[1])
        return re.sub(r"^כן, ", "", said) if _WHICH_HOUR.search(question) else said
    m = re.search(r"(?<![א-ת])ב?(?:יום )?(ראשון|שני|שלישי|רביעי|חמישי|שישי|שבת)(?![א-ת])", question)
    day = m.group(1) if m else None
    near_day = ""
    if not day and (r := re.search(r"היום|עכשיו|מחר(?!תיים)", question)):
        day, near_day = DAY_NAMES[(now.date() + timedelta(days=r.group(0) == "מחר")).weekday()], "מחר" if r.group(0) == "מחר" else "היום"
        if r.group(0) == "עכשיו" and day in hours:            # "אתם פתוחים עכשיו?"
            a, b = hours[day]
            if a <= now.time() < b:
                return f"כן, אנחנו פתוחים עד {clock(b.hour, b.minute)}."
            if now.time() < a:
                return f"עוד לא, פותחים היום ב{clock(a.hour, a.minute)}."
    edge, today = _EDGE.match(question) if len(question.split()) <= 8 else None, DAY_NAMES[now.weekday()]
    if edge and not day and today in hours:                    # "עד איזו שעה אתם פתוחים?" שואל על היום. לא מקריאים לו את כל השבוע
        i = 0 if edge[1] else 1

        def at(d: str) -> str:
            return f"{'מ' if edge[1] else 'עד '}{clock(hours[d][i].hour, hours[d][i].minute)}"
        friday = f", ובשישי {at('שישי')}" if today not in ("שישי", "שבת") and "שישי" in hours and hours["שישי"][i] != hours[today][i] else ""
        return f"היום {at(today)}{friday}."
    if day in hours and edge:       # "עד מתי?", אחרי שכבר שמע את השעות של היום הזה
        t = hours[day][0 if edge[1] else 1]
        return f"{'מ' if edge[1] else 'עד '}{clock(t.hour, t.minute)}."
    if day in hours:
        return f"{near_day or _on(day)} אנחנו פתוחים {_span(hours[day])}."
    if day:                                                    # סגור. במקום כל השעות, היום הכי קרוב שכן פתוח
        order = _WEEK[_WEEK.index(day) + 1:] + _WEEK[:_WEEK.index(day)]
        near = "שישי" if day == "שבת" and "שישי" in hours else next(d for d in order if d in hours)
        return f"{near_day or _on(day)} אנחנו סגורים, ו{_on(near)} פתוחים {_span(hours[near])}."
    return hours_text(hours)


def _on(day: str) -> str:
    return "בשבת" if day == "שבת" else f"ביום {day}"


def _till(r: tuple[time, time], usual: tuple[time, time]) -> str:
    """רק מה ששונה מהיום הרגיל: "עד אחת בצהריים"."""
    end = clock(r[1].hour, r[1].minute, with_part=day_part(r[1].hour) != day_part(usual[1].hour))
    return f"עד {end}" if r[0] == usual[0] else _span(r)


def _part_answer(hours: dict[str, tuple[time, time]], part: str) -> str:
    """"יש לכם שיעורים בערב?": כן או לא, ועד מתי."""
    a, b = _PARTS[part]
    days = [d for d in _WEEK if d in hours and d != "שבת" and hours[d][0].hour < b and hours[d][1].hour > a]
    if not days:
        return f"לא, {hours_text(hours)}"
    edge = 0 if part == "בוקר" else 1
    groups: list[list[str]] = []
    for d in days:
        if groups and hours[groups[-1][-1]][edge] == hours[d][edge] and _WEEK.index(d) == _WEEK.index(groups[-1][-1]) + 1:
            groups[-1].append(d)
        else:
            groups.append([d])
    said = []
    for g in groups[:2]:
        t = hours[g[0]][edge]
        names = "בכל יום" if len(groups) == 1 and len(g) >= 5 else f"בימים {g[0]} עד {g[-1]}" if len(g) > 2 else f"בימים {g[0]} ו{g[1]}" if len(g) == 2 else f"ביום {g[0]}"
        said.append(f"{names} {'מ' if edge == 0 else 'עד '}{clock(t.hour, t.minute)}")
    return f"כן, {', ו'.join(said)}."


def hours_text(hours: dict[str, tuple[time, time]]) -> str:
    """כמו שאומרים בטלפון: "משמונה בבוקר עד תשע בערב, בחמישי עד שמונה, ובשישי עד אחת בצהריים"."""
    if all(d in hours for d in _WEEK[:5]):
        week = [hours[d] for d in _WEEK[:5]]
        usual = max(week, key=week.count)
        apart = [f"{_on(d).replace('ביום ', 'ב')} {_till(hours[d], usual)}" for d in _WEEK if d in hours and hours[d] != usual]
        if len(apart) <= 3:
            return "אנחנו פתוחים " + f"{_span(usual)}{'' if not apart else ', ' + ', '.join(apart[:-1]) + (', ' if len(apart) > 1 else '') + 'ו' + apart[-1]}."
    groups: list[list[str]] = []
    for d in _WEEK:
        if d not in hours:
            continue
        if groups and hours[groups[-1][-1]] == hours[d] and _WEEK.index(d) == _WEEK.index(groups[-1][-1]) + 1:
            groups[-1].append(d)
        else:
            groups.append([d])
    parts = []
    for g in groups:
        days = f"בימים {g[0]} עד {g[-1]}" if len(g) > 2 else f"בימים {g[0]} ו{g[1]}" if len(g) == 2 else "בשבת" if g[0] == "שבת" else f"ביום {g[0]}"
        parts.append(f"{days} {_span(hours[g[0]])}")
    return "אנחנו פתוחים " + (", ".join(parts[:-1]) + f", ו{parts[-1]}" if len(parts) > 1 else parts[0]) + "."


def _parse_range(text: str) -> tuple[time, time]:
    a, b = (x.strip() for x in str(text).split("-"))
    return time.fromisoformat(a.zfill(5)), time.fromisoformat(b.zfill(5))


def day_hours(hours: dict[str, tuple[time, time]], d: date) -> tuple[time, time] | None:
    """שעות הפעילות בתאריך מסוים. בחג סגור, ובערב חג כמו ביום שישי."""
    if holiday(d):
        return None
    usual = hours.get(DAY_NAMES[d.weekday()])
    if not eve(d) or not usual or d.weekday() in (4, 5):
        return usual
    short = hours.get("שישי") or (usual[0], time(13))
    return (max(usual[0], short[0]), min(usual[1], short[1]))


def is_open(hours: dict[str, str], now: datetime) -> bool:
    r = day_hours({str(k): _parse_range(v) for k, v in hours.items() if v}, now.date())
    return bool(r and r[0] <= now.time() < r[1])


def next_open(hours: dict[str, str], now: datetime) -> str:
    """מתי פותחים שוב: "מחר בשמונה בבוקר". כשפתוח עכשיו, הפתיחה הבאה אחרי היום."""
    week = {str(k): _parse_range(v) for k, v in hours.items() if v}
    for i in range(14):
        d = now.date() + timedelta(days=i)
        if (r := day_hours(week, d)) and (start := datetime.combine(d, r[0], now.tzinfo)) > now:
            return phrase(Slot(start), now)
    return ""


class Calendar:
    """שעות פעילות מתוך business.yaml, פחות מה שכבר נקבע."""

    def __init__(self, config: dict, taken: Iterable[str | tuple[str, int, int]] = (), need: int = 1):
        """``taken``: מה כבר נקבע, כ-(מתי, לכמה דקות, כמה מקומות). ``every`` ביומן: כל כמה דקות אפשר להתחיל."""
        self.need = need                                      # כמה מקומות צריך באותה שעה
        self.what = str(config.get("what", "פגישה"))
        self.minutes = int(config.get("minutes", 60))
        self.every = int(config.get("every") or self.minutes)
        self.lead = timedelta(hours=float(config.get("lead_hours", 3)))
        self.days = int(config.get("days_ahead", 10))
        self.capacity = int(config.get("capacity", 1))
        self.hours = {str(k): _parse_range(v) for k, v in (config.get("hours") or {}).items() if v}
        self.holidays = bool(config.get("closed_on_holidays", True))
        self.closed = {str(d) for d in config.get("closed_dates") or []}
        self.booked: list[tuple[datetime, datetime, int]] = []
        for x in taken or ():
            key, minutes, places = (x, 0, 1) if isinstance(x, str) else x
            start = datetime.fromisoformat(key)
            self.booked.append((start, start + timedelta(minutes=minutes or self.minutes), places))

    def load(self, start: datetime) -> int:
        """כמה מקומות תפוסים בזמן הזה, ברגע העמוס ביותר. כולל מי שהתחיל קודם ועוד לא סיים."""
        end = start + timedelta(minutes=self.minutes)
        moments = [start, *(a for a, _, _ in self.booked if start < a < end)]
        return max(sum(n for a, b, n in self.booked if a <= t < b) for t in moments)

    def likely(self, when: When | None) -> When | None:
        """"מחר בשמונה" במסעדה שנפתחת בצהריים הוא שמונה בערב, ו"בשבע וחצי" במוסך הוא שבע וחצי בבוקר."""
        if when and when.hour is not None and (when.guess or when.hour < 12 and not when.part):
            days = [r for name, r in self.hours.items() if not when.day or DAY_NAMES[when.day.weekday()] == name]
            other = when.hour - 12 if when.guess else when.hour + 12
            if not any(a.hour <= when.hour < b.hour for a, b in days) and any(a <= time(other, when.minute) < b for a, b in days):
                when.hour = other
        if when and when.window and when.guess and when.part:      # "אחרי שמונה" במסעדה שנפתחת בצהריים, או במספרה שנפתחת בתשע, הוא שמונה בערב
            a, b = when.part
            days = [r for name, r in self.hours.items() if not when.day or DAY_NAMES[when.day.weekday()] == name] or list(self.hours.values())
            opens, closes = mode(x.hour for x, _ in days), mode(x.hour for _, x in days)      # היום הרגיל, ולא יום שישי
            if b >= 24:                                          # גם כשפתוח בשמונה בבוקר: מה שאחרי שמונה בערב הוא אחרי שמונה בכל מקרה
                late = a < 12 and (int(a) <= opens or closes > int(a) + 12)
            else:
                late = b <= opens + 0.02 and closes > (a or b - 1) + 12
            if late:
                when.part = (a + 12 if a else 0, b if b >= 24 else b + 12)
        return when

    def covers(self, now: datetime, when: When) -> bool:
        """האם אנחנו בכלל עובדים בזמן הזה. "כבר תפוס" ו"אנחנו סגורים" הן שתי תשובות שונות."""
        if when.hour is None:
            return any(when.matches(s.start) for s in self.free(now, full=True))
        at = time(when.hour, when.minute)
        days = [now.date() + timedelta(days=i) for i in range(self.days + 1)]
        return any(when.matches(datetime.combine(d, at)) and (r := self._open(d)) and r[0] <= at < r[1] for d in days)

    def starts(self, now: datetime, when: When) -> bool:
        """האם מתחילים כאן תור בדקה הזאת. "בשמונה", כשהתורים הם בשבע וחצי ובשמונה וחצי, הוא לא "תפוס"."""
        return when.hour is None or any(when.matches(s.start) for s in self.free(now, full=True))

    def _open(self, d: date) -> tuple[time, time] | None:
        if d.isoformat() in self.closed:
            return None
        return day_hours(self.hours, d) if self.holidays else self.hours.get(DAY_NAMES[d.weekday()])

    def reaches(self, now: datetime, d: date) -> bool:
        """האם היומן כבר פתוח לתאריך הזה."""
        return d <= now.date() + timedelta(days=self.days)

    def free(self, now: datetime, full: bool = False) -> list[Slot]:
        """המועדים הפנויים. ``full``: גם מה שכבר תפוס או קרוב מדי."""
        out, first = [], now + self.lead
        for i in range(self.days + 1):
            d = now.date() + timedelta(days=i)
            if not (rng := self._open(d)):
                continue
            t, end = datetime.combine(d, rng[0]), datetime.combine(d, rng[1])
            while t + timedelta(minutes=self.minutes) <= end:
                s = Slot(t, self.minutes)
                if full or t >= first and self.load(t) + self.need <= self.capacity:
                    out.append(s)
                t += timedelta(minutes=self.every)
        return out

    def _instead(self, free: list[Slot], when: When) -> list[Slot]:
        """"שישי בערב", כשסגור או מלא: הכי קרוב באותו יום, ואותן השעות ביום הכי קרוב אחר."""
        low, high = when.part or (0, 24)
        at = {s: s.start.hour + s.start.minute / 60 for s in free}
        near = sorted(free, key=lambda s: (max(low - at[s], at[s] - high, 0), s.start))
        same = [s for s in near if s.start.date() == when.day]
        fits = sorted((s for s in free if When(part=when.part, days=when.days, never=when.never).matches(s.start)),
                      key=lambda s: (abs((s.start.date() - when.day).days) if when.day else 0, s.start))
        return sorted(list(dict.fromkeys([*same[:1], *fits[:1], *near]))[:2], key=lambda s: s.start)

    def suggest(self, now: datetime, when: When | None = None, exclude: set[str] = frozenset()) -> list[Slot]:
        """שני מועדים שונים זה מזה (יום או חלק יום אחר), קרובים ככל האפשר למה שהלקוח ביקש."""
        free = [s for s in self.free(now) if s.key not in exclude]
        if when:
            exact = [s for s in free if when.matches(s.start)]
            if when.hour is not None and exact:
                return exact[:1]
            if when.hour is not None:      # השעה תפוסה: הכי קרוב באותו יום, ואם אין אז בכל יום
                same = [s for s in free if not when.day or s.start.date() == when.day] or free
                target = when.hour * 60 + when.minute
                near = sorted(same, key=lambda s: (abs(s.start.hour * 60 + s.start.minute - target), s.start))[:2]
                return sorted(near, key=lambda s: s.start)
            if when.week_offset:
                sunday = now.date() + timedelta(days=(6 - now.weekday()) % 7 or 7)
                exact = [s for s in exact if s.start.date() >= sunday]
            if when.part and not exact:
                return self._instead(free, when)
            free = exact or [s for s in free if when.day and s.start.date() >= when.day] or free
        if not free:
            return []
        first = free[len([s for s in free if s.start.date() == free[0].start.date()]) // 3] if not when else free[0]
        for s in free:
            if s.start > first.start and (when and when.day or s.start.date() != first.start.date()) \
                    and day_part(s.start.hour) != day_part(first.start.hour):
                return [first, s]
        rest = [s for s in free if s.start > first.start + timedelta(hours=2)] or [s for s in free if s != first]
        return [first, rest[0]] if rest else [first]
