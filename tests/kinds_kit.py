"""עסק מכל סוג, מלא בתשובות לדוגמה של השאלון. ככה נראה עסק אמיתי אחרי שבעל העסק ענה על הכול."""

from __future__ import annotations

import tempfile
from functools import cache
from pathlib import Path

from sochen.brain.business import Business, load
from sochen.kinds import kinds
from sochen.server import editing, interview

HOURS = {d: "09:00-19:00" for d in ("ראשון", "שני", "שלישי", "רביעי", "חמישי")} | {"שישי": "09:00-13:00"}


def new(root, key):
    bid = editing.create(root, "", "העסק של דנה", "", key, "חברה לייעוץ ארגוני" if key == "other" else "")
    return bid, editing.values(root, bid)


def example(card, k):
    """מה שבעל עסק היה עונה: הדוגמה שמופיעה מתחת לשאלה."""
    match card["id"]:
        case "agent":
            return {"agent.name": "דניאל", "agent.voice": "daniel"}
        case "place":
            return {"area": k.area, "a": k.address}
        case "delivery":
            return {"ships": True, "fee": 30, "a": k.shipping}
        case "services":
            return {"products": [{**s, "on": True} for s in k.services]}
        case "hours":
            return {"calendar.hours": k.hours or HOURS, "calendar.capacity": k.capacity.get("eg"), "calendar.cancel_hours": 24}
        case "problems":
            return {"ids": [o[0] for o in card["fields"][0]["options"]]}
        case "person":
            return {"handoff.phone": "0541234567"}
    return {card["fields"][0]["key"]: card["eg"]}


@cache
def filled(key: str) -> Business:
    root, k = Path(tempfile.mkdtemp(prefix="sochen-kinds-")), kinds()[key]
    bid, data = new(root, key)
    for card in interview.cards(load(root / bid), data):
        data = interview.answer(data, card["id"], example(card, k))
    editing.save_values(root, bid, data)
    return load(root / bid)
