"""חיבור למודל שפה מקומי: Ollama, llama.cpp, LM Studio, vLLM — כל שרת שמדבר את פרוטוקול OpenAI."""

from __future__ import annotations

import json
import logging
import time
from collections.abc import AsyncIterator
from typing import Any

import httpx

log = logging.getLogger("sochen.llm")
_KEPT = 110 * 60                         # Ollama מפנה את המודל מהזיכרון אחרי שעתיים בלי שימוש


class LLMError(RuntimeError):
    pass


SHOTS = "\n===\n"


def unfold(messages: list[dict]) -> list[dict]:
    """דוגמאות שכתובות בסוף ההנחיות נכנסות כתורות אמיתיים בשיחה. מודל קטן מחקה תורות הרבה יותר טוב מאשר תיאור."""
    if not messages or SHOTS not in messages[0]["content"]:
        return messages
    rules, shown = messages[0]["content"].split(SHOTS, 1)
    pairs = [(line[5:].strip(), "user" if line.startswith("אדם:") else "assistant") for line in shown.splitlines() if line[:5] in ("אדם: ", "אתה: ")]
    return [{**messages[0], "content": rules}, *({"role": who, "content": said} for said, who in pairs), *messages[1:]]


class LLM:
    def __init__(self, base_url: str = "http://127.0.0.1:11434", model: str = "gemma4:12b", kind: str = "ollama",
                 temperature: float = 0.6, context: int = 8192, timeout: float = 60.0, api_key: str = "", economy: bool = True):
        """``kind`` הוא "ollama" (ממשק מקורי, מאפשר לקבוע גודל הקשר) או "openai" לכל שרת תואם."""
        self.economy = economy
        self.kind, self.model, self.temperature, self.context = kind, model, temperature, context
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self.http = httpx.AsyncClient(base_url=base_url.rstrip("/"), headers=headers, trust_env=False,
                                      timeout=httpx.Timeout(timeout, connect=5.0))
        self.last: dict[str, float] = {}
        self.rate = 0.0                                      # חלקי מילה בשנייה, בממוצע מתעדכן
        self._read: tuple[str, float] = ("", 0.0)            # ההנחיה שהמודל קרא אחרונה, ומתי

    async def close(self) -> None:
        await self.http.aclose()

    def knows(self, system: str) -> bool:
        """האם המודל כבר קרא את המידע של העסק הזה, והוא עוד בזיכרון שלו. אם כן, אין מה לחמם."""
        return self._read[0] == system and time.monotonic() - self._read[1] < _KEPT

    def _body(self, messages: list[dict], max_tokens: int, temperature: float | None, schema: dict | None,
              stop: list[str] | None, stream: bool) -> tuple[str, dict[str, Any]]:
        t, messages = self.temperature if temperature is None else temperature, unfold(messages)
        if self.kind == "ollama":
            body = {"model": self.model, "messages": messages, "stream": stream, "think": False, "keep_alive": "2h",
                    "options": {"num_predict": max_tokens, "temperature": t, "top_p": 0.92, "num_ctx": self.context,
                                "repeat_penalty": 1.05, **({"stop": stop} if stop else {})}}
            if schema:
                body["format"] = schema
            return "/api/chat", body
        body = {"model": self.model, "messages": messages, "stream": stream, "max_tokens": max_tokens, "temperature": t,
                "top_p": 0.92, "cache_prompt": True, "chat_template_kwargs": {"enable_thinking": False}}
        if stop:
            body["stop"] = stop
        if schema:
            body["response_format"] = {"type": "json_schema", "json_schema": {"name": "result", "strict": True, "schema": schema}}
        return "/v1/chat/completions", body

    async def stream(self, messages: list[dict], max_tokens: int = 140, temperature: float | None = None,
                     stop: list[str] | None = None) -> AsyncIterator[str]:
        """מחזיר את התשובה חתיכה חתיכה, כדי שאפשר יהיה להתחיל לדבר לפני שהיא הושלמה."""
        path, body = self._body(messages, max_tokens, temperature, None, stop, True)
        started, first, count = time.perf_counter(), None, 0
        try:
            async with self.http.stream("POST", path, json=body) as r:
                if r.status_code != 200:
                    raise LLMError(f"{r.status_code}: {(await r.aread())[:300].decode(errors='replace')}")
                async for line in r.aiter_lines():
                    if not line:
                        continue
                    if self.kind != "ollama":
                        if not line.startswith("data:"):
                            continue
                        line = line[5:].strip()
                        if line == "[DONE]":
                            break
                    d = json.loads(line)
                    if d.get("error"):
                        raise LLMError(str(d["error"])[:300])
                    piece = (d.get("message", {}).get("content") if self.kind == "ollama"
                             else (d.get("choices") or [{}])[0].get("delta", {}).get("content")) or ""
                    if piece:
                        if first is None:
                            first, self._read = time.perf_counter(), (messages[0]["content"], time.monotonic())
                        count += 1
                        yield piece
                    if self.kind == "ollama" and d.get("done"):
                        break
        except httpx.HTTPError as e:
            raise LLMError(f"אין חיבור למודל השפה ({type(e).__name__})") from e
        finally:
            end = time.perf_counter()
            if first and count >= 8 and end > first:
                now = (count - 1) / (end - first)
                self.rate = 0.5 * self.rate + 0.5 * now if self.rate else now
            self.last = {"first_token": round((first or end) - started, 3), "total": round(end - started, 3), "tokens": count}

    async def complete(self, messages: list[dict], max_tokens: int = 400, temperature: float = 0.2,
                       schema: dict | None = None) -> str:
        path, body = self._body(messages, max_tokens, temperature, schema, None, False)
        try:
            r = await self.http.post(path, json=body, timeout=180)
        except httpx.HTTPError as e:
            raise LLMError(f"אין חיבור למודל השפה ({type(e).__name__})") from e
        if r.status_code != 200:
            raise LLMError(f"{r.status_code}: {r.text[:300]}")
        self._read = messages[0]["content"], time.monotonic()
        d = r.json()
        return (d["message"]["content"] if self.kind == "ollama" else d["choices"][0]["message"]["content"]) or ""

    async def json(self, messages: list[dict], schema: dict, max_tokens: int = 400) -> dict:
        text = await self.complete(messages, max_tokens, 0.1, schema)
        try:
            return json.loads(text[text.index("{"): text.rindex("}") + 1])
        except ValueError as e:
            raise LLMError("המודל לא החזיר JSON תקין") from e

    async def warm(self, messages: list[dict]) -> None:
        """טוען את תחילת השיחה למטמון של המודל, כדי שהתשובה הראשונה תהיה מהירה."""
        try:
            await self.complete(messages, max_tokens=1, temperature=0.0)
        except LLMError as e:
            log.warning("חימום המודל נכשל: %s", e)

    async def read(self, system: str) -> None:
        """קורא מראש את המידע של עסק, בזמן שאין שיחה."""
        if not self.knows(system):
            await self.warm([{"role": "system", "content": system}, {"role": "user", "content": "[השיחה התחילה]"}])

    async def health(self) -> tuple[bool, str]:
        try:
            r = await self.http.get("/api/tags" if self.kind == "ollama" else "/v1/models", timeout=5)
            r.raise_for_status()
            d = r.json()
            names = [m.get("name") or m.get("id", "") for m in d.get("models") or d.get("data") or []]
        except (httpx.HTTPError, ValueError) as e:
            return False, f"שרת המודל לא מגיב בכתובת {self.http.base_url} ({type(e).__name__})"
        if self.kind == "ollama" and self.model not in names and f"{self.model}:latest" not in names:
            return False, f"המודל {self.model} לא מותקן. להתקנה: ollama pull {self.model}"
        return True, ", ".join(names)
