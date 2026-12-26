"""לב המערכת: טוען את המודלים פעם אחת, ומנהל את כל השיחות, הקווים והחיוגים."""

from __future__ import annotations

import sqlite3
import asyncio
import contextlib
import logging
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from .brain.business import Business, BusinessError, load
from .brain.calendar import is_open
from .brain.conversation import Conversation
from .brain.free import FreeConversation, talk_prompt
from .brain.llm import LLM
from .brain.phrases import ready_lines
from .brain.rehearse import rehearsed
from .brain.prompt import system_prompt
from .brain.said import said
from .brain.meaning import Meaning, Replies, replies
from .brain.wiki import Wiki
from . import cores
from .config import Config
from .kinds import kinds
from .machine import memory
from .engine import Engine, LocalLLM, voice_of
from .phone.line import Call, CallFailed, Line
from .phone.sip import SipError, israeli
from .phone.transport import PhoneTransport
from .setup import KNOWLEDGE, MEANING_FOLDER, Setup, Speed, measure, ollama_start
from .store import Store
from .voice.session import VoiceSession

log = logging.getLogger("sochen.app")


class Refused(RuntimeError):
    """פעולה שאי אפשר לבצע עכשיו. הטקסט מוצג למשתמש."""


class Missing(RuntimeError):
    """מודל שעוד לא הורד."""


class Tee:
    """מעביר את אירועי השיחה גם למי שצופה בה בלוח הבקרה."""

    def __init__(self, inner: Any, publish: Callable[..., None]):
        self._inner, self._publish = inner, publish
        self.rate, self.lead, self.send, self.clear, self.close, self.transfer = (
            inner.rate, inner.lead, inner.send, inner.clear, inner.close, inner.transfer)

    async def notify(self, kind: str, **data: Any) -> None:
        self._publish(kind, **data)
        await self._inner.notify(kind, **data)


