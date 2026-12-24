import asyncio
import re
from datetime import datetime
from pathlib import Path

import pytest

from sochen.brain.business import load_all
from sochen.brain.conversation import Conversation
from sochen.brain.playbook import LINES
from sochen.store import Store

ROOT = Path(__file__).parent.parent
NOW = datetime(2026, 12, 23, 11, 20)          # יום רביעי
Conversation.strict = True                    # תקלה בקוד מפילה בדיקה, ולא מתחבאת מאחורי "סליחה, לא שמעתי"


def says(text: str, *keys: str) -> bool:
    """האם נאמרה אחת השורות האלה מתוך lines.yaml, באיזה ניסוח שיהיה. כך הבדיקות בודקות מה קרה, ולא באילו מילים."""
    def part(x: str) -> str:
        if x[:1] == "$":
            return ".{0,120}?"
        return "(?:" + "|".join(map(re.escape, x[1:-1].split("|"))) + ")" if x[:1] in ("<", "{") else re.escape(x)
    return any(re.search("".join(map(part, re.split(r"(<[^>]*>|\{[^}]*\}|\$[a-z]+)", option))), text)
               for key in keys for option in ([LINES[key]] if isinstance(LINES[key], str) else LINES[key]))


class FakeLLM:
    """מודל שפה מדומה: מחזיר את התשובות שניתנו לו לפי הסדר, ומתעד מה נשאל."""

    def __init__(self, *replies: str):
        self.replies = list(replies)
        self.calls: list[list[dict]] = []
        self.last = {"first_token": 0.1, "total": 0.2, "tokens": 5}

    async def stream(self, messages, max_tokens=0, temperature=None, stop=None):
        self.calls.append(messages)
        text = self.replies.pop(0) if self.replies else "הבנתי אותך לגמרי."
        for piece in re.findall(r"\S+\s*", text):
            await asyncio.sleep(0)
            yield piece

    async def json(self, messages, schema, max_tokens=0):
        return {"summary": "סיכום", "interest": "פילאטיס", "next_step": ""}

    async def warm(self, messages):
        pass


class Call:
    """שיחה לבדיקות: ``say`` שולח משפט של לקוח ומחזיר את כל מה שהסוכן ענה."""

    def __init__(self, business, *replies, direction="inbound", phone=None, store=None, now=NOW, name="", seed=1):
        self.llm, self.store = FakeLLM(*replies), store or Store()
        self.c = Conversation(business, self.llm, self.store, direction=direction, phone=phone, now=lambda: now, seed=seed, name=name)
        self.greeting = self.c.opening().text

    def say(self, text: str) -> str:
        async def go():
            return " ".join([s.text async for s in self.c.reply(text)])
        return asyncio.run(go())

    def talk(self, *lines: str) -> str:
        return [self.say(x) for x in lines][-1]

    def finish(self) -> dict:
        return asyncio.run(self.c.finish())

    @property
    def plan(self):
        return self.c.last_plan

    @property
    def note(self) -> str:
        """ההנחיה האחרונה שהמודל קיבל."""
        return self.llm.calls[-1][-1]["content"]

    @property
    def s(self):
        return self.c.state


@pytest.fixture(scope="session")
def businesses():
    return load_all(ROOT / "businesses")


@pytest.fixture
def studio(businesses):
    return lambda *a, **k: Call(businesses["studio-liba"], *a, **k)


@pytest.fixture
def isp(businesses):
    return lambda *a, **k: Call(businesses["galnet"], *a, **k)
