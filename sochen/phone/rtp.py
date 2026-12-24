"""הקול עצמו בשיחת טלפון: מנות RTP של 20 מילישניות, הלוך ושוב."""

from __future__ import annotations

import asyncio
import random
import struct
from collections.abc import Callable

import numpy as np

from . import g711

FRAME = 320             # 20 מילישניות של PCM בקצב 8k, בבתים
_KEYS = "0123456789*#ABCD"
# רחש חלש מאוד במקום דממה מוחלטת. בקו שותק לגמרי אנשים חושבים שהשיחה נותקה
_HISS = (np.random.default_rng(7).normal(0, 18, 8000).clip(-60, 60).astype("<i2")).tobytes()


class Rtp(asyncio.DatagramProtocol):
    def __init__(self):
        self.remote: tuple[str, int] | None = None
        self.codec, self.digits = 8, 101
        self.on_audio: Callable[[bytes], None] = lambda pcm: None
        self.on_digit: Callable[[str], None] = lambda d: None
        self.held = False
        self.packets = 0                       # כמה מנות שמע התקבלו
        self._out = bytearray()
        self._seq, self._ts, self._ssrc = random.randrange(1 << 15), random.randrange(1 << 31), random.randrange(1 << 32)
        self._next: int | None = None          # המספר הסידורי הבא שמצפים לו
        self._source = -1                      # מזהה הזרם שמגיע. מתחלף כשהשיחה מועברת לצד אחר
        self._early: dict[int, bytes] = {}     # מנות שהקדימו את תורן
        self._last_digit = -1
        self._locked = False
        self._task: asyncio.Task | None = None
        self._talking = False

    @classmethod
    async def open(cls, host: str = "0.0.0.0", ports: tuple[int, int] = (41000, 41998)) -> Rtp:
        loop = asyncio.get_running_loop()
        for port in random.sample(range(ports[0], ports[1], 2), min(40, (ports[1] - ports[0]) // 2)):
            try:
                _, self = await loop.create_datagram_endpoint(cls, local_addr=(host, port))
                return self
            except OSError:
                continue
        raise OSError("לא נמצא פורט פנוי לשמע")

    def connection_made(self, transport) -> None:
        self.transport = transport
        self.port = transport.get_extra_info("sockname")[1]

    def error_received(self, exc) -> None:      # ICMP מצד שעוד לא פתח את הפורט שלו. לא תקלה
        pass

    # ---- שליחה

    def start(self, host: str, port: int, codec: int, digits: int | None) -> None:
        self.remote, self.codec, self.digits, self._locked = (host, port), codec, digits or 101, False
        self._task = self._task or asyncio.get_running_loop().create_task(self._pump())

    def send(self, pcm: bytes) -> None:
        self._out += pcm

    def clear(self) -> None:
        self._out.clear()

    @property
    def queued(self) -> float:
        return len(self._out) / 16000

    async def _pump(self) -> None:
        """שולח מנה כל 20 מילישניות, גם כשהסוכן שותק: יש מרכזיות שמנתקות קו דומם."""
        loop = asyncio.get_running_loop()
        due = loop.time()
        while True:
            due += 0.02
            await asyncio.sleep(max(0.0, due - loop.time()))
            if loop.time() - due > 0.5:          # המחשב נתקע. אין טעם לירות את כל מה שהצטבר
                due = loop.time()
            pcm = bytes(self._out[:FRAME])
            del self._out[:FRAME]
            talking = bool(pcm)
            if len(pcm) < FRAME:
                at = 2 * random.randrange(8000 - FRAME // 2)
                pcm += _HISS[at: at + FRAME - len(pcm)]
            mark = 0x80 if talking and not self._talking else 0
            self._talking = talking
            self._packet(self.codec | mark, g711.encode(pcm, self.codec))
            self._ts = (self._ts + 160) & 0xFFFFFFFF

    def _packet(self, kind: int, payload: bytes) -> None:
        if self.remote and not self.held:
            self._seq = (self._seq + 1) & 0xFFFF
            self.transport.sendto(struct.pack("!BBHII", 0x80, kind, self._seq, self._ts, self._ssrc) + payload, self.remote)

    # ---- קבלה

    def datagram_received(self, data: bytes, addr) -> None:
        if len(data) < 12 or data[0] >> 6 != 2 or not self.remote:
            return
        kind, seq = data[1] & 0x7F, struct.unpack_from("!H", data, 2)[0]
        if kind not in (self.codec, self.digits, 8, 0):
            return
        if not self._locked:                    # מאחורי נתב, הכתובת האמיתית היא זו שממנה באמת מגיע הקול
            self.remote, self._locked = addr, True
        elif addr != self.remote:
            return
        start = 12 + 4 * (data[0] & 15)
        if data[0] & 0x10 and len(data) >= start + 4:
            start += 4 + 4 * struct.unpack_from("!H", data, start + 2)[0]
        payload = data[start: len(data) - data[-1] if data[0] & 0x20 else len(data)]
        if kind == self.digits:
            stamp = struct.unpack_from("!I", data, 4)[0]
            if payload and payload[0] < 16 and stamp != self._last_digit:
                self._last_digit = stamp        # אותה הקשה נשלחת שוב ושוב עם אותה חותמת זמן
                self.on_digit(_KEYS[payload[0]])
            payload = b""                       # תופס את מקומו ברצף, בלי שמע
        self.packets += 1
        if (source := struct.unpack_from("!I", data, 8)[0]) != self._source:
            self._source, self._next = source, None
            self._early.clear()
        self._order(seq, g711.decode(payload, kind) if payload else b"")

    def _order(self, seq: int, pcm: bytes) -> None:
        """מחזיר מנות לסדר הנכון. מנה שאבדה מתמלאת בשקט אחרי שלוש שהגיעו בלעדיה."""
        if self._next is None:
            self._next = seq
        ahead = (seq - self._next) & 0xFFFF
        if ahead > 0x8000:
            return                              # הגיעה מאוחר מדי
        if ahead > 100:                         # הצד השני התחיל לספור מחדש
            self._early.clear()
            self._next, ahead = seq, 0
        self._early[seq] = pcm
        while self._early:
            if self._next in self._early:
                if chunk := self._early.pop(self._next):
                    self.on_audio(chunk)
            elif len(self._early) >= 3:
                self.on_audio(b"\0" * FRAME)
            else:
                break
            self._next = (self._next + 1) & 0xFFFF

    def close(self) -> None:
        if self._task:
            self._task.cancel()
        self.transport.close()
