"""שיחות שלמות, כמו בחיים, אצל עסק מכל סוג. כל תשובה נקראה פעם אחת ונמצאה טובה, ומה שהיה בה נשמר ב-tests/calls.

נשמר התוכן ולא הניסוח: מחירים, מה שבעל העסק כתב, מה נשאל, מה נרשם. כך אפשר לשפר משפטים בלי לשבור כלום,
ואי אפשר לאבד תשובה בלי לדעת. אחרי שינוי שקראתם ואהבתם: ``python tests/calls_kit.py`` כותב הכול מחדש, ו-git מראה מה השתנה.
"""

from __future__ import annotations

import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).parent
CALLS = HERE / "calls"
if __name__ == "__main__":
    sys.path[:0] = [str(HERE), str(HERE.parent)]

from conftest import Call  # noqa: E402
from kinds_kit import filled, new  # noqa: E402

from sochen.brain.business import Business, load  # noqa: E402

MODEL = "(המודל)"
_ASKS = {"name": "שם", "phone": "טלפון", "phone_ok": "המספר נכון?", "slot": "מועד", "callback": "מתי לחזור", "service": "איזה שירות", "people": "כמה אנשים",
         "delivery": "איסוף או משלוח", "address": "כתובת", "order_ok": "ההזמנה נכונה?"}


def business(name: str) -> Business:
    """"vet" הוא וטרינר שמילא את כל השאלון. "vet חדש" עוד לא מילא כלום."""
    kind, _, bare = name.partition(" ")
    if not bare:
        return filled(kind)
    root = Path(tempfile.mkdtemp(prefix="sochen-calls-"))
    return load(root / new(root, kind)[0])


def written(b: Business) -> list[str]:
    texts = [*(x for p in b.products for x in (p.details, p.benefit)), *(a for _, a in b.faq), *b.policies, *(say for _, say in b.needs), *b.arguments.values(),
             b.cancel_policy, b.emergencies, b.pitch, *(o.say for o in b.offers)]
    out = [x.strip(" .!") for t in texts if t for x in re.split(r"(?<=[.!?])\s+", str(t))]
    return [x for x in dict.fromkeys(out) if len(x.split()) >= 2]


def content(c: Call, reply: str, before: dict) -> str:
    """מה היה בתשובה: "120 ₪ · לק ג'ל מחזיק בדרך כלל · שואל: מועד"."""
    s, d = c.s, c.c.director
    said = [x for x in written(c.c.b) if d.fill(x) in reply]
    out = [MODEL] * (MODEL in reply) + re.findall(r"[\d,]*\d ₪", reply) + [" ".join(x.split()[:5]) for x in said]
    if s.tries.get("unknown") == s.turn:
        out.append("אברר")
    if s.booked and str(s.booked.key) != before["booked"]:
        out.append(f"נקבע {s.booked.key}")
    if len(s.asked) > before["asked"] and "?" in reply:
        out.append(f"שואל: {s.asked[-1].rstrip('?')}")
    elif s.waiting:
        out.append(f"שואל: {_ASKS.get(s.waiting, s.waiting)}")
    if c.plan and c.plan.end:
        out.append("סוף")
    return " · ".join(dict.fromkeys(out)) or "-"


def replay(name: str, said: list[str]) -> list[tuple[str, str, str]]:
    """(מה הלקוח אמר, מה היה בתשובה, התשובה עצמה)."""
    c, out = Call(business(name), *[MODEL] * 60), []
    for text in said:
        before = {"booked": str(c.s.booked.key) if c.s.booked else "", "asked": len(c.s.asked)}
        reply = c.talk(text)
        out.append((text, content(c, reply, before), reply))
        if c.plan and c.plan.end:
            break
    kinds = [t["kind"] for t in c.store.tickets(c.c.b.id)]
    out.append(("", f"נרשם: {', '.join(kinds)}" if kinds else "", ""))
    return out


def read(path: Path) -> list[tuple[str, list[tuple[str, str]]]]:
    """[(סוג העסק, [(מה הלקוח אמר, מה אמור להיות בתשובה)])]"""
    calls = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("== "):
            calls.append((line[3:].strip(), []))
        elif line.startswith("   ") and calls:
            text, _ = calls[-1][1][-1] if calls[-1][1] else ("", "")
            if line.strip().startswith("נרשם:") and calls[-1][1] and calls[-1][1][-1][1]:
                calls[-1][1].append(("", line.strip()))
            else:
                calls[-1][1][-1] = (text, line.strip())
        elif line.strip() and not line.startswith("#"):
            calls[-1][1].append((line.strip(), ""))
    return calls


def write(path: Path) -> None:
    out = []
    for name, turns in read(path):
        out.append(f"== {name}")
        for text, now, _ in replay(name, [t for t, _ in turns if t]):
            out += ([text] if text else []) + ([f"   {now}"] if now else [])
        out.append("")
    path.write_text("\n".join(out), encoding="utf-8")


if __name__ == "__main__":
    for p in [CALLS / f"{x}.txt" for x in sys.argv[1:]] or sorted(CALLS.glob("*.txt")):
        write(p)
        print(p.name)
