"""השרת המקומי: לוח הבקרה, שיחה מהדפדפן, וצ'אט לבדיקה."""

from __future__ import annotations

import asyncio
import contextlib
import csv
import hmac
import io
import json
import logging
import re
import secrets
from datetime import datetime, timedelta
from ipaddress import ip_address
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from ..app import App, Refused
from ..brain.business import BusinessError
from ..brain.llm import LLMError
from ..config import Config
from ..kinds import kinds
from ..phone.sip import israeli
from . import editing, interview

log = logging.getLogger("sochen.web")
STATIC = Path(__file__).parent / "static"
CSP = ("default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; media-src 'self' blob:; "
       "connect-src 'self' ws: wss:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


class WebTransport:
    """שיחה מהדפדפן."""
    lead = 0.16

    def __init__(self, ws: WebSocket, rate: int):
        self.ws, self.rate = ws, rate

    async def _try(self, coro) -> None:
        with contextlib.suppress(RuntimeError, WebSocketDisconnect):       # הדפדפן נסגר. הלולאה הקוראת כבר תסיים את השיחה
            await coro

    async def send(self, pcm: bytes) -> None:
        await self._try(self.ws.send_bytes(pcm))

    async def clear(self) -> None:
        await self.notify("clear")

    async def notify(self, kind: str, **data: Any) -> None:
        await self._try(self.ws.send_json({"kind": kind, **data}))

    async def transfer(self, number: str) -> bool:
        await self.notify("transfer", to=number)
        return True

    async def close(self) -> None:
        await self._try(self.ws.close())


def _same_place(headers: Any, names: list[str]) -> bool:
    """חוסם אתר זר שמנסה לדבר עם השרת המקומי דרך הדפדפן של המשתמש."""
    host = headers.get("host", "")
    name = re.sub(r":\d+$", "", host).strip("[]").lower()
    with contextlib.suppress(ValueError):
        ip_address(name)
        name = "localhost"
    if name != "localhost" and name not in names:
        return False
    origin = headers.get("origin")
    return not origin or origin.split("://", 1)[-1].lower() == host.lower()


def create(core: App) -> FastAPI:
    cfg: Config = core.cfg
    sessions: set[str] = set()
    names = [n.lower() for n in cfg.server.names]

    @contextlib.asynccontextmanager
    async def life(_: FastAPI):
        await core.start()
        yield
        await core.stop()

    web = FastAPI(title="סוכן", lifespan=life, docs_url=None, redoc_url=None, openapi_url=None)

    def allowed(conn: Request | WebSocket) -> bool:
        return not cfg.server.password or conn.cookies.get("sochen", "") in sessions

    @web.middleware("http")
    async def guard(request: Request, call_next):
        path = request.url.path
        if not _same_place(request.headers, names):
            return JSONResponse({"error": "הבקשה הגיעה מכתובת לא מוכרת. אם זו כתובת שלכם, הוסיפו אותה ל-server.names."}, 403)
        if path.startswith("/api/") and path != "/api/login" and not allowed(request):
            return JSONResponse({"error": "צריך להתחבר."}, 401)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = CSP
        response.headers["Cache-Control"] = "no-store" if path.startswith("/api/") else "no-cache"
        return response

    @web.exception_handler(Refused)
    async def refused(_: Request, e: Refused):
        return JSONResponse({"error": str(e)}, 409)

    @web.exception_handler(BusinessError)
    async def bad_business(_: Request, e: BusinessError):
        return JSONResponse({"error": str(e)}, 422)

    @web.exception_handler(HTTPException)
    async def failed(_: Request, e: HTTPException):
        return JSONResponse({"error": str(e.detail)}, e.status_code)

    # ------------------------------------------------------------ כניסה ומצב

    @web.post("/api/login")
    async def login(request: Request):
        given = str((await request.json()).get("password", ""))
        await asyncio.sleep(0.4)                       # מאט ניחוש סיסמאות
        if not hmac.compare_digest(given.encode(), cfg.server.password.encode()):
            raise HTTPException(401, "הסיסמה שגויה.")
        key = secrets.token_urlsafe(32)
        sessions.add(key)
        r = JSONResponse({"ok": True})
        r.set_cookie("sochen", key, max_age=30 * 86400, httponly=True, samesite="strict", secure=request.url.scheme == "https")
        return r

    @web.get("/api/status")
    async def status():
        ok, detail = await core.brain()
        b = core.businesses.values()
        return {"loading": core.loading, "problems": core.problems | ({} if ok else {"llm": detail}), "live": len(core.live), "limit": cfg.calls.limit,
                "model": Path(cfg.llm.model).stem if core.llm else "", "password": bool(cfg.server.password), "voices": core.mouth.engine.voices() if core.mouth and hasattr(core.mouth, "engine") else [],
                "businesses": [{"id": x.id, "name": x.name, "category": x.category, "agent": x.agent.name, "gender": x.agent.gender, "goal": x.goal, "modes": x.modes} for x in b],
                "broken": core.broken, "setup": bool(core.setup.running or core.setup.missing() or not ok and cfg.llm.kind == "ollama"),
                "lines": [{"name": x.cfg.name, "connected": x.registered, "problem": x.problem, "business": x.cfg.business, "user": x.cfg.user,
                           "busy": len(x.calls)} for x in core.lines]}

    @web.get("/api/setup")
    async def setup_state():
        await asyncio.to_thread(core.setup.look)
        return core.setup.snapshot() | {"missing": core.setup.missing(), "ready": not core.loading and not core.problems and (await core.brain())[0]}

    @web.post("/api/setup")
    async def install(request: Request):
        core.install(str((await request.json()).get("model", "")).strip()[:120])
        return core.setup.snapshot()

    # ------------------------------------------------------------ נתונים

    @web.get("/api/stats")
    async def stats(business: str = "", days: int = 30):
        return core.store.stats(business or None, days)

    @web.get("/api/calls")
    async def calls(business: str = "", limit: int = 100):
        return core.store.calls(business or None, min(limit, 500))

    @web.get("/api/calls/{cid}")
    async def one_call(cid: str):
        if not (c := core.store.call(cid)):
            raise HTTPException(404, "השיחה לא נמצאה.")
        for t in c["turns"]:
            t["meta"] = json.loads(t["meta"] or "{}")
        c["state"] = json.loads(c["state"] or "{}")
        c["wave"] = json.loads(c["wave"] or "null")
        c["blocked"] = core.store.is_blocked(c["phone"])
        c["tickets"] = [t for t in core.store.tickets(c["business"]) if t["call_id"] == cid]
        c["has_recording"] = bool(c["recording"] and Path(c["recording"]).exists())
        return c

    @web.get("/api/calls/{cid}/recording")
    async def recording(cid: str):
        c = core.store.call(cid)
        if not c or not c["recording"] or not Path(c["recording"]).exists():
            raise HTTPException(404, "אין הקלטה לשיחה הזאת.")
        kind = "audio/webm" if c["recording"].endswith(".webm") else "audio/wav"
        return FileResponse(c["recording"], media_type=kind, filename=f"{cid}{Path(c['recording']).suffix}", content_disposition_type="inline")

    @web.get("/api/work")
    async def work(business: str = ""):
        """כל מה שמחכה לטיפול של אדם, ומה שנקבע."""
        b = business or None
        return {"tickets": core.store.tickets(b), "leads": core.store.leads(b), "bookings": core.store.bookings(b),
                "gaps": core.store.gaps(b), "outbox": core.store.outbox(b), "blocked": core.store.blocked()}

    @web.post("/api/tickets/{tid}")
    async def ticket(tid: int, request: Request):
        core.store.close_ticket(tid, "done" if (await request.json()).get("done", True) else "open")
        return {"ok": True}

    @web.post("/api/bookings/{bid}/cancel")
    async def cancel_booking(bid: int):
        core.store.update_booking(bid, status="cancelled")
        return {"ok": True}

    @web.post("/api/gaps/{gid}")
    async def answer_gap(gid: int, request: Request):
        """בעל העסק עונה על שאלה שהסוכן לא ידע, ומעכשיו הסוכן יודע."""
        body = await request.json()
        gap = next((g for g in core.store.gaps() if g["id"] == gid), None)
        if not gap:
            raise HTTPException(404, "השאלה כבר טופלה.")
        answer = " ".join(str(body.get("answer", "")).split())
        if answer:
            question = " ".join(str(body.get("question") or gap["question"]).split())
            editing.add_faq(core.business(gap["business"]).path, question, answer)
            core.reload()
            core.prepare_soon()
        core.store.close_gap(gid)
        call = core.store.call(gap["call_id"]) or {}
        if answer and body.get("call_back") and call.get("phone"):
            core.store.queue_call(gap["business"], call["phone"], call.get("name") or "", f"ביקשת תשובה לשאלה ששאלת, אז בדקתי. {answer}", datetime.now())
        return {"ok": True}

    @web.get("/api/export/{what}.csv")
    async def export(what: str, business: str = ""):
        tables = {"leads": (core.store.leads, ("name", "phone", "email", "status", "interest", "notes", "updated", "business")),
                  "bookings": (core.store.bookings, ("slot", "minutes", "what", "people", "name", "phone", "note", "status", "business")),
                  "tickets": (core.store.tickets, ("kind", "title", "details", "name", "phone", "status", "due", "created", "business"))}
        if what not in tables:
            raise HTTPException(404, "אין טבלה כזאת.")
        read, columns = tables[what]
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(columns)
        for r in read(business or None):
            w.writerow([_cell(k, r[k]) for k in columns])
        return Response("\ufeff" + out.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{what}.csv"'})

    @web.post("/api/teach")
    async def teach(request: Request):
        """בעל העסק מתקן תשובה מתוך תמלול של שיחה."""
        body = await request.json()
        question, answer = (" ".join(str(body.get(k, "")).split()) for k in ("question", "answer"))
        if not question or not answer:
            raise HTTPException(422, "צריך למלא גם שאלה וגם תשובה.")
        editing.add_faq(core.business(str(body.get("business", ""))).path, question, answer)
        core.reload()
        core.prepare_soon()
        return {"ok": True}

    @web.get("/api/live")
    async def live_calls():
        out = []
        for cid, s in core.live.items():
            c, conv = core.store.call(cid) or {}, s.conv
            out.append({"id": cid, "business": conv.b.id, "phone": conv.state.phone, "direction": conv.direction, "channel": conv.channel, "state": s._last_state,
                        "turns": [{"role": t["role"], "text": t["text"]} for t in c.get("turns", []) if t["role"] != "event"]})
        return out

    @web.post("/api/live/{cid}/hangup")
    async def hangup(cid: str):
        if cid in core.live:
            core.live[cid].hangup("נותק מלוח הבקרה")
        return {"ok": True}

    # ------------------------------------------------------------ חיוג

    @web.post("/api/dial")
    async def dial(request: Request):
        body = await request.json()
        phone, bid = israeli(str(body.get("phone", ""))), str(body.get("business", ""))
        core.business(bid)
        core.line_for(bid)
        core.spawn(_dial(bid, phone, str(body.get("name", "")), str(body.get("reason", "")), bool(body.get("force"))))
        return {"ok": True}

    async def _dial(*args: Any) -> None:
        try:
            await core.dial(*args)
        except Refused as e:
            core.publish("refused", text=str(e), phone=args[1])

    @web.post("/api/outbox")
    async def add_to_outbox(request: Request):
        """רשימת מספרים לחיוג: שורה לכל לקוח, טלפון ואחריו שם אם ידוע."""
        body = await request.json()
        bid, reason = str(body.get("business", "")), str(body.get("reason", ""))
        core.business(bid)
        try:
            due = datetime.fromisoformat(body["due"]) if body.get("due") else datetime.now()
        except ValueError as e:
            raise HTTPException(422, "המועד לא תקין.") from e
        added, skipped = 0, []
        for i, line in enumerate(x for x in str(body.get("list", "")).splitlines() if x.strip()):
            m = re.search(r"\+?[\d][\d\s().-]{7,}\d", line)
            phone = israeli(m.group(0)) if m else ""
            name = " ".join(re.sub(r"[,;\t|]", " ", line.replace(m.group(0), " ") if m else line).split())
            if 9 <= len(phone) <= 15 and core.store.queue_call(bid, phone, name, reason, due + timedelta(seconds=i)):
                added += 1
            else:
                skipped.append(line.strip()[:60])
        return {"added": added, "skipped": skipped}

    @web.delete("/api/outbox/{item}")
    async def drop_from_outbox(item: int):
        core.store.update_outbox(item, status="cancelled")
        return {"ok": True}

    @web.post("/api/blocked")
    async def block(request: Request):
        body = await request.json()
        phone = israeli(str(body.get("phone", "")))
        if not 9 <= len(phone) <= 15:
            raise HTTPException(422, "המספר לא תקין.")
        if body.get("remove"):
            core.store.unblock(phone)
        else:
            core.store.block(phone, "הוסף ידנית", datetime.now())
        return {"ok": True}

    # ------------------------------------------------------------ עסקים

    @web.get("/api/businesses/{bid}")
    async def read_business(bid: str):
        return {"text": editing.read(cfg.businesses, bid), "data": editing.values(cfg.businesses, bid),
                "knowledge": editing.knowledge(cfg.businesses, bid), "error": core.broken.get(bid, "")}

    @web.put("/api/businesses/{bid}")
    async def save_business(bid: str, request: Request):
        body = await request.json()
        if isinstance(body.get("data"), dict):
            editing.save_values(cfg.businesses, bid, body["data"])
            editing.save_knowledge(cfg.businesses, bid, str(body.get("knowledge") or ""))
        else:
            editing.save(cfg.businesses, bid, str(body.get("text", "")))
        core.reload()
        core.publish("status")
        core.prepare_soon()
        return {"ok": True}

    @web.get("/api/kinds")
    async def business_kinds():
        return {"kinds": [{"id": k.id, "label": k.label} for k in kinds().values()]}

    @web.get("/api/businesses/{bid}/interview")
    async def interview_cards(bid: str):
        """מה לקוחות שואלים אצל עסק כזה, ועל מה הסוכן כבר יודע לענות."""
        return {"cards": await asyncio.to_thread(interview.cards, core.business(bid), editing.values(cfg.businesses, bid))}

    @web.post("/api/businesses/{bid}/interview")
    async def interview_answer(bid: str, request: Request):
        """תשובה אחת נשמרת מיד. ``value`` ריק: אצלנו זה לא רלוונטי."""
        body = await request.json()
        core.business(bid)                                   # קובץ שבור מתקנים קודם
        data = interview.answer(editing.values(cfg.businesses, bid), str(body.get("card", "")), body.get("value") if isinstance(body.get("value"), dict) else None)
        editing.save_values(cfg.businesses, bid, data)
        core.reload()
        core.publish("status")
        core.prepare_soon()
        return await interview_cards(bid)

    @web.post("/api/businesses")
    async def new_business(request: Request):
        body = await request.json()
        name, copy, sort, category = (str(body.get(k, "")).strip() for k in ("name", "copy", "kind", "category"))
        bid = editing.create(cfg.businesses, str(body.get("id", "")).strip().lower(), name, copy, sort, category)
        core.reload()
        core.publish("status")
        return {"id": bid}

    @web.get("/api/voice")
    async def hear_voice(voice: str, text: str = "", speed: float = 1.0):
        if not core.mouth:
            raise Refused(core.problems.get("voice") or "מודל הדיבור עוד נטען.")
        from ..audio.pcm import to_pcm
        from ..hebrew.speech import to_speech
        said = to_speech(text[:300] or "היי, נעים מאוד. אני כאן כדי לעזור לך, בכל שאלה ובכל שעה.")
        try:
            audio = await core.mouth.say(said, voice, None, min(1.5, max(0.6, speed)))
        except ValueError as e:
            raise HTTPException(404, str(e)) from e
        return Response(_wav(to_pcm(audio), core.mouth.rate), media_type="audio/wav")

    # ------------------------------------------------------------ חיבורים חיים

    async def enter(ws: WebSocket) -> bool:
        if not _same_place(ws.headers, names) or not allowed(ws):
            await ws.close(4401)
            return False
        await ws.accept()
        return True

    @web.websocket("/ws/watch")
    async def watch(ws: WebSocket):
        if not await enter(ws):
            return
        with core.watch() as events:
            async def push():
                while True:
                    await ws.send_json(await events.get())
            sender = asyncio.create_task(push())
            try:
                while True:
                    await ws.receive_text()
            except (WebSocketDisconnect, RuntimeError):
                pass
            finally:
                sender.cancel()
                await asyncio.gather(sender, return_exceptions=True)

    @web.websocket("/ws/call")
    async def browser_call(ws: WebSocket, business: str, rate: int = 48000, direction: str = "inbound", phone: str = "", name: str = ""):
        if not await enter(ws):
            return
        try:
            core.check_voice()
            if not 8000 <= rate <= 96000 or direction not in ("inbound", "outbound"):
                raise Refused("בקשה לא תקינה.")
            conv = core.conversation(business, direction=direction, phone=israeli(phone) or None, channel="web", name=name if direction == "outbound" else "")
        except Refused as e:
            await ws.send_json({"kind": "error", "text": str(e)})
            await ws.close()
            return
        live: list = []
        await ws.send_json({"kind": "call", "id": conv.id})
        running = core.spawn(core.voice_call(conv, WebTransport(ws, rate), live.append))
        try:
            while live or not running.done():
                m = await ws.receive()
                if m["type"] == "websocket.disconnect":
                    break
                if not live:
                    continue
                if data := m.get("bytes"):
                    live[0].feed(data)
                elif text := m.get("text"):
                    body = json.loads(text)
                    if body.get("digit") in list("0123456789*#"):
                        live[0].digit(body["digit"])
                    elif body.get("hangup"):
                        live[0].hangup()
        except (WebSocketDisconnect, RuntimeError, ValueError):
            pass
        finally:
            if live:
                live[0].hangup()

    @web.websocket("/ws/chat")
    async def chat(ws: WebSocket, business: str, direction: str = "inbound"):
        if not await enter(ws):
            return
        try:
            conv = core.conversation(business, direction=direction, channel="chat")
        except Refused as e:
            await ws.send_json({"kind": "error", "text": str(e)})
            await ws.close()
            return
        try:
            await ws.send_json({"kind": "call", "id": conv.id})
            await ws.send_json({"kind": "agent", "text": conv.opening().text})
            warm = core.spawn(conv.warm())
            while not conv.ended:
                text = str((await ws.receive_json()).get("text", "")).strip()[:600]
                if not text:
                    continue
                async for say in conv.reply(text):
                    await ws.send_json({"kind": "agent", "text": say.text, "source": say.source})
                await ws.send_json({"kind": "card", **conv.card()})
            await ws.send_json({"kind": "ended"})
            await ws.close()
            warm.cancel()
        except (WebSocketDisconnect, RuntimeError, ValueError, LLMError):
            pass
        finally:
            core.finished(conv, await conv.finish())

    # ------------------------------------------------------------ הממשק עצמו

    @web.get("/")
    async def home():
        return FileResponse(STATIC / "index.html")

    web.mount("/static", StaticFiles(directory=STATIC), name="static")
    return web


def _cell(column: str, value: Any) -> str:
    text = "" if value is None else str(value)
    if column == "phone" and re.fullmatch(r"0\d{8,9}", text):
        return f"{text[:-7]}-{text[-7:]}"               # עם מקף, אקסל לא מוחק את האפס המוביל
    return f"'{text}" if text[:1] in ("=", "+", "-", "@") else text      # תא שמתחיל כך היה רץ כנוסחה


def _wav(pcm: bytes, rate: int) -> bytes:
    import wave
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return out.getvalue()
