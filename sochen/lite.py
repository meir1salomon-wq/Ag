"""One Hebrew microphone session on a local CPU, without telephony or Ollama."""

from __future__ import annotations

import asyncio
import json
import os
import re
import webbrowser
from contextlib import closing
from difflib import SequenceMatcher
from pathlib import Path

import httpx
import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .audio.vad import Vad
from .brain.business import load
from .brain.conversation import Conversation
from .brain.knowledge import Knowledge
from .brain.said import said
from .server.web import STATIC, WebTransport
from .setup import HUB, _digest, _fetch
from .store import Store
from .stt import Whisper
from .tts import Mouth
from .tts.noa import Noa
from .voice.session import Tempo, VoiceSession

ROOT = Path(__file__).resolve().parent.parent
DEMOS = {"voice": "examples/voice-demo", "studio": "businesses/studio-liba", "shop": "examples/headphones"}
HOST = "127.0.0.1"
PORT = 8701
URL = f"http://{HOST}:{PORT}"


async def prepare(folder: Path):
    files = json.loads((ROOT / "hp/models.json").read_text(encoding="utf-8"))
    async with httpx.AsyncClient(base_url=HUB, timeout=60, follow_redirects=True) as http:
        for file in files:
            target = folder / file["path"]
            size = file["size"]
            if target.is_file() and target.stat().st_size == size and await asyncio.to_thread(_digest, target) == file["sha256"]:
                continue
            part = target.with_name(target.name + ".part")
            done = part.stat().st_size if part.exists() else 0
            percent = -1

            def progress(count: int):
                nonlocal done, percent
                done += count
                if done * 100 // size != percent:
                    percent = done * 100 // size
                    print(f"\r{target.name}  {percent}%   ", end="", flush=True)

            await _fetch(http, file["url"], target, size, file["sha256"], progress)
            print()


class DemoFAQ(Knowledge):
    """Tolerate a few mistranscribed letters only for the informational voice-agent demo."""

    def exact(self, question: str) -> str:
        if answer := super().exact(question):
            return answer
        text = question.strip(" .?!")
        if not 18 <= len(text) <= 70 or not re.fullmatch(r"(?:איך|כמה|מה) [א-ת ]+", text):
            return ""
        if set(text.split()) & {"לא", "אל", "בלי", "אין", "רק", "אבל", "ביטול", "אסור"}:
            return ""
        # A fuzzy match can only return a written FAQ answer, never alter the
        # transcript, approve an order, pick a product or collect contact data.
        matches = {reply for _, _, reply, prompt in self.faq
                   if text.split()[0] == prompt.split()[0] and SequenceMatcher(None, text, prompt).ratio() >= 0.92}
        return matches.pop() if len(matches) == 1 else ""


def demo(name: str, store: Store):
    business = load(ROOT / DEMOS[name])
    business.compliance["recording"] = False
    business.agent.voice = "noa"
    conv = Conversation(business, None, store, channel="web")
    if name == "voice":
        conv.director.know = DemoFAQ(business.facts(), business.faq, business.policies)
    return conv


def create(stt, mouth):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[HOST])
    app.mount("/static/js", StaticFiles(directory=STATIC / "js"), name="js")
    active = asyncio.Lock()

    @app.get("/")
    async def index():
        return FileResponse(ROOT / "hp/index.html", headers={"X-Frame-Options": "DENY", "Cache-Control": "no-store"})

    @app.websocket("/ws/call")
    async def call(ws: WebSocket, business: str = "studio", rate: int = 48000):
        if ws.headers.get("origin") != URL or business not in DEMOS or not 8000 <= rate <= 192000:
            return await ws.close(code=1008)
        await ws.accept()
        if active.locked():
            await ws.send_json({"kind": "error", "text": "יש כבר שיחה פתוחה. סיימו אותה ונסו שוב."})
            return await ws.close()
        async with active:
            with closing(Store()) as store:
                session = VoiceSession(demo(business, store), stt, mouth, WebTransport(ws, rate),
                                       tempo=Tempo(barge_opening=0.35))
                task = asyncio.create_task(session.run())
                try:
                    while not session.closed:
                        message = await ws.receive()
                        if message["type"] == "websocket.disconnect":
                            break
                        if data := message.get("bytes"):
                            session.feed(data)
                        elif message.get("text"):
                            break
                except WebSocketDisconnect:
                    pass
                finally:
                    session.hangup()
                    await task

    return app


class LiteWhisper(Whisper):
    async def transcribe(self, audio, hint=""):
        common = "שלום, כמה עולה, יקר לי, רגע, תעצרי בבקשה, מחר בבוקר"
        if "הדגמה קולית" in hint:
            common += ", לעסק שלי, סוכנת קולית, שיחות במקביל"
        return await super().transcribe(audio, f"{hint}, {common}" if hint else common)


def load_models(folder: Path):
    said(folder / "said.bin")
    Vad()
    voice = Noa(folder)
    stt = LiteWhisper(str(folder / "ears"), device="cpu", precision="int8", beam=2, workers=1, threads=2, short_turns=True)
    return stt, Mouth(voice, keep=8)


def main():
    folder = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "SochenHP" / "models"
    print("Checking local Hebrew models. First download: 584 MB.", flush=True)
    asyncio.run(prepare(folder))
    print("Loading local voice and speech recognition...", flush=True)
    stt, mouth = load_models(folder)
    app = create(stt, mouth)

    class LocalServer(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets)
            if self.started:
                print(f"Open {URL} in Edge or Chrome. Keep this window open.", flush=True)
                await asyncio.to_thread(webbrowser.open, URL)

    LocalServer(uvicorn.Config(app, host=HOST, port=PORT, access_log=False, ws_max_size=65536)).run()


if __name__ == "__main__":
    main()
