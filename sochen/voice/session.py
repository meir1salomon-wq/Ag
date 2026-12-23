"""שיחה קולית אחת: מקשיבה, מחליטה מתי הלקוח סיים, עונה, ומפסיקה מיד כשקוטעים אותה.

אותה מחלקה משרתת שיחה מהדפדפן ושיחת טלפון. מי שמתקשר אליה רק מזרים אליה שמע (``feed``) ומקבל שמע בחזרה.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from ..audio.echo import similarity
from ..audio.pcm import FRAME, RATE, Resampler, from_pcm
from ..audio.pitch import FEMALE_ABOVE, MALE_BELOW, median_pitch
from ..audio.record import Recorder, compress
from ..audio.vad import Vad
from ..brain.conversation import Conversation, Say
from ..hebrew.parse import spoken_digits
from ..hebrew.sentences import split_sentences
from ..hebrew.turns import is_backchannel, is_hello, is_noise, pause_after
from ..stt import Heard
from ..tts import Mouth
from .ear import TICK, Ear
from .player import Player

log = logging.getLogger("sochen.voice")

_SILENCE = np.zeros(FRAME, np.float32)
_IMPATIENT = {"הלו", "הלו הלו", "אתם שם", "את שם", "אתה שם", "שומעים אותי", "את שומעת אותי", "אתה שומע אותי"}
_FINAL = {"opt_out", "minor", "voicemail", "wrong_number", "transferred"}      # אחרי אלה לא חוזרים לשיחה


class Transport(Protocol):
    rate: int             # קצב הדגימה, זהה לשני הכיוונים
    lead: float           # כמה שמע לשלוח מראש

    async def send(self, pcm: bytes) -> None: ...
    async def clear(self) -> None: ...                         # לזרוק שמע שנשלח ועוד לא נשמע
    async def notify(self, kind: str, **data: Any) -> None: ...
    async def transfer(self, number: str) -> bool: ...         # להעביר לנציג אנושי. False אם לא ענה
    async def close(self) -> None: ...


@dataclass
class Tempo:
    """קצב השיחה, בשניות. ערכים נמוכים עונים מהר יותר אבל עלולים להתפרץ."""
    peek: float = 0.19            # שקט שאחריו מתחילים לתמלל, עוד לפני שהוחלט שהלקוח סיים
    barge: float = 0.45           # דיבור רצוף שקוטע את הסוכן
    barge_opening: float = 1.1    # בפתיחה יש גילוי נאות, אז "הלו?" קצר לא קוטע אותה
    filler: float = 1.25          # זמן מסוף דברי הלקוח ועד מילת גישור, אם עוד אין תשובה
    gap: float = 0.18             # רווח בין משפטים של הסוכן
    hello: float = 2.0            # בשיחה יוצאת: כמה לחכות ל"הלו" לפני שמתחילים
    linger: float = 1.6           # אחרי פרידה: כמה להמתין למילה אחרונה לפני ניתוק
    long: float = 13.0            # אמירה ארוכה יותר מתומללת בחלקים
    limit: float = 30 * 60        # אורך שיחה מרבי


class VoiceSession:
    def __init__(self, conv: Conversation, stt: Any, mouth: Mouth, transport: Transport, *, tempo: Tempo | None = None,
                 recording: Path | None = None, vad: Any = None):
        self.conv, self.stt, self.mouth, self.out = conv, stt, mouth, transport
        self.tempo = tempo or Tempo()
        self._clock = asyncio.get_running_loop().time
        self.ear = Ear(vad or Vad())
        self.player = Player(self._send, transport.rate, transport.lead)
        self.recorder = Recorder(recording) if recording else None
        self._in = Resampler(transport.rate, RATE)
        self._rest = np.zeros(0, np.float32)
        self._frames: asyncio.Queue[np.ndarray | None] = asyncio.Queue()
        self._turn: asyncio.Task | None = None
        self._guess: asyncio.Task | None = None      # תמלול מוקדם של האמירה הנוכחית
        self._prefix: list[str] = []                 # חלקים שכבר תומללו מתוך אמירה ארוכה
        self._carry = ""                             # דברי לקוח שהתשובה עליהם בוטלה כי הוא המשיך לדבר
        self._warm: asyncio.Task | None = None
        self._opening = True
        self._prompts = 0                            # כמה פעמים כבר שאלנו "שומעים אותי?"
        self._idle = self._bye = 0.0
        self._pitch: list[tuple[float, int]] = []
        self._digits, self._digit_at = "", 0.0
        self._echoes = 0
        self._last_state = ""
        self._hint = conv.b.hotwords()
        self.waits: list[float] = []                 # זמן מסוף דברי הלקוח עד תחילת התשובה
        self.closed = False
        self.reason = ""

    # ------------------------------------------------------------ ממשק למי שמחזיק את הקו

    def feed(self, pcm: bytes) -> None:
        """שמע מהלקוח, בכל גודל."""
        x = np.concatenate([self._rest, self._in(from_pcm(pcm))])
        whole = len(x) // FRAME * FRAME
        for i in range(0, whole, FRAME):
            self._frames.put_nowait(x[i: i + FRAME])
        self._rest = x[whole:]

    def digit(self, d: str) -> None:
        """הלקוח הקיש ספרה."""
        self._digits += d
        self._digit_at = self._clock()

    def hangup(self, reason: str = "הלקוח ניתק") -> None:
        if not self.closed:
            self.closed, self.reason = True, reason
            self._frames.put_nowait(None)

    async def run(self) -> dict:
        """מנהלת את השיחה עד סופה ומחזירה את הסיכום."""
        playing = asyncio.create_task(self.player.run())
        self._warm = asyncio.create_task(self.conv.warm())
        started = self._clock()
        try:
            if self.conv.direction == "outbound":
                await self._await_hello()
            if not self.closed and not self.conv.ended:
                self._turn = asyncio.create_task(self._speak(self.conv.opening()))
            while not self.closed:
                await self._hear(await self._next_frame())
                if self._clock() - started > self.tempo.limit:
                    self.hangup("השיחה הגיעה לאורך המרבי")
        finally:
            self.closed = True
            tasks = [t for t in (self._turn, self._guess, self._warm, playing) if t]
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            self.conv.abandon()
            with contextlib.suppress(Exception):
                await self.out.close()
        return await self._finish()

    async def _finish(self) -> dict:
        path = None
        if self.recorder:
            path = await asyncio.to_thread(compress, self.recorder.close())
        result = await self.conv.finish()
        waits = sorted(self.waits)
        self.conv.store.update_call(self.conv.id, recording=str(path) if path else None,
                                    wave=json.dumps(self.recorder.outline()) if self.recorder else None,
                                    wait=round(waits[len(waits) // 2], 2) if waits else None)
        return result | {"wait": waits[len(waits) // 2] if waits else None, "reason": self.reason}

    async def _next_frame(self) -> np.ndarray:
        try:
            frame = await asyncio.wait_for(self._frames.get(), 0.15)
        except TimeoutError:
            return _SILENCE              # הקו שותק לגמרי. הזמן ממשיך לרוץ, ואיתו השעונים של השיחה
        return _SILENCE if frame is None else frame

    async def _send(self, pcm: bytes) -> None:
        await self.out.send(pcm)

    async def _state(self, state: str) -> None:
        if state != self._last_state:
            self._last_state = state
            await self.out.notify("state", state=state)

    # ------------------------------------------------------------ שיחה יוצאת: קודם שהלקוח יענה

    async def _await_hello(self) -> None:
        """מחכים ל"הלו" ורק אז מדברים, כמו כל אדם. דיבור ארוך הוא כנראה תא קולי."""
        waited = 0.0
        while not self.closed:
            frame = await self._next_frame()
            waited += TICK
            self._record(frame)
            self.ear.push(frame)
            if not self.ear.open:
                if waited > self.tempo.hello:
                    return
                continue
            if self.ear.quiet >= 0.35 and self.ear.voiced < 1.8 or self.ear.voiced > 9:
                break
            if self.ear.quiet >= 0.8:
                break
        if self.ear.voiced < 1.8:
            self.ear.close()
            return
        heard = await self.stt.transcribe(self.ear.audio(), self._hint)
        self.ear.close()
        await self.out.notify("customer", text=heard.text)
        if self.conv.is_voicemail(heard.text):
            async for say in self.conv.reply(heard.text):
                await self._speak(say)
            while self.player.active and not self.closed:
                self._record(await self._next_frame())
            self.hangup("תא קולי")

    # ------------------------------------------------------------ הקשבה

    def _record(self, frame: np.ndarray) -> None:
        agent = self.player.tap(len(frame))
        if self.recorder:
            self.recorder.write(frame, agent)

    @property
    def _busy(self) -> bool:
        return bool(self._turn and not self._turn.done())

    async def _hear(self, frame: np.ndarray) -> None:
        self._record(frame)
        if self._digits:
            await self._typed()
        ear, player = self.ear, self.player
        if ear.push(frame):
            self._idle = self._bye = 0.0
            if player.active:
                player.duck(True)
            elif self._busy:
                player.pause()             # התשובה עוד לא התחילה, והלקוח ממשיך לדבר
        if not ear.open:
            await self._quiet_time()
            return
        await self._state("listening" if not player.active else "speaking")

        if player.active and ear.run > 0 and ear.voiced >= (self.tempo.barge_opening if self._opening else self.tempo.barge):
            if similarity(ear.last(0.6), player.past(1.4)) > 0.14:
                self._echoes += 1
                log.info("הד של הסוכן עצמו, לא קטיעה")
                await self._drop()
                return
            await self._cut()

        if ear.quiet < self.tempo.peek:
            if self._guess:                # הלקוח המשיך לדבר, התמלול המוקדם כבר לא שלם
                self._forget_guess()
            return
        if not self._guess:
            self._guess = asyncio.create_task(self.stt.transcribe(ear.audio(), self._hint))
        if not self._guess.done():
            return
        try:
            heard = self._guess.result()
        except Exception:                  # noqa: BLE001 - תמלול שנכשל לא מפיל שיחה
            log.exception("התמלול נכשל")
            if not await self._drop():
                await self._speak_now(self.conv.not_heard())
            return
        text = " ".join([*self._prefix, heard.text]).strip()
        if ear.quiet >= pause_after(text, self.conv.state.waiting):
            await self._heard(text, heard)
        elif ear.voiced > self.tempo.long and heard.text and not is_noise(heard.text, heard.no_speech, heard.logprob):
            self._prefix.append(heard.text)
            ear.keep_tail()
            self._forget_guess()
            ear.voiced = 0.0

    def _forget_guess(self) -> None:
        if self._guess:
            self._guess.cancel()
            self._guess = None

    async def _drop(self) -> bool:
        """מה שנשמע לא היה אמירה של הלקוח. ממשיכים מאיפה שהיינו. מחזיר True אם יש תשובה בדרך."""
        self._forget_guess()
        self._prefix = []
        self.ear.close()
        self.player.resume()
        if self._carry:                    # התשובה כבר בוטלה בגלל הרעש, אז עונים מחדש
            await self._answer("", self._clock())
        return self._busy or self.player.active

    async def _heard(self, text: str, heard: Heard) -> None:
        """הלקוח סיים אמירה."""
        ear, player = self.ear, self.player
        if is_noise(text, heard.no_speech, heard.logprob) or ear.voiced < 0.13:
            unclear = ear.voiced > 1.2     # דיבור ארוך שלא הובן הוא קו גרוע, לא רעש
            if not await self._drop() and unclear and not self.conv.ended:
                await self._speak_now(self.conv.not_heard())
            return
        waiting = self._busy and not player.heard()                      # התשובה בדרך, והלקוח עוד לא שמע ממנה כלום
        early = self._opening and player.remaining > 0.7 and is_hello(text)
        if early or is_backchannel(text) and (waiting or player.remaining > 0.7) or waiting and text.strip(" ?.!") in _IMPATIENT:
            log.debug("הקשבה: %s", text)
            await self._drop()
            return
        self._learn_voice(ear.audio())
        ended = self._clock() - ear.quiet
        self._forget_guess()
        self._prefix = []
        ear.close()
        if self._busy or player.remaining > 0.3:
            await self._cut()
        await self._answer(text, ended, heard)

    async def _answer(self, text: str, ended: float, heard: Heard | None = None) -> None:
        text, self._carry = f"{self._carry} {text}".strip(), ""
        self.player.stop()
        await self.out.notify("customer", text=text)
        if self.conv.ended:
            if self.conv.state.outcome in _FINAL or not self.conv.reopen(text):
                return
        self._opening, self._prompts, self._idle, self._bye = False, 0, 0.0, 0.0
        self._turn = asyncio.create_task(self._respond(text, ended, heard))

    def _learn_voice(self, audio: np.ndarray) -> None:
        """רמז למין הלקוח מגובה הקול. מצטבר, ורק כשהוא חד משמעי."""
        s = self.conv.state
        if s.gender or not self.conv.b.agent.guess_gender or sum(n for _, n in self._pitch) > 400:
            return
        hz, count = median_pitch(audio)
        if count >= 12:
            self._pitch.append((hz, count))
        total = sum(n for _, n in self._pitch)
        if total >= 30:
            mean = sum(h * n for h, n in self._pitch) / total
            s.voice_gender = "m" if mean < MALE_BELOW else "f" if FEMALE_ABOVE < mean < 300 else None

    async def _typed(self) -> None:
        """ספרות שהוקשו נחשבות לאמירה אחרי רווח קצר, או מיד עם סולמית."""
        if not self._digits.endswith("#") and self._clock() - self._digit_at < (0.6 if len(self._digits) >= 10 else 2.2):
            return
        digits, self._digits = self._digits.strip("#*"), ""
        if digits:
            if self._busy or self.player.active:
                await self._cut()
            await self._answer(digits, self._clock())

    # ------------------------------------------------------------ קטיעה

    async def _stop_turn(self) -> None:
        if self._turn and not self._turn.done():
            self._turn.cancel()
            await asyncio.gather(self._turn, return_exceptions=True)
        self._turn = None

    async def _cut(self) -> None:
        """הלקוח נכנס לדברי הסוכן. אם עוד לא שמע מהתשובה כלום, מבטלים אותה ועונים על כל דבריו יחד."""
        heard = self.player.stop()
        await self.out.clear()
        busy = self._busy
        await self._stop_turn()
        if heard:
            if busy:
                self.conv.abandon()
            self.conv.interrupted(heard)
        else:
            self._carry = f"{self._carry} {self.conv.rewind()}".strip()
        self._opening = False
        await self.out.notify("cut", heard=heard)

    # ------------------------------------------------------------ דיבור

    async def _respond(self, text: str, ended: float, heard: Heard | None) -> None:
        self.player.new_reply()
        await self._state("thinking")
        filler = asyncio.create_task(self._fill(ended))
        marks: dict[str, float] = {"stt": round(heard.took, 2)} if heard else {}
        try:
            async with contextlib.aclosing(self.conv.reply(text)) as sentences:
                async for say in sentences:
                    marks.setdefault("text", round(self._clock() - ended, 2))
                    await self._speak(say, filler)
        finally:
            filler.cancel()
        marks.setdefault("voice", round(self._clock() - ended, 2))
        while self.player.first_at is None and self.player.active:
            await asyncio.sleep(0.02)
        if self.player.first_at:
            wait = max(0.0, self.player.first_at - ended)
            self.waits.append(wait)
            await self.out.notify("timing", wait=round(wait, 2), **marks)
        await self.out.notify("card", **self.conv.card())
        if not self.conv.ended and (not self._warm or self._warm.done()):
            self._warm = asyncio.create_task(self.conv.warm())

    async def _speak(self, say: Say, filler: asyncio.Task | None = None) -> None:
        agent, who = self.conv.b.agent, self.conv.state.address
        await self.out.notify("agent", text=say.text, source=say.source)
        for part in split_sentences(say.text):
            audio = await self.mouth.say(self.conv.speech(part), agent.voice, who, agent.speed,
                                         keep=say.source == "scripted" and not self._personal(part))
            if filler:
                filler.cancel()
            self.player.add(audio, self.mouth.rate, part, self.tempo.gap)

    def _personal(self, text: str) -> bool:
        """משפט עם שם או טלפון של לקוח לא נשמר בזיכרון ההקראות."""
        name = (self.conv.state.name or "").split()
        return any(n in text for n in name) or sum(c.isdigit() for c in spoken_digits(text)) >= 7

    async def _speak_now(self, say: Say) -> None:
        self.player.new_reply()
        self._turn = asyncio.create_task(self._speak(say))

    async def _fill(self, ended: float) -> None:
        await asyncio.sleep(max(0.0, ended + self.tempo.filler - self._clock()))
        plan, agent = self.conv.last_plan, self.conv.b.agent
        if plan and plan.filler and not self.player.active:
            audio = await self.mouth.say(self.conv.speech(plan.filler), agent.voice, self.conv.state.address, agent.speed)
            self.player.add(audio, self.mouth.rate)

    # ------------------------------------------------------------ שקט

    async def _quiet_time(self) -> None:
        """אף אחד לא מדבר: פרידה, "שומעים אותי?", או סתם לחכות."""
        if self._busy or self.player.active:
            await self._state("speaking" if self.player.active else "thinking")
            return
        self._opening = False
        await self._state("listening")
        if self.conv.ended:
            self._bye += TICK
            if self._bye >= (0.3 if self.conv.state.outcome in _FINAL else self.tempo.linger):
                if self.conv.transfer and not await self.out.transfer(str(self.conv.b.handoff.get("phone", ""))):
                    await self._speak_now(self.conv.transfer_failed())
                    return
                self.hangup("הועבר לנציג" if self.conv.transfer else "השיחה הסתיימה")
            return
        self._idle += TICK
        if self._idle >= self.conv.patience:
            self._idle = 0.0
            self._prompts += 1
            await self._speak_now(self.conv.silence(self._prompts))
