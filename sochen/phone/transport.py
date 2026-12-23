"""מחבר בין שיחת טלפון לבין מנוע השיחה, ומטפל בהעברה לנציג אנושי."""

from __future__ import annotations

import asyncio
import contextlib
from typing import Any

import numpy as np

from ..audio.pcm import to_pcm
from .line import Call, CallFailed


def _tone(hz: float, seconds: float, level: float, rate: int = 8000) -> bytes:
    t = np.arange(int(rate * seconds)) / rate
    edge = np.clip(np.minimum(t, seconds - t) / 0.02, 0, 1)
    return to_pcm((level * edge * np.sin(2 * np.pi * hz * t)).astype(np.float32))


_RINGBACK = _tone(400, 1.0, 0.08)              # צליל חיוג ישראלי: שנייה צליל, שלוש שניות שקט


class PhoneTransport:
    rate, lead = 8000, 0.06

    def __init__(self, call: Call):
        self.call = call
        self._handed = False

    async def send(self, pcm: bytes) -> None:
        self.call.rtp.send(pcm)

    async def clear(self) -> None:
        self.call.rtp.clear()

    async def notify(self, kind: str, **data: Any) -> None:
        pass

    async def transfer(self, number: str) -> bool:
        """קודם מבקשים מהמרכזייה להעביר. אם היא לא תומכת בזה, מחייגים לנציג ומחברים את שני הקווים כאן."""
        if await self.call.transfer(number):
            return True
        ringing = asyncio.create_task(self._ring())
        try:
            other = await self.call.line.dial(number, 25)
        except CallFailed:
            return False
        finally:
            ringing.cancel()
        if self.call.ended.is_set():
            await other.hangup()
            return False
        self._handed = True
        self.call.rtp.clear()
        self.call.rtp.on_audio, other.rtp.on_audio = other.rtp.send, self.call.rtp.send
        self._bridge = asyncio.create_task(self._until_done(other))
        return True

    async def _ring(self) -> None:
        """בזמן שמחייגים לנציג הלקוח שומע צלצול רגיל, ולא שקט."""
        while not self.call.ended.is_set():
            self.call.rtp.send(_RINGBACK)
            await asyncio.sleep(4)

    async def _until_done(self, other: Call) -> None:
        ends = [asyncio.create_task(c.ended.wait()) for c in (self.call, other)]
        await asyncio.wait(ends, return_when=asyncio.FIRST_COMPLETED)
        for t in ends:
            t.cancel()
        for c in (self.call, other):
            with contextlib.suppress(CallFailed):
                await c.hangup()

    async def close(self) -> None:
        if not self._handed:
            # המילה האחרונה כבר נשלחה מהסוכן, אבל עוד מתנגנת אצל הלקוח
            await asyncio.sleep(min(0.4, self.call.rtp.queued + 0.1))
            await self.call.hangup()
