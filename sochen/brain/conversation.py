"""שיחה אחת עם לקוח, ברמת הטקסט. שכבת הקול, הצ'אט והסימולציות משתמשות כולן במחלקה הזאת."""

from __future__ import annotations

import asyncio
import contextlib
import copy
import logging
import re
import uuid
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from ..hebrew import gender as gender_mod
from ..hebrew.names import name_gender
from ..hebrew.parse import number_words
from ..hebrew.patterns import rx
from ..hebrew.register import colloquial
from ..hebrew.sentences import SentenceStream
from ..hebrew.speech import clean, resolve_gender_slashes, to_speech
from ..hebrew.turns import is_backchannel
from . import sense
from .business import Business
from .director import Director
from .guard import Guard
from .llm import LLM, LLMError
from .plan import Plan
from .playbook import OBJECTIONS
from .prompt import system_prompt
from .state import State

log = logging.getLogger("sochen.conversation")

_CARD = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")
_LABEL = rx(r"^\s*(?:תשובה|נציגה?|סוכנת?|[א-ת]{2,10})\s*:\s*")
_UNSURE = rx(r"(?:אני )?(?:אבדוק|לבדוק|בודק|בודקת|אברר|לברר|לא בטוחה?|לא יודעת?)")
_ASKS = {"name": re.compile(r"מה השם|איך קוראים|על איזה שם|מה שמך|עם מי אני מדבר"),
         "phone": re.compile(r"(?:מה|מהו) (?:ה)?(?:מספר|טלפון)|(?:ל|ב)איזה (?:מספר|טלפון)|מספר (?:ה)?טלפון שלך")}
_ADVANCE = rx(r"(?:נקבע|לקבוע|לתאם|נתאם|לשריין|להירשם|להתחיל|להזמין|נתקדם|להתקדם)[^?]*\?")

_CLOSERS = set("""תודה רבה המון לך לכם גם ביי להתראות יום טוב ערב לילה שבת שלום נעים מקסים נפלא אוקיי אוקי יופי מעולה סבבה
בסדר גמור כן לא זהו זה הכול הכל נתראה יאללה אחלה מצוין חג שמח ו בשורות טובות שיהיה""".split())

SUMMARY_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["summary", "interest", "next_step"],
                  "properties": {"summary": {"type": "string"}, "interest": {"type": "string"}, "next_step": {"type": "string"}}}


@dataclass
class Say:
    """משפט אחד לומר. ``text`` לתצוגה ולתיעוד, ``speech`` מוכן להקראה."""
    text: str
    speech: str
    source: str = "llm"        # scripted | llm | lead (תגובה קצרה לפני התשובה)


class _Changed(Exception):
    """המודל הבין מה הלקוח עשה, והבמאי בחר מהלך אחר."""

    def __init__(self, plan: Plan):
        self.plan = plan


