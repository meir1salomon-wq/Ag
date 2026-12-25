"""שיחה קולית אחת: מקשיבה, מחליטה מתי הלקוח סיים, עונה, ומפסיקה מיד כשקוטעים אותה.

אותה מחלקה משרתת שיחה מהדפדפן ושיחת טלפון. מי שמתקשר אליה רק מזרים אליה שמע (``feed``) ומקבל שמע בחזרה.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import random
import re
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from typing import Any, Protocol

import numpy as np

from ..audio.echo import similarity
from ..audio.pcm import FRAME, RATE, Resampler, from_pcm, louder
from ..audio.pitch import FEMALE_ABOVE, MALE_BELOW, median_pitch
from ..audio.record import Recorder, compress
from ..audio.vad import Vad
from ..brain.conversation import Conversation, Say
from ..brain.phrases import pace
from ..hebrew.parse import spoken_digits
from ..hebrew.sentences import split_sentences
from ..hebrew.turns import INCOMPLETE, completeness, invites_story, is_backchannel, is_hello, is_noise, pause_after
from ..brain.playbook import LINES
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
    notice: float = 0.25          # קול של הלקוח באמצע דברי הסוכן: אחרי כמה זמן הסוכן מנמיך מעט
    barge: float = 0.45           # ואחרי כמה הוא נעצר ומקשיב. ההמשך נשמר, למקרה שזה היה רק "אהה"
    barge_opening: float = 1.1    # בפתיחה יש גילוי נאות, אז "הלו?" קצר לא עוצר אותה
    filler: float = 1.1           # שתיקה שאחריה נאמרת מילת גישור, אם עוד אין תשובה
    filler_slow: float = 0.6      # אותו דבר כשהמודל איטי ממילא, ואז אין טעם לחכות
    react: float = 1.5            # כמה לחכות לתגובה אישית של המודל, כשהמשך התשובה כבר מוכן
    nod: float = 5.0              # אחרי כמה שניות של סיפור הסוכן משמיע "אהה" בזמן שהלקוח נושם
    hum: float = 1.2              # תמלול איטי: אחרי כמה שקט משמיעים "אהה", כדי שלא יחשוב שהקו מת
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
        if conv.llm is None and hasattr(mouth, "ready"):
            conv.director.ready = self._ready
        self.ear = Ear(vad or Vad())
        self.player = Player(self._send, transport.rate, transport.lead)
        self.recorder = Recorder(recording) if recording else None
        self._in = Resampler(transport.rate, RATE)
        self._rest = np.zeros(0, np.float32)
        self._odd = b""
        self._frames: asyncio.Queue[np.ndarray | None] = asyncio.Queue(maxsize=round(2 / TICK))
        self._silent_ticks = 0
        self._lost_audio = False
        self._recovering = False
        self._clean = 0.0
        self.overruns = 0
        self._early_reply = False
        self._turn: asyncio.Task | None = None
        self._guess: asyncio.Task | None = None      # תמלול מוקדם של האמירה הנוכחית
        self._parts: list[tuple[asyncio.Task[Heard], float]] = []      # חלקים מאמירה ארוכה שעוד מתומללים, וכמה דיבור יש בכל אחד
        self._prefix: list[str] = []                 # וחלקים שכבר תומללו. "…" הוא חלק שלא הובן
        self._carry = ""                             # דברי לקוח שהתשובה עליהם בוטלה כי הוא המשיך לדבר
        self._hummed = False
        self._warm: asyncio.Task | None = None
        self._opening = True
        self._idle = self._bye = self._heard_at = 0.0
        self._pitch: list[tuple[float, int]] = []
        self._digits, self._digit_at = "", 0.0
        self._echoes = 0
        self._over = 0.0                             # כמה עוד נשאר לסוכן לומר כשהלקוח נכנס לדבריו
        self._story = 0.0                            # כמה זמן הלקוח מדבר מאז ששמע אותנו
        self._thinking: list[float] = []             # כמה זמן לקח למודל להתחיל לענות
        self._rng = random.Random()
        self._ending = "."                           # במה נגמר המשפט הקודם
        self._last_state = ""
        self._hint = conv.b.hotwords()
        conv.think_within = self.tempo.react
        conv.hurry = lambda: self.player.remaining < 0.6
        self.answers: list[float] = []               # בלי גישור ובלי הקדמה
        self.waits: list[float] = []                 # זמן מסוף דברי הלקוח עד הצליל הראשון, כולל גישור
        self.closed = False
        self.reason = ""

    # ------------------------------------------------------------ ממשק למי שמחזיק את הקו

    def feed(self, pcm: bytes) -> None:
        """שמע מהלקוח, בכל גודל."""
        if self.closed or not pcm:
            return
        if self._odd:
            pcm = self._odd + pcm
        self._odd = pcm[-1:] if len(pcm) % 2 else b""
        # משאירים רק סוף קצר גם אם קיבלנו בבת אחת כמה שניות של שמע.
        capacity = round(self._frames.maxsize * TICK * self.out.rate) * 2
        if len(pcm) > capacity + 1:
            end = len(pcm) - len(self._odd)
            pcm = pcm[end - capacity:end]
            self._overflow()
        x = np.concatenate([self._rest, self._in(from_pcm(pcm))])
        whole = len(x) // FRAME * FRAME
        if self._frames.qsize() + whole // FRAME > self._frames.maxsize:
            self._overflow()
        for i in range(0, whole, FRAME):
            self._frames.put_nowait(x[i: i + FRAME])
        self._rest = x[whole:].copy()

    def _overflow(self) -> None:
        # אסור לחבר חלקי אמירה משני צדי הפער, במיוחד כשעלולה להיעלם שלילה.
        while not self._frames.empty():
            self._frames.get_nowait()
        self._lost_audio = True
        self.overruns += 1

    def digit(self, d: str) -> None:
        """הלקוח הקיש ספרה."""
        self._digits += d
        self._digit_at = self._clock()

    def hangup(self, reason: str = "הלקוח ניתק") -> None:
        if not self.closed:
            self.closed, self.reason = True, reason
            if self._frames.full():
                self._frames.get_nowait()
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
                frame = await self._next_frame()
                if self.closed:
                    break
                await self._hear(frame)
                if self._clock() - started > self.tempo.limit:
                    self.hangup("השיחה הגיעה לאורך המרבי")
        finally:
            self.closed = True
            tasks = [t for t in (self._turn, self._guess, self._warm, playing, *(t for t, _ in self._parts)) if t]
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
            raw = self.recorder.close()
            if self.conv.noticed and not self.conv.state.off_record:
                path = await asyncio.to_thread(compress, raw)
            else:                                    # ענה מישהו אחר, הקו נותק לפני הגילוי הנאות, או שהלקוח ביקש. לא שומרים
                raw.unlink(missing_ok=True)
        result = await self.conv.finish()
        wait = round(median(self.waits), 2) if self.waits else None
        answer = round(median(self.answers), 2) if self.answers else None
        self.conv.store.update_call(self.conv.id, recording=str(path) if path else None,
                                    wave=json.dumps(self.recorder.outline()) if path else None,
                                    wait=wait, answer_wait=answer)
        return result | {"wait": wait, "answer_wait": answer, "reason": self.reason}

    async def _next_frame(self) -> np.ndarray:
        # בשקט מוחלט לא אמורים לחלוף 150 מ״ש עבור כל 32 מ״ש בשעון השיחה.
        if self._silent_ticks:
            self._silent_ticks -= 1
            return _SILENCE
        try:
            frame = await asyncio.wait_for(self._frames.get(), 3 * TICK)
        except TimeoutError:
            self._silent_ticks = 2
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
        if self.closed or self._lost_audio or self.ear.voiced < 1.8:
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
        if self._lost_audio:
            self._lost_audio, self._recovering, self._clean = False, True, 0.0
            self._carry = self._digits = ""
            self.conv.state.order_turn = 0
            await self._drop()
            await self.out.notify("audio_gap", overruns=self.overruns)
        if self._recovering:
            self._clean = self._clean + TICK if self.ear.vad(frame) < 0.35 else 0.0
            if self._clean >= 0.6:
                self._recovering = False
                self.ear.close()
                if not self._busy and not self.player.active and not self.conv.ended:
                    await self._speak_now(self.conv.not_heard())
            return
        if self._digits:
            await self._typed()
        ear, player, tempo = self.ear, self.player, self.tempo
        if ear.open:
            self._heard_at = self._clock()
        if ear.push(frame):
            self._heard_at = self._clock()
            self._idle = self._bye = 0.0
            self._over = player.remaining
            self._early_reply = bool(self.conv.state.waiting == "order_ok" and (self._busy or player.active))
            if (self._busy or player.active) and (player.first_at is None or player.first_at >= self._clock()):
                await self._pause_playback()
            elif player.active and self._echoes:
                player.duck(0.3)                     # בקו הזה הסוכן שומע את עצמו, אז מנמיכים מיד
        if not ear.open:
            await self._quiet_time()
            return
        talking = player.active and not player.paused
        await self._state("speaking" if talking else "listening")

        if talking and ear.run > 0:
            if ear.voiced >= (tempo.barge_opening if self._opening else tempo.barge):
                if self._own_voice(0.6):
                    await self._drop()
                    return
                await self._pause_playback()
            elif ear.voiced >= tempo.notice and not self._echoes:
                player.duck(0.55)
        elif talking and ear.quiet > 0.12:
            player.duck(1.0)
        if ear.run > 0:
            self._story += TICK

        if ear.quiet < tempo.peek:
            self._forget_guess()
            self._gather()
            if chunk := ear.take_chunk(tempo.long):
                self._parts.append((asyncio.create_task(self._transcribe(chunk[0])), chunk[1]))
            return
        if not self._guess:
            self._guess = asyncio.create_task(self._transcribe(ear.audio()))
        if not self._gather() or not self._guess.done():
            # תמלול איטי: קול קצר שאחריו שקט הוא כמעט תמיד "אהה", אז לא משאירים את הלקוח בדממה
            if player.paused and player.heard() and ear.quiet > 0.7 and ear.voiced < 0.9:
                player.resume()
            elif ear.quiet > tempo.hum and ear.voiced > 0.8 and not self._hummed:
                self._hummed = True
                await self._nod(self._story > 0)
            return
        failed = self._guess.exception()
        heard = Heard("", 1.0, -9.0) if failed else self._guess.result()
        if self._prefix and is_noise(heard.text, heard.no_speech, heard.logprob):
            heard = Heard("…" if ear.spoken > 0.6 else "", took=heard.took)      # הסוף לא הובן. עונים על מה שכן
        text = " ".join([*self._prefix, heard.text]).strip()
        if failed and not self._prefix or "…" in text and len(re.findall(r"[א-תA-Za-z0-9]+", text)) < 3:
            if not await self._drop():
                await self._speak_now(self.conv.not_heard())
            return
        if await self._only_sound(text, heard):
            return
        if player.active and player.heard():
            await self._pause_playback()
        s = self.conv.state
        story = not s.waiting and invites_story(self.conv.director.last_reply)
        think, speak = pause_after(text, s.waiting, story, ear.rhythm)
        if ear.quiet >= think:
            await self._heard(text, heard, speak)
        elif ear.quiet > 0.3 and completeness(text) == INCOMPLETE and not s.waiting:
            await self._nod()

    async def _transcribe(self, audio: np.ndarray) -> Heard:
        try:
            return await self.stt.transcribe(audio, self._hint)
        except Exception:                            # noqa: BLE001 - תקלה רגעית לא עולה ללקוח בחצי מהסיפור שלו
            log.exception("התמלול נכשל, מנסים שוב")
            return await self.stt.transcribe(audio, self._hint)

    def _gather(self) -> bool:
        """אוסף את החלקים שתומללו, לפי הסדר. מחזיר False כשיש עוד חלק בדרך."""
        while self._parts and self._parts[0][0].done():
            task, spoken = self._parts.pop(0)
            part = None if task.exception() else task.result()
            if part and not is_noise(part.text, part.no_speech, part.logprob):
                self._prefix.append(part.text)
            elif spoken > 0.6:                       # דיברו ולא הבנו מה. שקט או רעש בלי דיבור הם לא חור
                self._prefix.append("…")
        return not self._parts

    async def _pause_playback(self) -> None:
        if not self.player.paused:
            self.player.pause_and_reclaim()
            await self.out.clear()

    def _own_voice(self, seconds: float) -> bool:
        """האם מה שנשמע הוא הסוכן עצמו, שחזר דרך הרמקול."""
        if similarity(self.ear.last(seconds), self.player.past(min(2.0, seconds + 0.8))) <= 0.14:
            return False
        self._echoes += 1
        log.info("הד של הסוכן עצמו, לא קטיעה")
        return True

    async def _only_sound(self, text: str, heard: Heard) -> bool:
        """רעש, הד או "אהה" של הקשבה: לא תור של הלקוח. הסוכן ממשיך מאיפה שעצר."""
        ear, player = self.ear, self.player
        if is_noise(text, heard.no_speech, heard.logprob) or ear.voiced < 0.13:
            unclear = ear.voiced > 1.2               # דיבור ארוך שלא הובן הוא קו גרוע, לא רעש
            if not await self._drop() and unclear and not self.conv.ended:
                await self._speak_now(self.conv.not_heard())
            return True
        ahead = max(self._over, player.remaining) > 0.8 if player.active else self._over > 0.8
        if not (player.active or self._busy):
            return False
        waiting = not player.heard()                 # התשובה בדרך, והלקוח עוד לא שמע ממנה כלום
        if ahead and not waiting and self._own_voice(min(1.2, ear.voiced + 0.2)) \
                or self._opening and ahead and is_hello(text) \
                or is_backchannel(text) and (waiting or ahead) or waiting and text.strip(" ?.!") in _IMPATIENT:
            log.debug("הקשבה: %s", text)
            await self._drop()
            return True
        return False

    async def _nod(self, now: bool = False) -> None:
        """הלקוח מספר משהו ארוך ועצר לנשום, או שהתמלול מתעכב. "אהה" קטן אומר לו שיש מי שמקשיב."""
        lines = self.conv.b.lines.get("nod") or LINES["nod"]
        if self._story < self.tempo.nod and not now or self._busy or self.player.active or not lines:
            return
        self._story = 0.0
        agent = self.conv.b.agent
        audio = await self.mouth.say(self.conv.speech(self._rng.choice(lines)), agent.voice, self.conv.state.address, agent.speed, keep=True)
        self.player.murmur(louder(audio, self.conv.state.loud), self.mouth.rate)

    def _forget_guess(self) -> None:
        if self._guess:
            self._guess.cancel()
            self._guess = None

    async def _drop(self) -> bool:
        """מה שנשמע לא היה אמירה של הלקוח. ממשיכים מאיפה שהיינו. מחזיר True אם יש תשובה בדרך."""
        self._forget_guess()
        for task, _ in self._parts:
            task.cancel()
        self._parts, self._prefix, self._hummed = [], [], False
        self.ear.close()
        self.player.resume()
        if self._carry:                    # התשובה כבר בוטלה בגלל הרעש, אז עונים מחדש
            await self._answer("", self._clock())
        return self._busy or self.player.active

    async def _heard(self, text: str, heard: Heard, speak: float) -> None:
        """הלקוח סיים אמירה. ``speak``: כמה שקט צריך מסוף דבריו לפני שעונים."""
        ear, player = self.ear, self.player
        if self._early_reply:
            # גם אם ההקראה הספיקה להסתיים בזמן התמלול, התשובה התחילה לפניה.
            self.conv.state.order_turn = 0
        self._learn_voice(ear.audio())
        ended = self._clock() - ear.quiet
        self._forget_guess()
        text = self.conv.hear(text, () if self._prefix else heard.others, sure=heard.logprob > -0.1)
        self._prefix, self._hummed = [], False
        ear.close()
        if self._busy or player.paused and player.active or player.remaining > 0.3:
            await self._cut()
        if self._story >= self.tempo.nod and speak > 0.5:
            await self._nod()
            speak = max(speak, 0.9)                  # "אהה", רגע של מקום להמשיך, ורק אז עונים
        await self._answer(text, ended, heard, speak)

    async def _answer(self, text: str, ended: float, heard: Heard | None = None, speak: float = 0.0) -> None:
        text, self._carry = f"{self._carry} {text}".strip(), ""
        self.player.stop()
        await self.out.notify("customer", text=text)
        if self.conv.ended:
            if self.conv.state.outcome in _FINAL or not self.conv.reopen(text):
                return
        self._opening, self._idle, self._bye = False, 0.0, 0.0
        self._turn = asyncio.create_task(self._respond(text, ended, heard, ended + speak))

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
        busy = self._busy
        await self._stop_turn()
        if heard:
            if busy:
                self.conv.abandon()
            self.conv.interrupted(heard)
        else:
            await self.out.clear()
            self._carry = f"{self._carry} {self.conv.rewind()}".strip()
        self._opening = False
        await self.out.notify("cut", heard=heard)

    # ------------------------------------------------------------ דיבור

    async def _respond(self, text: str, ended: float, heard: Heard | None, start: float) -> None:
        player = self.player
        player.new_reply()
        player.hold(start)
        await self._state("thinking")
        began, filler = self._clock(), asyncio.create_task(self._fill(ended))
        marks: dict[str, float] = {"stt": round(heard.took, 2)} if heard else {}
        try:
            async with contextlib.aclosing(self.conv.reply(text)) as sentences:
                async for say in sentences:
                    if "text" not in marks and say.source != "lead":
                        marks["text"] = round(self._clock() - ended, 2)
                        player.hold(max(start, ended + self.conv.last_plan.beat) if self.conv.last_plan else start)
                    if say.source == "llm" and "llm" not in marks:
                        marks["llm"] = round(self._clock() - began, 2)
                        self._thinking.append(marks["llm"])
                    await self._speak(say, filler if say.source != "lead" else None)
        finally:
            filler.cancel()
        marks.setdefault("voice", round(self._clock() - ended, 2))
        while player.answer_at is None and player.active:
            await asyncio.sleep(0.02)
        if player.first_at:
            wait = max(0.0, player.first_at - ended)
            if player.answer_at is not None:
                self.answers.append(max(0.0, player.answer_at - ended))
                marks["answer"] = round(self.answers[-1], 2)
            self.waits.append(wait)
            await self.out.notify("timing", wait=round(wait, 2), **marks)
        self._story = 0.0
        await self.out.notify("card", **self.conv.card())
        if not self.conv.ended and self.conv.stale and (not self._warm or self._warm.done()):
            self._warm = asyncio.create_task(self.conv.warm())

    async def _speak(self, say: Say, filler: asyncio.Task | None = None) -> None:
        agent, who = self.conv.b.agent, self.conv.state.address
        await self.out.notify("agent", text=say.text, source=say.source)
        for part in split_sentences(say.text):
            audio = await self.mouth.say(self.conv.speech(part), agent.voice, who, agent.speed * pace(part) * self.conv.state.pace,
                                         keep=say.source != "llm" and not self._personal(part))
            if filler:
                filler.cancel()
            self.player.add(louder(audio, self.conv.state.loud), self.mouth.rate, part, self._breath(), answer=say.source != "lead")
            self._ending = part[-1:]

    def _ready(self, text: str) -> bool:
        agent, who = self.conv.b.agent, self.conv.state.address
        return all(self.mouth.ready(self.conv.speech(x), agent.voice, who, agent.speed * pace(x) * self.conv.state.pace) for x in split_sentences(text))

    def _breath(self) -> float:
        """הרווח לפני המשפט הבא. קצר אחרי פסיק, ארוך יותר אחרי נקודה, ואף פעם לא בדיוק אותו דבר."""
        return self._rng.uniform(0.05, 0.14) if self._ending in ",:–-" else self._rng.uniform(0.18, 0.42)

    def _personal(self, text: str) -> bool:
        """משפט עם שם או טלפון של לקוח לא נשמר בזיכרון ההקראות."""
        name = (self.conv.state.name or "").split()
        return any(n in text for n in name) or sum(c.isdigit() for c in spoken_digits(text)) >= 7

    async def _speak_now(self, say: Say) -> None:
        self.player.new_reply()
        self._turn = asyncio.create_task(self._speak(say))

    async def _fill(self, ended: float) -> None:
        """המודל מתעכב: קודם מילה קצרה, ואם צריך גם משפט קצר. הלקוח אף פעם לא נשאר מול שתיקה ארוכה."""
        conv, player, agent = self.conv, self.player, self.conv.b.agent
        recent = sorted(self._thinking[-5:])
        slow = bool(recent) and recent[len(recent) // 2] > 0.9
        for wait, key in ((self.tempo.filler_slow if slow else self.tempo.filler, ""), (1.8, "wait_short"), (2.6, "wait_long")):
            while player.active or player.paused or (left := max(ended, player.quiet_since) + wait - self._clock()) > 0:
                await asyncio.sleep(0.05 if player.active or player.paused else left)
            words = conv.director.line(key) if key else conv.last_plan.filler if conv.last_plan else ""
            if words:
                audio = await self.mouth.say(conv.speech(words), agent.voice, conv.state.address, agent.speed, keep=True)
                player.add(louder(audio, conv.state.loud), self.mouth.rate)

    # ------------------------------------------------------------ שקט

    async def _quiet_time(self) -> None:
        """אף אחד לא מדבר: פרידה, "שומעים אותי?", או סתם לחכות."""
        if self._busy or self.player.active:
            if self.player.paused:
                self.player.resume()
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
        # שמע שמגיע במכה אחרי תקיעה מריץ את מונה השקט מהר מהשעון. שואלים "שומעים אותי?" רק אם באמת עבר הזמן מאז הצליל האחרון
        since = max(self._heard_at, self.player.quiet_since)
        if self._idle >= self.conv.patience and self._clock() - since >= 0.95 * self.conv.patience:
            self._idle = 0.0
            await self._speak_now(self.conv.silence())
