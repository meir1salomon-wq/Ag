"""One Hebrew microphone session on a local CPU, without telephony or Ollama."""

from __future__ import annotations

import argparse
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
from .brain.director import Director
from .brain.showcase import Showcase
from .brain.knowledge import Knowledge
from .brain.phrases import pace
from .brain.said import said
from .hebrew.sentences import split_sentences
from .server.web import STATIC, WebTransport
from .setup import HUB, _digest, _fetch
from .shrink import shrink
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


async def prepare(folder: Path, fast: bool = False):
    files = json.loads((ROOT / "hp/models.json").read_text(encoding="utf-8"))
    async with httpx.AsyncClient(base_url=HUB, timeout=60, follow_redirects=True) as http:
        for file in files:
            if file["path"].startswith("ivrit-v2/" if fast else "ears/"):
                continue
            target = folder / file["path"]
            if "compressed_size" in file and target.is_file() and target.stat().st_size == file["compressed_size"]:
                if await asyncio.to_thread(_digest, target) == file["compressed_sha256"]:
                    continue
            size = file["size"]
            valid = target.is_file() and target.stat().st_size == size and await asyncio.to_thread(_digest, target) == file["sha256"]
            if not valid:
                await _download(http, target, file)
            if "compressed_size" in file:
                print("Compressing the Hebrew speech model. Keep this window open.", flush=True)
                await asyncio.to_thread(shrink, target, target)
                if await asyncio.to_thread(_digest, target) != file["compressed_sha256"]:
                    raise ValueError("Model compression failed. Retry or use HP-FAST.bat.")


async def _download(http, target, file):
    size = file["size"]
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
    conv = Conversation(business, None, store, channel="web", director_type=Showcase if name == "voice" else Director)
    if name == "voice":
        conv.director.know = DemoFAQ(business.facts(), business.faq, business.policies)
        studio = load(ROOT / DEMOS["studio"])
        conv.director.studio = studio
        conv.director.studio_faq = Knowledge(studio.facts(), studio.faq, studio.policies)
        shop = conv.director.catalog = load(ROOT / DEMOS["shop"])
        conv.director.shop_faq = Knowledge(shop.facts(), shop.faq, shop.policies)
    return conv


def create(stt, mouth):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[HOST])
    app.mount("/static/js", StaticFiles(directory=STATIC / "js"), name="js")
    active = asyncio.Lock()

    @app.get("/profile")
    async def profile():
        return {"fast": getattr(stt, "fast", False)}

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
                conv = demo(business, store)
                listener = DemoListener(stt, conv) if business == "voice" else stt
                session = VoiceSession(conv, listener, mouth, WebTransport(ws, rate),
                                       tempo=Tempo(barge_opening=0.35, barge=0.18))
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


class DemoListener:
    """Supply a short vocabulary for this turn without reloading or mutating Whisper."""

    def __init__(self, stt: Whisper, conv: Conversation):
        self.stt, self.conv = stt, conv

    async def transcribe(self, audio, hint=""):
        stage = self.conv.state.stage
        if stage in ("needs", "office", "travel"):
            hint = "שקט בנסיעות, תקציב, שקלים, עסק אחר, פילאטיס, מסעדה"
        elif stage == "studio":
            hint = "שיעור ניסיון, מנוי, פילאטיס, עסק אחר, מסעדה, אוזניות"
        elif stage == "restaurant":
            hint = "ארוחה עסקית, ארוחת טעימות, לזוג, עסק אחר, פילאטיס, אוזניות"
        else:
            hint += ", הדגמה, כישורים, מה תפקידך, סוכנת קולית, אוזניות, שיחות עבודה, נסיעות"
        return await self.stt.transcribe(audio, hint)


def load_models(folder: Path, fast=False):
    said(folder / "said.bin")
    Vad()
    voice = Noa(folder)
    stt = Whisper(str(folder / ("ears" if fast else "ivrit-v2")), device="cpu", precision="int8",
                  beam=2, workers=1, threads=2, short=True)
    stt.fast = fast
    if fast:
        stt.size = (8.0, 2.0)
    mouth = Mouth(voice, keep=12)
    # Memory only. Keep the original 22.05 kHz until the browser rate is known.
    mouth.rate = voice.rate
    return stt, mouth


async def prime(mouth):
    """Render only the first sentence of each common reply. Never cache microphone input."""
    with closing(Store()) as store:
        conv = demo("voice", store)
        agent = conv.b.agent
        for line in (conv.opening().text, *Showcase.frequent):
            text = next(iter(split_sentences(line)))
            await mouth.say(conv.speech(text), agent.voice, None, agent.speed * pace(text), keep=True)



def main():
    folder = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "SochenHP" / "models"
    parser = argparse.ArgumentParser()
    parser.add_argument("--fast", action="store_true", help="Use the smaller multilingual model")
    fast = parser.parse_args().fast
    print("Checking local models. First download:", "584 MB" if fast else "1.72 GB", flush=True)
    asyncio.run(prepare(folder, fast))
    print("Loading local voice and speech recognition...", flush=True)
    stt, mouth = load_models(folder, fast)
    asyncio.run(prime(mouth))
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