class Conversation:
    think_within: float | None = None      # כמה שניות מותר לחכות למודל כשיש מה לומר גם בלעדיו. None = בלי הגבלה
    hurry: Callable[[], bool] = staticmethod(lambda: False)      # האם לסוכן עומדות להיגמר המילים באמצע תשובה

    def __init__(self, business: Business, llm: LLM, store: Any, *, direction: str = "inbound", mode: str = "auto",
                 phone: str | None = None, channel: str = "web", now=datetime.now, call_id: str | None = None,
                 seed: int | None = None, name: str = "", reason: str = ""):
        """``name`` ו-``reason``: בשיחה יוצאת, למי מתקשרים ולמה."""
        self.b, self.llm, self.store, self.now, self.channel = business, llm, store, now, channel
        self.id = call_id or uuid.uuid4().hex[:12]
        self.direction = direction
        self.started = now()
        self.director = Director(business, store, self.id, direction, mode, now, seed)
        self.guard = Guard(business)
        self.state.phone = phone
        self.state.phone_confirmed = bool(phone)
        if name:
            self.state.name, self.state.gender = name, name_gender(name)
        self.director.reason = reason
        self.system = {"role": "system", "content": system_prompt(business)}
        self.history: list[dict] = []
        self.ended = False
        self.transfer = False
        self.violations: list[dict] = []
        self.last_plan: Plan | None = None
        self._pending: list[str] = []
        self._undo: tuple | None = None
        self._quiet = 0                      # כמה פעמים כבר שאלנו "שומעים אותי?"
        self._owe_notice = False
        store.start_call(self.id, business.id, direction, channel, phone, self.started)

    # ---- עזרים

    @property
    def state(self) -> State:
        return self.director.s

    def _at(self) -> float:
        return (self.now() - self.started).total_seconds()

    def polish(self, text: str) -> str:
        """מנקה את פלט המודל ומתקן את לשון הפנייה."""
        who = self.state.address
        text = _LABEL.sub("", clean(text)).strip().strip('"').strip()
        text = colloquial(resolve_gender_slashes(text, who))
        text = gender_mod.adapt(text, who) if who else gender_mod.neutral(text)
        return gender_mod.adapt_self(text, self.b.agent.gender)

    def speech(self, text: str) -> str:
        return to_speech(text, self.state.address, self.b.pronounce)

    def say(self, text: str, source: str) -> Say:
        return Say(text, self.speech(text), source)

    def _customer_said(self) -> str:
        return " ".join(m["content"] for m in self.history if m["role"] == "user")

    def _messages(self, note: str = "") -> list[dict]:
        hist = [dict(m) for m in self.history[-28:]]
        if note and hist and hist[-1]["role"] == "user":
            hist[-1]["content"] += f"\n\n[הנחיות פנימיות לתשובה הבאה, לא להקריא:\n{note}]"
        # תבניות צ'אט רבות דורשות שההיסטוריה תתחיל בלקוח
        if hist and hist[0]["role"] == "assistant":
            hist.insert(0, {"role": "user", "content": "[השיחה התחילה]"})
        return [self.system, *hist]

    # ---- מהלך השיחה

    def opening(self) -> Say:
        prev = self.store.last_call_with(self.b.id, self.state.phone) if self.state.phone else None
        text = self.director.opening(prev)
        self._record(text, "scripted")
        return self.say(text, "scripted")

    def _record(self, text: str, source: str, **meta: Any) -> None:
        self.history.append({"role": "assistant", "content": text})
        self.director.last_reply = text
        self.state.asks_in_row = self.state.asks_in_row + 1 if text.rstrip().endswith("?") else 0
        self.store.add_turn(self.id, self._at(), "agent", text, {"source": source, **meta})

    async def warm(self) -> None:
        await self.llm.warm(self._messages())

    async def reply(self, text: str) -> AsyncIterator[Say]:
        """עונה ללקוח, משפט אחר משפט. אפשר לעצור באמצע (קטיעה) ואז לקרוא ל-interrupted."""
        if self.ended:
            return
        d = self.director
        self._undo = (copy.deepcopy(d.s), d.last_reply, len(d.said), dict(d._used), len(self.history), self.store.last_turn(self.id))
        text = _CARD.sub("[מספר כרטיס הוסתר]", " ".join(text.split()))
        masked = "[מספר כרטיס הוסתר]" in text
        self.history.append({"role": "user", "content": text})
        self.store.add_turn(self.id, self._at(), "customer", text)
        self._quiet = 0
        plan = self.director.plan("מספר הכרטיס שלי הוא" if masked else text)
        self._pending = []
        if self._owe_notice and not plan.end:
            self._owe_notice = False
            self._pending.append(self.director.line("notice_late"))
            yield self.say(self._pending[0], "scripted")

        for _ in range(2):                       # פעם שנייה רק אם המודל הבין אחרת מהכללים
            self.last_plan = plan
            self.ended, self.transfer = plan.end, plan.transfer
            if plan.lead:
                self._pending.append(plan.lead)
                yield self.say(plan.lead, "lead")
            if plan.scripted:
                if plan.sense and (better := await self._second_look()):
                    plan = better
                    continue
                self._pending.append(plan.scripted)
                self._record(" ".join(self._pending), "scripted", stage=self.state.stage, mode=self.state.mode)
                yield self.say(plan.scripted, "scripted")
                return
            try:
                async with contextlib.aclosing(self._generate(plan, text)) as sentences:
                    async for sentence in sentences:
                        self._pending.append(sentence)
                        yield self.say(sentence, "llm")
                break
            except _Changed as change:
                plan = change.plan
        asked = any(s.rstrip().endswith("?") for s in self._pending)
        if plan.price and not _has_number(self._pending):
            self._pending.append(plan.price)
            yield self.say(plan.price, "scripted")
        if tail := plan.suffix or ("" if asked else plan.ask):
            self._pending.append(tail)
            yield self.say(tail, "scripted")
        full = " ".join(self._pending)
        self._observe(full, text)
        self._record(full, "llm", stage=self.state.stage, mode=self.state.mode, timing=self.llm.last)

    async def _second_look(self) -> Plan | None:
        """הכללים לא הבינו. לפני ששואלים שוב את אותה שאלה, בודקים אם המודל הבין."""
        head = ""
        try:
            async with asyncio.timeout(self.think_within):
                note = f"{sense.ask(self.state.mode)} לכתוב רק אותה, בלי תשובה."
                async with contextlib.aclosing(self.llm.stream(self._messages(note), max_tokens=10, temperature=0.0)) as pieces:
                    async for piece in pieces:
                        head += piece
                        if not sense.pending(head):
                            break
        except (LLMError, TimeoutError) as e:
            log.info("אין הבנה מהמודל: %r", e)
        word, _ = sense.split(head)
        return self.director.understood(word) if word else None

    async def _untag(self, pieces: AsyncIterator[str], plan: Plan) -> AsyncIterator[str]:
        """מפריד מהתשובה את המילה שבסוגריים. אם היא אומרת לבמאי משהו חדש, התשובה מתחלפת."""
        head, open_ = "", True
        async for piece in pieces:
            if not open_:
                yield piece
                continue
            head += piece
            if sense.pending(head):
                continue
            open_ = False
            word, head = sense.split(head)
            if word and plan.sense:
                plan.sense = False
                if new := self.director.understood(word):
                    raise _Changed(new)
            yield head
        if open_ and head:
            yield sense.split(head)[1]

    async def _generate(self, plan: Plan, customer: str) -> AsyncIterator[str]:
        note, said, corrected = plan.note, 0, False
        recent = [m["content"] for m in self.history if m["role"] == "assistant"][-3:]
        for attempt in range(3):
            violation = None
            stream = SentenceStream(hurry=self.hurry)
            words = 0
            asked_for = f"{note}\n{sense.ask(self.state.mode)}" if plan.sense else note
            raw = self.llm.stream(self._messages(asked_for), max_tokens=130, stop=["\nלקוח:", "\n[", "[הנח"])
            sentences = self._sentences(self._untag(raw, plan), stream)
            try:
                while True:
                    # כשיש משפט מוכן שמחכה לתורו, לא נותנים למודל איטי לעכב אותו
                    limit = self.think_within if plan.suffix and not said else None
                    try:
                        sentence = self.polish(await asyncio.wait_for(anext(sentences), limit))
                    except StopAsyncIteration:
                        break
                    if not re.search(r"[א-ת]", sentence) or self._repeats(sentence, recent):
                        continue
                    if plan.suffix and "?" in sentence:      # השאלה של הקוד באה מיד אחרי
                        return
                    violation = self.guard.check(sentence, self.state, self._customer_said(), self.now(), plan.facts)
                    if violation:
                        self.violations.append({"kind": violation.kind, "text": sentence, "turn": self.state.turn})
                        log.info("נחסם משפט (%s): %s", violation.kind, sentence)
                        break
                    if plan.price and sentence.endswith("?") and not _has_number([*self._pending, sentence]):
                        yield plan.price                     # התחמק מהמחיר: אומרים אותו לפני השאלה
                    said += 1
                    words += len(sentence.split())
                    yield sentence
                    # שאלה אחת בלבד: אחרי סימן שאלה מפסיקים ומקשיבים
                    if sentence.endswith("?") or words >= 45 or plan.suffix and sentence[-1] in ".!":
                        return
            except TimeoutError:
                log.info("המודל התעכב, ממשיכים בלעדיו")
                return
            except LLMError as e:
                log.error("מודל השפה נכשל: %s", e)
                if not said:
                    yield self.director.line("fallback_trouble")
                return
            finally:
                await sentences.aclose()
                await raw.aclose()
            if not violation:
                if said or plan.suffix:
                    return
                note = plan.note + "\nלענות במשפט אחד קצר וברור."
                continue
            if corrected:
                break
            corrected = True
            already = f"\nכבר אמרת: \"{' '.join(self._pending)}\". להמשיך משם." if self._pending else ""
            note = f"{plan.note}\nתיקון חשוב: {violation.fix}{already}"
        if not said and not plan.suffix:
            asked = "question" in _signals(customer) or "price_question" in _signals(customer)
            yield self.director.line("fallback_unknown") if asked else self.director.fill("הבנתי. מה הכי חשוב לך שנבדוק?")

    @staticmethod
    async def _sentences(gen: AsyncIterator[str], stream: SentenceStream) -> AsyncIterator[str]:
        async for piece in gen:
            for s in stream.feed(piece):
                yield s
        if tail := stream.flush():
            yield tail

    @staticmethod
    def _repeats(sentence: str, recent: list[str]) -> bool:
        w = set(re.findall(r"[א-ת]+", sentence))
        if len(w) < 4:
            return False
        for r in recent:
            for part in re.split(r"(?<=[.!?])\s+", r):
                p = set(re.findall(r"[א-ת]+", part))
                if p and len(w & p) / len(w | p) > 0.8:
                    return True
        return False

    def _observe(self, reply: str, customer: str) -> None:
        """לומד ממה שהמודל אמר: אילו פרטים ביקש, אם הציע להתקדם, ואם לא ידע לענות."""
        s = self.state
        for what, pattern in _ASKS.items():
            if pattern.search(reply) and not getattr(s, what):
                s.waiting = what
                s.tries[what] = s.tries.get(what, 0) + 1
        if s.mode == "sales" and s.stage in ("discover", "match") and _ADVANCE.search(reply):
            s.stage = "close"
        if "question" in _signals(customer):
            if _UNSURE.search(reply):
                self.store.add_gap(self.b.id, customer, self.id, self.now())
                s.owed = customer
            elif self.last_plan and not self.last_plan.facts and not self.last_plan.price:
                # ענה בלי שנמצאה עובדה מתאימה. אולי צדק, אבל בעל העסק צריך לראות את זה
                self.store.add_gap(self.b.id, customer, self.id, self.now(), reply)

    def interrupted(self, heard: str) -> None:
        """הלקוח קטע את הסוכן. בהיסטוריה נשאר רק מה שהוא באמת שמע."""
        heard = heard.strip()
        if len(self.history) == 1 and self.b.compliance.get("recording", True) and "מוקלטת" not in heard:
            self._owe_notice = True              # הפתיחה נקטעה לפני הגילוי הנאות, אז הוא ייאמר מיד בהמשך
        for m in reversed(self.history):
            if m["role"] == "assistant":
                m["content"] = f"{heard}..." if heard else "..."
                break
        self.store.add_turn(self.id, self._at(), "event", "הלקוח קטע את הסוכן", {"heard": heard})

    def abandon(self) -> None:
        """התשובה בוטלה לפני שהושמעה: מתעדים את מה שהספיק להיאמר."""
        if self.history and self.history[-1]["role"] == "user" and self._pending:
            self._record(" ".join(self._pending), "llm", cut=True)

    def rewind(self) -> str:
        """הלקוח המשיך לדבר לפני ששמע תשובה: מבטלים את התור האחרון ומחזירים את מה שאמר בו.

        אם כבר בוצעה בו פעולה (נקבע מועד, נפתחה פנייה) היא לא מתבטלת, והדברים הבאים נחשבים לתור חדש.
        """
        if not self._undo:                       # הפתיחה עצמה עוד לא נשמעה
            self.interrupted("")
            return ""
        state, last_reply, said, used, count, turn = self._undo
        self._undo = None
        d = self.director
        if len(d.s.actions) != len(state.actions) or len(self.history) <= count:
            self.abandon()
            self.interrupted("")
            return ""
        text = self.history[count]["content"]
        gender, voice = d.s.gender, d.s.voice_gender
        d.s, d.last_reply, d._used = state, last_reply, used
        d.s.gender, d.s.voice_gender = gender, voice
        del d.said[said:], self.history[count:]
        self.store.drop_turns(self.id, turn)
        self.ended = self.transfer = False
        self._pending = []
        return text

    def reopen(self, text: str) -> bool:
        """הלקוח אמר עוד משהו אחרי הפרידה. "תודה, ביי" לא פותח את השיחה מחדש, "רגע, עוד שאלה" כן."""
        if is_backchannel(text) or set(re.findall(r"[א-ת]+", text)) <= _CLOSERS:
            return False
        self.ended = self.transfer = False
        return True

    @staticmethod
    def is_voicemail(text: str) -> bool:
        return "voicemail" in _signals(text)

    def silence(self) -> Say:
        """הלקוח שותק. אם השארנו לו מקום, ממשיכים מעצמנו. אחרת בודקים פעמיים שהוא על הקו, ובשלישית נפרדים."""
        if self._gave_room():
            self.last_plan.open = False
            text = self.director.nudge()
        else:
            self._quiet += 1
            if self._quiet > 2:
                self.ended = True
                self.state.outcome = self.state.outcome or "no_answer"
                text = self.director.line("silence_goodbye")
            else:
                text = self.director.line("still_there_step" if self._working() else "still_there")
        self._record(text, "scripted")
        return self.say(text, "scripted")

    def _gave_room(self) -> bool:
        return bool(self.last_plan and self.last_plan.open and not self.ended)

    def _working(self) -> bool:
        """הלקוח באמצע צעד של פתרון תקלה: הוא לא נעלם, הוא הולך לנתב."""
        s = self.state
        return s.mode == "support" and s.stage == "steps" and s.step >= 0

    def transfer_failed(self) -> Say:
        """הנציג האנושי לא ענה. חוזרים ללקוח ואומרים לו את זה."""
        self.ended = self.transfer = False
        self.last_plan = self.director.transfer_failed()
        text = self.last_plan.scripted
        self._record(text, "scripted")
        return self.say(text, "scripted")

    @property
    def patience(self) -> float:
        """כמה שניות של שתיקה מותרות לפני שאומרים משהו. מי שמאתחל נתב צריך זמן, ומי שנשאל "כן או לא" ענה מזמן."""
        p = self.last_plan
        if self._gave_room():
            return 1.9
        if p and p.wait:
            return p.wait
        if self._working():
            return 40.0
        return 6.5 if self.director.last_reply.rstrip().endswith("?") else 9.0

    def not_heard(self) -> Say:
        text = self.director.line("not_heard")
        self.store.add_turn(self.id, self._at(), "agent", text, {"source": "scripted"})
        return self.say(text, "scripted")

    def card(self) -> dict:
        """מה שידוע על הלקוח עד עכשיו, למי שצופה בשיחה בזמן אמת."""
        s = self.state
        return {"mode": s.mode, "stage": s.stage, "name": s.name, "phone": s.phone, "email": s.email, "topic": s.topic,
                "learned": [list(x) for x in s.learned], "objections": list(s.objections), "problem": s.problem,
                "booked": s.booked.key if s.booked else None, "actions": s.actions, "outcome": s.outcome}

    # ---- סיום

    async def finish(self, summarize: bool = True) -> dict:
        s = self.state
        s.ended = True
        if not s.outcome:
            refused = s.refusals and s.objections.keys() & {"not_interested", "no_need"}
            s.outcome = "no_answer" if not s.turn else "not_interested" if refused else "info"
        if s.phone and s.turn and s.mode == "sales" and not (s.booked or s.outcome in ("opt_out", "minor", "wrong_number")):
            self.director._lead("התעניינות" if s.outcome != "not_interested" else "לא מעוניין")
        if s.callback_ok and s.phone and not s.did("callback") and s.outcome not in ("opt_out", "not_interested", "booked"):
            s.outcome = "callback"
            self.store.open_ticket(self.b.id, "callback", "לחזור ללקוח", s.topic, self.id, self.now(), s.name, s.phone)
        if s.owed and s.phone:
            self.store.open_ticket(self.b.id, "question", "להחזיר תשובה ללקוח", s.owed, self.id, self.now(), s.name, s.phone)
        self.store.fill_contact(self.id, s.name, s.phone)
        summary = {"summary": self._plain_summary(), "interest": s.topic, "next_step": ""}
        if summarize and s.turn >= 2:
            talk = "\n".join(f"{'לקוח' if m['role'] == 'user' else 'נציג'}: {m['content']}" for m in self.history)
            ask = ("לפניך תמלול שיחת טלפון. לסכם אותה לבעל העסק, רק לפי מה שנאמר, בלי להמציא.\n"
                   "summary: עד שני משפטים, מה הלקוח רצה ומה סוכם. interest: במה הוא מתעניין. next_step: מה צריך לעשות עכשיו, או ריק.\n\n" + talk)
            try:
                made = await self.llm.json([{"role": "user", "content": ask}], SUMMARY_SCHEMA, 260)
                summary |= {k: v for k, v in made.items() if v}
            except LLMError as e:
                log.warning("סיכום אוטומטי נכשל: %s", e)
        ended = self.now()
        state = s.snapshot() | {"violations": self.violations}
        import json as _json
        self.store.update_call(self.id, ended=ended.isoformat(timespec="seconds"), seconds=(ended - self.started).total_seconds(),
                               mode=s.mode, stage=s.stage, outcome=s.outcome, gender=s.gender, name=s.name, phone=s.phone,
                               summary=summary["summary"], state=_json.dumps(state | {"next_step": summary["next_step"]}, ensure_ascii=False))
        return summary | {"outcome": s.outcome}

    def _plain_summary(self) -> str:
        """סיכום בלי המודל: מה הלקוח אמר, ומה סוכם. השם והטלפון נשמרים בנפרד."""
        s = self.state
        bits = [f"אמר: \"{s.topic}\"."] if s.topic else []
        if s.outcome == "retained":
            bits.append("רצה לבטל, ונשאר לקוח.")
        bits += [text for kind, text in _DONE.items() if s.did(kind)]
        if s.booked:
            bits.append(f"נקבע {self.director.calendar().what} ל-{s.booked.start:%d.%m בשעה %H:%M}.")
        if s.callback:
            bits.append(f"ביקש שנחזור אליו {s.callback}.")
        if s.objections and s.outcome in ("info", "not_interested", None):
            bits.append(f"מה עיכב אותו: {', '.join(OBJECTIONS[k]['label'] for k in s.objections)}.")
        return " ".join(bits) or "הלקוח לא אמר מה הוא צריך."


_DONE = {"cancel": "ביקש לבטל, והבקשה נרשמה.", "payment_link": "הזמין, וצריך לשלוח לו קישור לתשלום.",
         "send_info": "ביקש פרטים בהודעה.", "ticket": "נפתחה פנייה לטיפול.", "solved": "התקלה נפתרה בשיחה.",
         "transfer": "הועבר לנציג.", "do_not_call": "ביקש שלא יתקשרו אליו."}


def _has_number(sentences: list[str]) -> bool:
    return any(n > 1 for s in sentences for n in number_words(s))


def _signals(text: str) -> set[str]:
    from .signals import detect
    return detect(text)