class App:
    def __init__(self, cfg: Config, stt: Any = None, mouth: Any = None, llm: Any = None):
        """המודלים נטענים לפי ההגדרות, אלא אם ניתנו מבחוץ (בבדיקות)."""
        self.cfg = cfg
        self.store = Store(cfg.data / "sochen.db")
        self.setup = Setup(cfg, lambda: self.publish("setup", **self.setup.snapshot()))
        self.llm = llm or self._make_llm()
        self.stt, self.mouth = stt, mouth
        self.businesses: dict[str, Business] = {}
        self.broken: dict[str, str] = {}             # עסקים שהקובץ שלהם לא תקין, והסיבה
        self.problems: dict[str, str] = {}           # רכיבים שלא עלו: stt | voice | llm
        self.loading = True
        self._book: Wiki | None = None
        self._replies: dict[str, Replies | None] = {}          # לכל עסק, תשובות שנמצאות לפי המשמעות
        self.live: dict[str, VoiceSession] = {}
        self.lines: list[Line] = []
        self._watchers: set[asyncio.Queue] = set()
        self._tasks: set[asyncio.Task] = set()
        self._dialing = 0
        self._soon: asyncio.Task | None = None
        self.reload()

    # ------------------------------------------------------------ עלייה וירידה

    async def start(self) -> None:
        self.store.recover()
        self.spawn(self._load())
        for cfg in self.cfg.phone:
            line = Line(cfg, self._incoming)
            self.lines.append(line)
            try:
                await line.start()
            except (SipError, OSError) as e:
                line.problem = line.problem or str(e)
                log.error("הקו %s לא עלה: %s", cfg.name, line.problem)
        self.spawn(self._routine())

    async def stop(self) -> None:
        for s in list(self.live.values()):
            s.hangup("המערכת נסגרת")
        for _ in range(50):
            if not self.live:
                break
            await asyncio.sleep(0.1)
        await asyncio.gather(*(x.stop() for x in self.lines if hasattr(x, "_transport")), return_exceptions=True)
        for t in list(self._tasks):
            t.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        if hasattr(self.llm, "close"):
            await self.llm.close()
        self.store.close()

    def spawn(self, coro) -> asyncio.Task:
        t = asyncio.get_running_loop().create_task(coro)
        self._tasks.add(t)
        t.add_done_callback(self._done)
        return t

    def _done(self, t: asyncio.Task) -> None:
        self._tasks.discard(t)
        if not t.cancelled() and t.exception():
            log.error("משימת רקע נכשלה", exc_info=t.exception())

    async def _load(self) -> None:
        """המודלים נטענים ברקע, כדי שלוח הבקרה יהיה זמין מיד."""
        self.spawn(self._wake())
        self.spawn(asyncio.to_thread(said, self.cfg.data / "cache" / "said.bin"))
        await self._load_models()
        self.spawn(asyncio.to_thread(self.understand))
        self._soon = self.spawn(self._prepare())

    async def _wake(self) -> None:
        if self.cfg.llm.kind == "ollama" and isinstance(self.llm, LLM):
            await ollama_start(self.cfg.llm.url)                # אחרי הפעלה מחדש של המחשב הוא לא תמיד עולה לבד
        if isinstance(self.llm, LocalLLM):
            if await self.llm.start():
                self.publish("status")
            else:
                self.problems["llm"] = self.llm.engine.problem
        await self._study()

    async def _study(self, b: Business | None = None) -> None:
        """בזמן פנוי המודל קורא את המידע של העסק שעונה לטלפון. בלי כרטיס מסך זה לוקח חצי דקה, ועדיף שלא על חשבון הלקוח הראשון."""
        b = b or next((self.businesses[c.business] for c in self.cfg.phone if c.business in self.businesses), None) or next(iter(self.businesses.values()), None)
        if b and not self.live and hasattr(self.llm, "read"):
            await self.llm.read(talk_prompt(b, bool(getattr(self.llm, "voice", None))) if b.free else system_prompt(b))

    async def _load_models(self) -> None:
        self.loading, self.problems = True, {}
        if self.stt is None:
            try:
                self.stt = await asyncio.to_thread(self._make_stt)
                await self.stt.warm()
            except Exception as e:                    # noqa: BLE001 - כל תקלה מוצגת בלוח, והשאר ממשיך לעבוד
                self.problems["stt"] = str(e) if isinstance(e, Missing) else f"מודל התמלול לא נטען: {e}"
        if self.mouth is None:
            try:
                self.mouth = await asyncio.to_thread(self._make_mouth)
            except Exception as e:                    # noqa: BLE001
                self.problems["voice"] = str(e) if isinstance(e, Missing) else f"מודל הדיבור לא נטען: {e}"
        for p in self.problems.values():
            log.error(p)
        self.loading = False
        self.publish("status")

    def install(self, model: str = "") -> None:
        """מתקין מה שחסר ברקע. ההתקדמות מתפרסמת כאירוע setup."""
        if self.setup.running:
            raise Refused("ההתקנה כבר רצה.")
        if self.live:
            raise Refused("יש עכשיו שיחה פעילה. אפשר להתקין אחרי שהיא תסתיים.")
        self.setup = Setup(self.cfg, self.setup.tell, self.setup.machine, self.setup.choice, model)
        self.setup.running = True
        self.spawn(self._install())

    async def _install(self) -> None:
        await self.setup.run(self.try_out)
        self.publish("status")
        await self._prepare()

    async def try_out(self) -> Speed:
        """טוען את המודלים שהותקנו, ומודד שיחה קצרה."""
        if isinstance(self.llm, LocalLLM):
            await self.llm.close()
        self.llm = self._make_llm()
        await self._load_models()
        if isinstance(self.llm, LocalLLM) and not await self.llm.start():
            raise RuntimeError(self.llm.engine.problem)
        if self.problems:
            raise RuntimeError(" ".join(self.problems.values()))
        ok, detail = await self.brain()
        if not ok:
            raise RuntimeError(detail)
        business = next(iter(self.businesses.values()), None)
        return await measure(self.llm if business else None, self.stt, self.mouth, business)

    async def brain(self) -> tuple[bool, str]:
        """האם מודל השפה מוכן, ואם לא, למה. במצב הקל אין מודל, ואין למה לחכות."""
        return await self.llm.health() if self.llm else (True, "")

    def _make_llm(self) -> LLM | None:
        c = self.cfg.llm
        if c.kind == "none":
            return None
        if c.kind == "builtin":
            model = self.cfg.path(c.model)
            return LocalLLM(Engine(model, c.context, c.threads, voice_of(model, self.cfg.businesses)), c.temperature, c.economy)
        return LLM(c.url, c.model, c.kind, c.temperature, c.context, api_key=c.api_key, economy=c.economy)

    def _make_stt(self) -> Any:
        from .stt import Whisper
        c = self.cfg.stt
        local = self.cfg.path(c.model)
        if not local.exists() and c.model.startswith("models/"):
            raise Missing("התמלול עוד לא הותקן. מתקינים אותו במסך ההתקנה.")
        return Whisper(str(local) if local.exists() else c.model, c.device, c.precision, c.beam, workers=max(1, self.cfg.calls.limit // 2), threads=cores.ears() if self.cfg.llm.kind == "builtin" else 0)

    def _make_mouth(self) -> Any:
        from .tts import Mouth
        from .tts.blue import Blue
        folder = self.cfg.path(self.cfg.voice.folder)
        if not (folder / "onnx").exists() or not Blue.reading(folder):
            raise Missing("הקול עוד לא הותקן. מתקינים אותו במסך ההתקנה.")
        return Mouth(Blue(folder, self.cfg.voice.steps, gpu=self.cfg.voice.gpu, threads=cores.voice() if self.cfg.llm.kind == "builtin" else 0), self.cfg.data / "voice")

    def prepare_soon(self) -> None:
        """אחרי שמירה. מי שעונה על עשר שאלות ברצף לא צריך עשר הכנות, אלא אחת, כשהוא מסיים."""
        if self._soon:
            self._soon.cancel()
        self._soon = self.spawn(self._prepare(after=5.0))

    async def _prepare(self, after: float = 0.0) -> None:
        """מקריא מראש את המשפטים הצפויים של כל עסק, כדי שיישמעו מיד."""
        if not self.mouth or not hasattr(self.mouth, "prepare"):
            return
        self.mouth.on_call = lambda: bool(self.live)
        self.mouth.shelves = [d for b in self.businesses.values() if b.path and (d := Path(b.path) / "voice").is_dir()]
        self.mouth.alone = self.cfg.llm.kind == "builtin"
        await asyncio.sleep(after)
        for b in list(self.businesses.values()):
            taken = {heads: self.store.taken(b.id, heads=heads) for heads in (True, False)}
            if b.free and self.llm:
                made = await self.mouth.prepare(ready_lines(b), b.agent.voice, b.agent.speed)
                continue
            phrases = await asyncio.to_thread(rehearsed, b, lambda _, heads=True, taken=taken: taken[heads], stop=lambda: bool(self.live))
            made = await self.mouth.prepare(phrases, b.agent.voice, b.agent.speed)
            if made:
                log.info("%s: הוכנו מראש %d משפטים", b.name, made)
        self.mouth.prune(200 + 60 * len(self.businesses))            # עסק אחד צריך בערך 30 מגה

    # ------------------------------------------------------------ עסקים

    def reload(self) -> None:
        self.businesses, self.broken = {}, {}
        for f in sorted(self.cfg.businesses.glob("*/business.yaml")):
            try:
                self.businesses[f.parent.name] = load(f.parent)
            except BusinessError as e:
                self.broken[f.parent.name] = str(e)
                log.error("%s", e)

    def business(self, bid: str) -> Business:
        if bid in self.businesses:
            return self.businesses[bid]
        raise Refused(self.broken.get(bid) or f"אין עסק בשם '{bid}'.")

    # ------------------------------------------------------------ אירועים ללוח הבקרה

    def publish(self, kind: str, **data: Any) -> None:
        for q in self._watchers:
            if q.qsize() < 500:
                q.put_nowait({"kind": kind, **data})

    @contextlib.contextmanager
    def watch(self):
        q: asyncio.Queue = asyncio.Queue()
        self._watchers.add(q)
        try:
            yield q
        finally:
            self._watchers.discard(q)

    # ------------------------------------------------------------ שיחות

    def conversation(self, bid: str, **kw: Any) -> Conversation:
        b = self.business(bid)
        if b.free and self.llm:
            return FreeConversation(b, self.llm, self.store, knowledge=self.knowledge, replies=self._replies.get(bid), **kw)
        return Conversation(b, self.llm, self.store, **kw)

    def understand(self) -> None:
        """טוען את ההבנה לפי משמעות, ואת מאגר התשובות של כל עסק שמדבר חופשי."""
        folder = self.cfg.path(MEANING_FOLDER)
        if not self.llm or not (folder / "model.onnx").exists() or not (free := [b for b in self.businesses.values() if b.free]):
            return
        kinds()                                              # וגם העסקים לדוגמה, בשביל ההדגמה
        try:
            meaning = next((r.meaning for r in self._replies.values() if r), None) or Meaning(folder, cores.voice(), light=memory() < 12)
            self._replies = {b.id: replies(Path(b.path), meaning) for b in free}
        except Exception as e:                               # רכיב נוסף, ותקלה בו לא מונעת שיחה
            log.warning("ההבנה לפי משמעות לא נטענה: %s", e)

    @property
    def knowledge(self) -> Wiki | None:
        if self._book is None and (file := self.cfg.path(KNOWLEDGE)).exists():
            try:
                self._book = Wiki(file)
            except (sqlite3.Error, ValueError, TypeError) as e:
                log.warning("ספר הידע לא נפתח: %s", e)
        return self._book

    def check_voice(self) -> None:
        if self.loading:
            raise Refused("המודלים עוד נטענים. עוד רגע אפשר לדבר.")
        if self.problems:
            raise Refused(" ".join(self.problems.values()))
        if len(self.live) + self._dialing >= self.cfg.calls.limit:
            raise Refused("כל הקווים של הסוכן תפוסים כרגע.")

    async def voice_call(self, conv: Conversation, transport: Any, started: Callable[[VoiceSession], None]) -> dict:
        """שיחה קולית מתחילתה ועד הסיכום. ``started`` מקבלת את השיחה כדי לחבר אליה את השמע הנכנס."""
        path = None
        if self.cfg.calls.record and conv.b.compliance.get("recording", True):
            path = self.cfg.data / "recordings" / conv.b.id / f"{conv.started:%Y-%m-%d_%H%M}_{conv.id}"
        tee = Tee(transport, lambda kind, **d: self.publish("call", id=conv.id, business=conv.b.id, event=kind, data=d))
        session = VoiceSession(conv, self.stt, self.mouth, tee, recording=path)
        self.live[conv.id] = session
        started(session)
        self.publish("started", id=conv.id, business=conv.b.id, phone=conv.state.phone, direction=conv.direction, channel=conv.channel)
        try:
            result = await session.run()
        finally:
            self.live.pop(conv.id, None)
        self.finished(conv, result)
        return result

    def finished(self, conv: Conversation, result: dict) -> None:
        self.publish("ended", id=conv.id, business=conv.b.id, outcome=result.get("outcome"))
        # מועד נתפס, אז מעכשיו מציעים מועדים אחרים. ומה שנאמר בחופזה מוקלט שוב, באיכות מלאה, לפעם הבאה
        if conv.state.booked or getattr(self.mouth, "drafts", None):
            self.prepare_soon()
        self.spawn(self._study(conv.b))                         # הסיכום של השיחה דחק מהזיכרון של המודל את המידע של העסק
        if url := conv.b.webhook:
            self.spawn(self._tell(url, conv))

    async def _tell(self, url: str, conv: Conversation) -> None:
        """שולח את תוצאת השיחה למערכת אחרת של העסק (CRM, אוטומציה), אם הוגדרה כתובת."""
        import httpx
        call = self.store.call(conv.id) or {}
        body = {k: call.get(k) for k in ("id", "business", "direction", "channel", "phone", "name", "started", "seconds", "outcome", "summary")}
        body["leads"] = [x for x in self.store.leads(conv.b.id) if x["call_id"] == conv.id]
        body["bookings"] = [x for x in self.store.bookings(conv.b.id) if x["call_id"] == conv.id]
        body["tickets"] = [x for x in self.store.tickets(conv.b.id) if x["call_id"] == conv.id]
        async with httpx.AsyncClient(timeout=15) as http:
            for wait in (0, 10, 60):
                await asyncio.sleep(wait)
                try:
                    if (await http.post(url, json=body)).status_code < 300:
                        return
                except httpx.HTTPError as e:
                    log.warning("העדכון למערכת של %s נכשל: %s", conv.b.name, type(e).__name__)

    # ------------------------------------------------------------ טלפון

    async def _incoming(self, call: Call) -> None:
        cfg = call.line.cfg
        bid = cfg.numbers.get(call.called) or cfg.business
        try:
            self.check_voice()
            conv = self.conversation(bid, phone=call.caller or None, channel="phone")
        except Refused as e:
            log.warning("שיחה מ-%s נדחתה: %s", call.caller, e)
            call.reject(486)
            return
        await asyncio.sleep(0.8)                      # צלצול קצר. מענה מיידי מדי נשמע מוזר
        if call.ended.is_set():
            return
        await call.answer()
        await self._on_phone(conv, call)

    async def _on_phone(self, conv: Conversation, call: Call) -> dict:
        def started(session: VoiceSession) -> None:
            call.rtp.on_audio, call.rtp.on_digit = session.feed, session.digit
            call.on_end = session.hangup
        return await self.voice_call(conv, PhoneTransport(call), started)

    def line_for(self, bid: str) -> Line:
        ready = [x for x in self.lines if x.registered]
        if not ready:
            raise Refused("אין קו טלפון מחובר." if self.lines else "עוד לא הוגדר קו טלפון. מגדירים אותו בקובץ sochen.yaml.")
        return next((x for x in ready if x.cfg.business == bid), ready[0])

    async def dial(self, bid: str, phone: str, name: str = "", reason: str = "", force: bool = False) -> dict:
        """מתקשר ללקוח ומנהל את השיחה. ``force`` מדלג על שעות ההתקשרות, לא על רשימת "לא להתקשר"."""
        phone = israeli(phone)
        if not phone.isdigit() or not 9 <= len(phone) <= 15:
            raise Refused(f"המספר '{phone}' לא תקין.")
        if self.store.is_blocked(phone):
            raise Refused("הלקוח ביקש שלא יתקשרו אליו. המספר ברשימת החסימה.")
        if not force and not is_open(self.cfg.outbound.hours, datetime.now()):
            raise Refused("עכשיו מחוץ לשעות שבהן מותר להתקשר ללקוחות.")
        self.check_voice()
        line = self.line_for(bid)
        self.business(bid)
        self._dialing += 1
        self.publish("dialing", phone=phone, business=bid)
        try:
            call = await line.dial(phone, self.cfg.calls.ring)
        except CallFailed as e:
            now = datetime.now()
            cid = uuid.uuid4().hex[:12]
            self.store.start_call(cid, bid, "outbound", "phone", phone, now)
            outcome = {"busy": "busy", "no_answer": "no_answer", "bad_number": "bad_number"}.get(e.reason, "failed")
            self.store.update_call(cid, ended=now.isoformat(timespec="seconds"), seconds=0, outcome=outcome, name=name or None)
            self.publish("ended", id=cid, business=bid, outcome=outcome)
            return {"outcome": outcome, "answered": False}
        finally:
            self._dialing -= 1
        conv = self.conversation(bid, direction="outbound", phone=phone, channel="phone", name=name, reason=reason)
        return await self._on_phone(conv, call) | {"answered": True}

    # ------------------------------------------------------------ עבודת רקע

    async def _routine(self) -> None:
        """פעם בחצי דקה: חיוגים שהגיע זמנם. פעם ביום: מחיקת הקלטות לפי מדיניות השמירה. ואם יש קו טלפון, המודל תמיד מוכן לענות."""
        cleaned, rounds = None, 0
        while True:
            await asyncio.sleep(30)
            rounds += 1
            if self.cfg.phone and rounds % 20 == 0:
                await self._study()
            if cleaned != datetime.now().date():
                cleaned = datetime.now().date()
                await asyncio.to_thread(self._purge)
                if rounds > 1:                                  # יום חדש, ו"מחר בתשע" הוא כבר מועד אחר
                    self.prepare_soon()
            try:
                await self._call_due()
            except Refused as e:
                log.info("חיוג יוצא ממתין: %s", e)

    def _purge(self) -> None:
        for b in self.businesses.values():
            for f in self.store.purge(int(b.compliance.get("keep_days", 730)), b.id):
                Path(f).unlink(missing_ok=True)

    async def _call_due(self) -> None:
        now = datetime.now()
        if self.cfg.outbound.callbacks:
            for t in self.store.due_callbacks(now):
                self.store.queue_call(t["business"], t["phone"], t["name"] or "", "ביקשת שנחזור אליך.", now, ticket=t["id"])
        if not is_open(self.cfg.outbound.hours, now):
            return
        for item in self.store.due_calls(now):
            self.check_voice()
            self.store.update_outbox(item["id"], status="calling", tries=item["tries"] + 1)
            try:
                result = await self.dial(item["business"], item["phone"], item["name"] or "", item["reason"] or "")
            except Refused as e:
                self.store.update_outbox(item["id"], status="failed", note=str(e))
                continue
            if result["answered"] or result["outcome"] == "bad_number":
                self.store.update_outbox(item["id"], status="done" if result["answered"] else "failed", note=result["outcome"])
                if result["answered"] and item["ticket"]:
                    self.store.close_ticket(item["ticket"])
            else:
                again = item["tries"] + 1 < self.cfg.outbound.tries
                self.store.update_outbox(item["id"], status="waiting" if again else "failed", note=result["outcome"],
                                         due=(now + timedelta(minutes=self.cfg.outbound.retry_minutes)).isoformat(timespec="minutes"))
