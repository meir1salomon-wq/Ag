"""חגי ישראל לפי הלוח העברי, מחושבים ולא מוקלדים: הסוכן לא קובע תור ביום כיפור ולא מתקשר ללקוח בערב פסח."""

from __future__ import annotations

from datetime import date, timedelta
from functools import lru_cache


def _elapsed(year: int) -> int:
    """ימים מתחילת הלוח עד ראש השנה, לפי מולד הלבנה ודחיות "לא אד"ו"."""
    months = (235 * year - 234) // 19
    day = 29 * months + (12084 + 13753 * months) // 25920
    return day + 1 if 3 * (day + 1) % 7 < 3 else day


def new_year(year: int) -> date:
    """א' בתשרי של שנה עברית, למשל 5787."""
    before, this, after = (_elapsed(y) for y in (year - 1, year, year + 1))
    late = 2 if after - this == 356 else 1 if this - before == 382 else 0
    return date.fromordinal(this + late - 1373427)


@lru_cache(maxsize=16)
def _days(civil: int) -> dict[date, str]:
    """ימי השבתון בשנה לועזית אחת."""
    first = new_year(civil + 3761)
    passover = first - timedelta(days=163)
    free = passover + timedelta(days=20)                       # ה' באייר, שנדחה או מוקדם כדי לא להיצמד לשבת
    free += timedelta(days={0: 1, 4: -1, 5: -2}.get(free.weekday(), 0))
    return {first: "ראש השנה", first + timedelta(days=1): "ראש השנה", first + timedelta(days=9): "יום כיפור",
            first + timedelta(days=14): "סוכות", first + timedelta(days=21): "שמחת תורה", passover: "פסח",
            passover + timedelta(days=6): "שביעי של פסח", passover + timedelta(days=50): "שבועות", free: "יום העצמאות"}


def holiday(d: date) -> str:
    """שם החג אם זה יום שבתון, אחרת ריק."""
    return _days(d.year).get(d, "")


def eve(d: date) -> str:
    """ערב חג: יום קצר, כמו שישי."""
    return "" if holiday(d) else holiday(d + timedelta(days=1))
