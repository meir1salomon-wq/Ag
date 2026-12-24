"""הבמאי: מחליט מה הסוכן עושה עכשיו.

כל תור עובר כאן לפני מודל השפה. הבמאי מזהה מה קרה, מבצע פעולות אמיתיות (קביעת פגישה, הסרה מרשימה,
פתיחת פנייה), ומחזיר תוכנית: משפט מוכן כשהמהלך צפוי או כשאסור לטעות, והנחיה קצרה למודל כשהשיחה חופשית.
"""

from __future__ import annotations

import copy
import random
import re
from datetime import datetime
from typing import Any

from ..hebrew import gender as gender_mod
from ..hebrew.names import name_gender
from ..hebrew.numbers import FEM, MASC
from ..hebrew.parse import find_email, find_name, find_phone, find_when
from ..hebrew.patterns import rx
from . import sense, signals
from .business import Business, _num, fill
from .calendar import Calendar, hours_answer, is_open, phrase
from .knowledge import Knowledge, stem, tokens
from .plan import Note, Plan
from .playbook import LINES, STAGES
from .skills.details import Details
from .skills.retention import Retention
from .skills.sales import Sales
from .skills.support import Support
from .state import State

_START = {"sales": "discover", "retention": "reason", "support": "identify"}
_AVAILABLE = rx(r"(?:יכולה?|פנויה?|מגיעה?|נוח לי|מסתדר לי|מתאים לי|אפשרי לי) (?:[א-ת]+ )?(?:רק |לי )?(?:ב|אחרי|אחה)|רק (?:ב|אחרי )(?:בקרים|בוקר|ערב|ערבים|צהריים|יום|ימי|סוף|אמצע|ה?עבודה)")


class Director(Details, Sales, Retention, Support):
    def __init__(self, business: Business, store: Any, call_id: str, direction: str = "inbound", mode: str = "auto",
                 now=datetime.now, seed: int | None = None):
        self.b, self.store, self.call_id, self.direction, self.now = business, store, call_id, direction, now
        self.know = Knowledge(business.facts(), [(q, a) for q, a in business.faq])
        self.rng = random.Random(seed if seed is not None else call_id)
        self.s = State(mode="" if mode == "auto" else mode)
        if direction == "outbound" and not self.s.mode:
            self.s.mode = "sales"
        self.last_reply = ""
        self.reason = ""                                    # למה מתקשרים ללקוח הזה, אם זה לא הסיבה הקבועה של העסק
        self.said: list[str] = []
        self._used: dict[str, int] = {}
        self._given: set[str] = set()                       # פרטים שהלקוח מסר בתור הזה
        self._turn: tuple[str, set[str], State, dict] | None = None      # נקודת החזרה, אם המודל הבין אחרת

    # ------------------------------------------------------------ עזרים

    def _pick(self, key: str, options: list[str]) -> str:
        """כשיש כמה ניסוחים הם מתחלפים, כדי שהסוכן לא יחזור על עצמו."""
        i = self._used.get(key, self.rng.randrange(len(options)) if len(options) > 1 else 0)
        self._used[key] = i + 1
        return options[i % len(options)]

    def line(self, key: str, **kw: Any) -> str:
        """משפט מוכן, מתוך השורות של העסק או מתוך ספר השיחה הכללי."""
        options = self.b.lines.get(key) or LINES[key]
        return self.fill(self._pick(key, [options] if isinstance(options, str) else options), **kw)

    def fill(self, text: str, **kw: Any) -> str:
        cheap = self.b.cheapest
        base = {"business": self.b.name, "agent": self.b.agent.name, "name": self.s.name or "",
                "cheapest": f"{cheap.name} ב-{cheap.price:g} ₪" if cheap and cheap.price else (cheap.name if cheap else "האפשרות הבסיסית")}
        return " ".join(fill(text, self.b.agent.gender, self.s.address, **{**base, **kw}).split())

    def act(self, kind: str, **data: Any) -> None:
        self.s.actions.append({"kind": kind, **data})

    def calendar(self) -> Calendar:
        return Calendar(self.b.calendar, self.store.taken(self.b.id))

    @staticmethod
    def _means(text: str, word: str, verdict: bool | None = None) -> bool:
        """האם הלקוח אמר את זה: "כן" ו"לא" לפי המשמעות, וכל ביטוי אחר לפי שורשי המילים, בלי שלילה לפניו."""
        if word in ("כן", "לא"):
            return verdict is (word == "כן")
        have = [stem(w) for w in re.findall(r"[א-ת]+|\.", text)]
        want = [stem(w) for w in re.findall(r"[א-ת]+", word)]
        for i in range(len(have) - len(want) + 1):
            if have[i:i + len(want)] == want:
                return not (i and have[i - 1] == "לא" and want[0] != "לא")
        return False

    def focus(self, text: str) -> None:
        """על איזה מוצר מדברים. רק כשהוזכר אחד מהם, לא כשהוצגה רשימה."""
        words = set(tokens(text))
        named = [p for p in self.b.products if (t := set(tokens(p.name))) and t <= words]
        named = [p for p in named if not any(set(tokens(p.name)) < set(tokens(o.name)) for o in named)]
        if len(named) == 1:
            self.s.focus = named[0].id

    def _needs(self, text: str) -> list[str]:
        """מה שהעסק רוצה שלקוח כזה ישמע: "הגב שלי הרוס" ← איך השירות עוזר לגב."""
        return [say for match, say in self.b.needs if any(self._means(text, m) for m in match)][:2]

    def _why(self) -> str:
        """למה מתקשרים: הסיבה של השיחה הזאת, ואם לא נכתבה אז הסיבה הקבועה של העסק."""
        reason = (self.reason or self.b.outbound_reason).strip()
        return reason if not reason or reason[-1] in ".!?" else f"{reason}."

    def _lead(self, status: str, notes: str = "") -> None:
        s = self.s
        interest = s.topic or "; ".join(a for _, a in s.learned)
        self.store.save_lead(self.b.id, self.call_id, self.now(), phone=s.phone, name=s.name, email=s.email,
                             status=status, interest=interest[:300], notes=notes)

    # ------------------------------------------------------------ פתיחה

    def opening(self, previous: dict | None = None) -> str:
        s = self.s
        out = self.direction == "outbound"
        notice = self.line("notice_outbound" if out else "notice_inbound") if self.b.compliance.get("recording", True) else ""
        notice = f" {notice}" if notice else ""
        if out:
            return self.line("greeting_outbound_named" if s.name else "greeting_outbound", notice=notice, reason=self._why(), name=(s.name or "").split(" ")[0])
        if previous and previous.get("name"):
            s.name = s.name or previous["name"]
            s.gender = s.gender or previous.get("gender") or name_gender(previous["name"])
            return self.line("greeting_returning", notice=notice, name=previous["name"].split()[0])
        return self.line("greeting_inbound", notice=notice)

    # ------------------------------------------------------------ תור

    def plan(self, text: str) -> Plan:
        s = self.s
        s.turn += 1
        self.said.append(text)
        self.focus(self.last_reply)
        self.focus(text)
        sig = signals.detect(text)
        self._learn(text, sig)
        self._turn = text, sig, copy.deepcopy(s), dict(self._used)
        return self._next_move(text, sig)

    def _next_move(self, text: str, sig: set[str]) -> Plan:
        s = self.s
        plan = self._must(text, sig)
        if not plan and s.waiting:
            plan = self._collect(text, sig)
        plan = plan or self._parting(text, sig) or self._feelings(text, sig) or self._volunteered(text, sig)
        if not plan:
            self._route(sig, text)
            handler = {"sales": self._sales, "retention": self._retention, "support": self._support}.get(s.mode, self._chat)
            plan = handler(text, sig)
        plan.filler = self._filler(sig)
        return plan

    def understood(self, word: str) -> Plan | None:
        """המודל אמר מה הלקוח עשה. אם הכללים פספסו את זה, חוזרים לנקודה שלפני ההחלטה ומחליטים מחדש.

        None כשאין הבדל, ואז ממשיכים בתשובה שהמודל כבר התחיל לנסח.
        """
        if not self._turn:
            return None
        text, sig, before, used = self._turn
        new = sense.apply(word, sig)
        if new == sig or len(self.s.actions) != len(before.actions):
            return None
        after, spent = self.s, self._used
        self.s, self._used = copy.deepcopy(before), dict(used)
        plan = self._next_move(text, new)
        if not (plan.scripted or plan.end) and new - sig <= {"question"} and not plan.facts and not plan.price:
            self.s, self._used = after, spent                # שאלה שאין עליה מידע: אין מה להחליף
            return None
        plan.sense = False
        return plan

    def _learn(self, text: str, sig: set[str]) -> None:
        s = self.s
        self._given = set()
        if (g := gender_mod.detect(text)):
            s.gender = g
        ph = find_phone(text)
        if ph and s.waiting != "phone_ok":
            if ph != s.phone:
                self._given.add("phone")
            s.phone, s.phone_confirmed = ph, False
        if (em := find_email(text)):
            s.email = em
        # "דנה כהן, אפס חמש ארבע...": שם וטלפון ביחד, גם אם לא שאלנו עליהם
        named = re.split(r"\d|(?<![א-ת])אפס(?![א-ת])", text)[0] if ph else text
        if (nm := find_name(named, asked=(s.waiting in ("name", "phone") or bool(ph)) and not s.name)):
            if nm != s.name:
                self._given.add("name")
            s.name = nm
            s.gender = s.gender or name_gender(nm)
        if s.asked and s.stage == "discover" and len(text.split()) >= 2 and "question" not in sig \
                and not any(k.startswith("obj:") for k in sig) and len(s.learned) < len(s.asked):
            s.learned.append((s.asked[-1], text.strip()))
        if not s.topic and len(text.split()) >= 4 and not (sig & {"greeting_only", "who_is_this", "where_number"}):
            s.topic = text.strip()[:160]
        if self.b.goal == "book" and _AVAILABLE.search(text) and (when := find_when(text, self.now())):
            self._prefer(when)                               # "אני יכולה רק בערבים" נאמר מוקדם, ויעזור כשנציע מועד

    def _must(self, text: str, sig: set[str]) -> Plan | None:
        """מצבים שבהם אין מקום לשיקול דעת של מודל."""
        s = self.s
        if "voicemail" in sig and s.turn <= 2:
            s.outcome = "voicemail"
            return Plan(scripted=self.line("voicemail", reason=self._why()) if self.direction == "outbound" else self.line("goodbye"), end=True)
        if "opt_out" in sig:
            return self._opt_out()
        if "emergency" in sig and self.b.emergencies:
            self.act("emergency")
            return Plan(scripted=self.line("emergency", extra=self.b.emergencies))
        if "wrong_number" in sig and s.turn <= 3:
            s.outcome = "wrong_number"
            return Plan(scripted=self.line("wrong_number"), end=True)
        if "minor" in sig and s.mode in ("", "sales"):
            s.outcome = "minor"
            return Plan(scripted=self.line("minor"), end=True)
        if "card_details" in sig:
            return Plan(scripted=self.line("card_details"))
        if "hold" in sig:
            return Plan(scripted=self.line("hold"), wait=45.0)
        if "want_human" in sig:
            return self._handoff()
        if "where_number" in sig and s.turn <= 6:
            s.waiting = "keep_number"
            source = self._why() if self.direction == "outbound" else "המספר מופיע אצלי כי השיחה הגיעה ממנו."
            return Plan(scripted=self.line("where_number", source=source))
        if "repeat" in sig and self.last_reply and not (sig & {"cancel", "problem", "buy"}):
            return Plan(scripted=self.last_reply)
        if "ask_bot" in sig:
            return self._disclose()
        return None

    def _parting(self, text: str, sig: set[str]) -> Plan | None:
        s = self.s
        if sig & {"cancel", "problem", "buy"}:
            return None
        if "bye" in sig and "question" not in sig or "leaving" in sig:
            return self._goodbye()
        closing = "no" in sig or "yes" in sig or not sig - {"mood:happy"}
        if s.stage in ("wrap", "solved") and closing and len(text.split()) <= 6 and signals.fixed(text) is not False:
            return self._goodbye()
        return None

    def _feelings(self, text: str, sig: set[str]) -> Plan | None:
        """לקוח שמגיע כועס בלי לומר על מה. קודם מכירים בזה, ורק אז שואלים."""
        s = self.s
        if "mood:angry" not in sig or s.tries.get("calm") or sig & {"cancel", "billing"} or s.problem or self._find_problem(text):
            return None
        s.tries["calm"] = 1
        if not s.mode or s.mode == "service":
            s.mode = "support" if self.b.problems and "support" in self.b.modes else "service"
            s.stage = _START.get(s.mode, "answer")
        return Plan(scripted=self.line("calm"))

    def _volunteered(self, text: str, sig: set[str]) -> Plan | None:
        """הלקוח מסר שם וטלפון בלי שביקשו. זה רצון להתקדם, ולא דבר שמתעלמים ממנו."""
        s = self.s
        if "phone" not in self._given or "sales" not in self.b.modes or s.mode not in ("", "sales", "service") \
                or sense.clear(sig) or "question" in sig or s.booked or s.actions:
            return None
        s.mode = "sales"
        plan = self._close(text, sig)
        plan.scripted = f"{self._noted()} {plan.scripted}"
        return plan

    def _noted(self) -> str:
        return self.line("got_details_named", name=self.s.name.split()[0]) if self.s.name else self.line("got_details")

    def _route(self, sig: set[str], text: str) -> None:
        """סוג השיחה נקבע ממה שהלקוח אומר, ויכול להשתנות באמצע."""
        s, m = self.s, self.b.modes
        interested = bool(sig & {"buy", "price_question", "what_offer", "discount", "best_value", "advice"} or any(k.startswith("obj:") for k in sig)
                          or self._wants(text) or self._needs(text))
        trouble = "support" in m and (sig & {"problem", "billing"} and (self.b.problems or sig & {"billing", "existing"}))
        # מתעניין שמתאר תקלה אצל הספק הנוכחי שלו הוא עדיין מתעניין
        committed = s.mode == "sales" and (s.closes or s.pitched or s.objections or s.learned) and "existing" not in sig
        new = None
        if "cancel" in sig:
            new = "retention"
        elif trouble and s.mode != "retention" and not committed:
            new = "support"
        elif "sales" in m and "buy" in sig and s.stage in ("solved", "wrap", "kept"):
            s.mode, s.stage = "sales", "close"                    # התקלה נפתרה, ואגב כך הלקוח קונה
        elif "sales" in m and interested and "existing" not in sig and (s.mode in ("", "service") or s.mode == "support" and not s.problem):
            new = "sales"
        if new and new != s.mode:
            s.mode, s.waiting, s.stage = new, None, _START[new]
            if new == "retention" and "retention" not in m:       # העסק לא מציע שימור: פשוט רושמים את הבקשה
                s.stage = "process"
        elif not s.mode:
            s.mode = "service"
        if s.stage == "open":
            s.stage = _START.get(s.mode, "answer")

    # ------------------------------------------------------------ נציג אנושי, גילוי, פרידה

    def _opt_out(self) -> Plan:
        s = self.s
        if s.phone:
            self.store.block(s.phone, "בקשת הלקוח", self.now())
        self.act("do_not_call", phone=s.phone)
        s.outcome = "opt_out"
        return Plan(scripted=self.line("opt_out"), end=True)

    def _handoff(self) -> Plan:
        s, h = self.s, self.b.handoff
        hours = str(h.get("hours_text", "")) or "אבל אפשר לקבוע שיחזרו אליך"
        if h.get("phone") and self._handoff_open() and not s.tries.get("transfer"):
            self.act("transfer", to=str(h["phone"]))
            s.outcome = "transferred"
            self._lead("הועבר לנציג")
            return Plan(scripted=self.line("transfer_now"), end=True, transfer=True)
        if not s.did("ticket"):
            self.act("ticket", topic="בקשה לנציג אנושי")
            self.store.open_ticket(self.b.id, "callback", "לקוח ביקש נציג אנושי", s.topic, self.call_id, self.now(), s.name, s.phone)
        s.outcome = s.outcome or "callback"
        if s.phone:
            s.stage = "wrap"
            self._lead("ממתין לחזרה")
            return Plan(scripted=f"{self.line('transfer_later_known', hours=hours)} {self.line('anything_else')}")
        s.waiting = "phone"
        s.tries["phone"] = s.tries.get("phone", 0) + 1
        return Plan(scripted=self.line("transfer_later", hours=hours))

    def transfer_failed(self) -> Plan:
        """הנציג לא ענה. הלקוח לא נשאר תלוי באוויר: נפתחת פנייה, והשיחה ממשיכה."""
        s = self.s
        s.tries["transfer"] = 1
        s.actions = [a for a in s.actions if a["kind"] != "transfer"]
        s.outcome = "callback"
        self.act("ticket", topic="בקשה לנציג אנושי")
        self.store.open_ticket(self.b.id, "callback", "נציג לא ענה להעברה. לחזור ללקוח", s.topic, self.call_id, self.now(), s.name, s.phone)
        self._lead("ממתין לחזרה")
        if s.phone:
            s.stage, s.waiting = "wrap", None
            return Plan(scripted=self.line("transfer_failed"))
        s.waiting = "phone"
        s.tries["phone"] = s.tries.get("phone", 0) + 1
        return Plan(scripted=self.line("transfer_failed_ask"))

    def _handoff_open(self) -> bool:
        hours = self.b.handoff.get("hours")
        return not hours or is_open(hours, self.now())

    def _disclose(self) -> Plan:
        """לשאלה "את רובוט?" עונים אמת, מיד, ובמשפט קבוע. ואז חוזרים לשאלה שעמדה באוויר."""
        s = self.s
        s.disclosed_bot += 1
        if s.disclosed_bot > 1:
            return Plan(scripted=self.line("bot_yes_again"))
        last = re.split(r"(?<=[.!?])\s+", self.last_reply.strip())[-1] if self.last_reply else ""
        back = last if last.endswith("?") else self.line("how_help")
        back = re.sub(r"^(?:אז|מעולה|הבנתי|רק כדי לוודא|ו(?=מה|על))[, ]*", "", back)
        return Plan(scripted=f"{self.line('bot_yes')} אז {back}")

    def _goodbye(self) -> Plan:
        s = self.s
        if not s.phone and s.tries.get("phone", 0) < 1 and (s.booked or s.owed):
            s.waiting, s.tries["phone"] = "phone", 1
            return Plan(scripted=self.line("ask_phone_owed" if not s.booked else "ask_phone_reminder" if self.b.calendar.get("reminder") else "ask_phone_contact"))
        if s.booked:
            return Plan(scripted=self.line("goodbye_booked", slot=phrase(s.booked, self.now())), end=True)
        return Plan(scripted=self.line("goodbye"), end=True)

    def nudge(self) -> str:
        """השארנו ללקוח מקום לדבר, והוא מחכה לנו. ממשיכים בשאלה אחת שמקדמת."""
        s = self.s
        if s.mode == "sales" and not s.booked and s.stage in ("discover", "match", "close"):
            return self._next_question("")
        return self.line("anything_else")

    # ------------------------------------------------------------ שיחה חופשית

    def _chat(self, text: str, sig: set[str]) -> Plan:
        """שאלות ושיחה רגילה. שאלה של מי שעוד לא לקוח היא תחילתה של מכירה."""
        s = self.s
        if s.turn <= 2 and ("greeting_only" in sig or "who_is_this" in sig):
            who = f"{self.line('introduce')} " if "who_is_this" in sig else "היי. "
            return Plan(scripted=who + self.line("how_help"))
        fresh = s.mode == "service" and s.stage == "answer" and not s.asked and "existing" not in sig and not s.actions
        answer = self._known_answer(text, sig)
        if fresh and "sales" in self.b.modes and self.b.discovery and "question" in sig:
            q = self.fill(self.b.discovery[0])
            s.asked.append(self.b.discovery[0])
            s.mode, s.stage = "sales", "discover"
            if answer:
                return Plan(scripted=f"{answer} {q}")
            p = self._llm(Note(goal="לענות, ולהבין מה הלקוח צריך.", do=["לענות ישר ולעניין מתוך המידע, במשפט אחד.", f"ואז לשאול בסקרנות: \"{q}\""]), text, sig)
            p.ask = q
            return p
        if answer:
            return Plan(scripted=f"{answer} {self.line('anything_else')}")
        return self._llm(self._stage_note("answer", "service"), text, sig)

    def _known_answer(self, text: str, sig: set[str]) -> str:
        """שאלה שהעסק כתב לה תשובה: נאמרת כמו שהיא, מיד ובלי המודל. רק כשההתאמה ברורה והשאלה פשוטה."""
        if "question" not in sig or len(text.split()) > 12 or sig & {"mood:angry", "mood:sad"}:
            return ""
        if "best_value" in sig and (best := self._best_value()):
            return best
        if "price_question" in sig:
            return self._price(text)
        return self.fill(hours_answer(self.b.calendar, text, self.now()) or self.know.answer(text))

    # ------------------------------------------------------------ בניית ההנחיה למודל

    def _stage_note(self, stage: str, mode: str = "sales", facts: list[str] | None = None, extra: str = "") -> Note:
        st = STAGES[mode][stage]
        return Note(goal=st["goal"], do=[st["do"], *([extra] if extra else [])], facts=facts or [])

    def _llm(self, n: Note, text: str, sig: set[str]) -> Plan:
        if "mood:angry" in sig:
            n.do.insert(0, "הלקוח כועס. קודם להכיר בזה במשפט אחד ישר וענייני, ואז לטפל. לא לומר לו להירגע ולא להתנצל שוב ושוב.")
        if "mood:sad" in sig:
            n.do.insert(0, "הלקוח סיפר משהו קשה. קודם כול אנושיות במשפט אחד. לא למכור עכשיו.")
        found = self.know.search(text) if sig & {"question", "price_question"} else []
        n.facts += [f for f in found if f not in n.facts]
        price = ""
        if "price_question" in sig and self.b.products:
            price = self._price(text)
            n.do.insert(0, f"הלקוח שאל מחיר. לומר לו אותו ישר, בלי \"זה תלוי\": {price}")
        if "question" in sig and not n.facts and not price:
            n.do.append("אם התשובה לא מופיעה במידע על העסק, לומר בפשטות שבודקים וחוזרים. לא לנחש.")
        return Plan(note=self._render(n), facts=" ".join(n.facts), price=price, sense=not sense.clear(sig))

    def _price(self, text: str) -> str:
        """משפט מחיר מדויק: המוצרים שהלקוח שאל עליהם, ואם לא ציין אז הזול ביותר ועוד אחד."""
        priced = [p for p in self.b.products if p.price]
        asked = set(tokens(re.sub(r"מחיר(?:ים)?|עול(?:ה|ים)|עלות", "", text)))
        score = {p.id: len(asked & set(tokens(f"{p.name} {p.per}"))) for p in priced}
        best = max(score.values(), default=0)
        about = [p for p in priced if p.id == self.s.focus]
        pool = [p for p in priced if score[p.id] == best] if best else about or [p for p in priced if not p.addon] or priced
        hits = sorted(pool, key=lambda p: p.price)[:2]
        return ", ו".join(p.spoken for p in hits) + "." if hits else ""

    def _best_value(self) -> str:
        """"מה הכי משתלם?" היא שאלה עם תשובה, ולא הזמנה להקריא מחירון: מה שיוצא הכי זול ליחידה, ובשביל מי זה."""
        each = sorted((p for p in self.b.products if p.unit_price() and p.unit), key=lambda p: p.unit_price())
        if not each:
            return ""
        best = each[0]
        self.s.focus = best.id
        fits = f" זה משתלם ל{best.fits.rstrip('.')}." if best.fits else ""
        return f"{self.line('best_value')} {best.spoken}, יוצא {_num(best.unit_price())} ₪ ל{best.unit}.{fits}"

    def _render(self, n: Note) -> str:
        s = self.s
        out = [f"מטרה: {n.goal}", "מה לעשות: " + " ".join(n.do)]
        if n.facts:
            out.append("עובדות רלוונטיות: " + " | ".join(n.facts))
        if n.say:
            out.append(f"ניסוח לדוגמה, להתאים ולא להעתיק: \"{n.say}\"")
        if n.avoid:
            out.append(f"אסור: {n.avoid.rstrip('.')}.")
        if s.address == FEM:
            out.append("הלקוחה היא אישה: לפנות אליה בלשון נקבה (את, תוכלי, מעוניינת).")
        elif s.address == MASC:
            out.append("הלקוח הוא גבר: לפנות אליו בלשון זכר (אתה, תוכל, מעוניין).")
        else:
            out.append("מין הלקוח לא ידוע: לנסח בלי אתה או את, למשל \"אפשר\", \"נוח לך\", \"מתאים לך\".")
        if s.name:
            out.append(f"שם הלקוח: {s.name}. לא להשתמש בשם בכל תשובה.")
        out.append(f"עד {n.words} מילים, שאלה אחת לכל היותר. לא לפתוח במילים שכבר פתחת בהן.")
        return "\n".join(out)

    def _filler(self, sig: set[str]) -> str:
        if sig & {"mood:angry", "mood:sad", "problem", "cancel"}:
            return self.line("filler_trouble")
        return self.line("filler_question" if sig & {"question", "price_question"} else "filler_statement")
