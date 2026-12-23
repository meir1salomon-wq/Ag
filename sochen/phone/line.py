"""קו טלפון: נרשם אצל ספק הטלפוניה או במרכזייה כמו כל טלפון שולחני, עונה לשיחות ומחייג.

צריך רק כתובת שרת, שם משתמש וסיסמה. לא צריך להתקין מרכזייה.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import socket
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from ipaddress import ip_address

from .rtp import Rtp
from .sip import (Media, Message, SipError, address, authorize, host_of, israeli, param, read_sdp, token, user_of, write_sdp)

log = logging.getLogger("sochen.phone")
AGENT = "Sochen/1.0"
ALLOW = "INVITE, ACK, CANCEL, BYE, OPTIONS, INFO, NOTIFY, UPDATE"
T1, T2 = 0.5, 4.0


@dataclass
class LineConfig:
    name: str
    server: str                    # sip.provider.co.il או sip.provider.co.il:5060
    user: str = ""
    password: str = ""
    domain: str = ""               # אם שונה מכתובת השרת
    login: str = ""                # שם להזדהות, אם שונה מ-user
    caller_id: str = ""            # המספר שיוצג לנמענים, אם הספק מאפשר
    register: bool = True          # False לקו שמזוהה לפי כתובת IP
    business: str = ""
    numbers: dict[str, str] = field(default_factory=dict)      # מספר שחויג ← עסק
    allow: list[str] = field(default_factory=list)             # כתובות נוספות שמהן הספק שולח שיחות
    port: int = 0                  # פורט מקומי. 0 = כל פורט פנוי
    prefix: str = ""               # קידומת ליציאה לקו חוץ, אם המרכזייה דורשת


class CallFailed(RuntimeError):
    """השיחה לא נענתה. ``reason``: busy | no_answer | rejected | bad_number | error."""

    def __init__(self, reason: str, status: int = 0):
        super().__init__(f"{reason} ({status})")
        self.reason, self.status = reason, status


def _failure(status: int) -> str:
    if status in (486, 600):
        return "busy"
    if status in (408, 480, 487):
        return "no_answer"
    if status in (404, 484, 604, 410):
        return "bad_number"
    return "rejected" if status in (403, 603) else "error"


class Call:
    """שיחה אחת בקו, נכנסת או יוצאת."""

    def __init__(self, line: Line, outgoing: bool, call_id: str, local: str, remote: str, target: str):
        self.line, self.outgoing, self.id = line, outgoing, call_id
        self.local, self.remote = local, remote          # הצדדים, כמו שהם מופיעים ב-From וב-To
        self.target = target                             # לאן שולחים בקשות בתוך השיחה
        self.route: list[str] = []
        self.cseq = 1
        self.rtp: Rtp | None = None
        self.media: Media | None = None
        self.caller, self.called = "", ""
        self.established = asyncio.Event()
        self.ended = asyncio.Event()
        self.reason = ""
        self.on_end: Callable[[], None] = lambda: None
        self._sdp = (int(token(4), 16), 1)
        self._invite: Message | None = None              # הבקשה הפתוחה, כל עוד השיחה לא נענתה
        self._addr: tuple[str, int] | None = None
        self._final: asyncio.Task | None = None
        self._refer: asyncio.Future | None = None

    # ---- שמע

    def offer(self, direction: str = "sendrecv") -> str:
        s, v = self._sdp
        self._sdp = s, v + 1
        codecs = (self.media.codec,) if self.media else (8, 0)
        return write_sdp(self.line.public[0], self.rtp.port, s, v, codecs, self.media.digits or 101 if self.media else 101, direction)

    def accept(self, body: str) -> None:
        self.media = m = read_sdp(body)
        self.rtp.held = m.direction in ("sendonly", "inactive") or m.host == "0.0.0.0"
        self.rtp.start(m.host, m.port, m.codec, m.digits)

    # ---- שיחה נכנסת

    async def answer(self) -> None:
        if self.ended.is_set() or self.established.is_set():
            return
        if self._invite.body:
            self.accept(self._invite.body)
        reply = self._invite.reply(200, param(self.local, "tag"), self.line.contact, self.offer())
        reply.set("allow", ALLOW)
        self.established.set()
        self._final = asyncio.create_task(self._until_ack(reply))

    async def _until_ack(self, reply: Message) -> None:
        wait, total = T1, 0.0
        while total < 32:
            self.line.respond(self._invite, reply, self._addr)
            await asyncio.sleep(wait)
            total += wait
            wait = min(wait * 2, T2)
        log.warning("הצד השני לא אישר את המענה. מנתק")
        await self.hangup()

    def reject(self, status: int = 486) -> None:
        if not self.established.is_set() and not self.ended.is_set():
            self.line.respond(self._invite, self._invite.reply(status, param(self.local, "tag")), self._addr)
            self.finish("נדחתה")

    # ---- בתוך שיחה

    def request(self, method: str, body: str = "") -> Message:
        self.cseq += 1
        m = Message(f"{method} {self.target} SIP/2.0", [
            ("via", self.line.via()), ("max-forwards", "70"), ("from", self.local), ("to", self.remote), ("call-id", self.id),
            ("cseq", f"{self.cseq} {method}"), ("contact", self.line.contact), ("user-agent", AGENT),
            *(("route", r) for r in self.route)], body)
        if body:
            m.set("content-type", "application/sdp")
        return m

    async def hangup(self) -> None:
        if self.ended.is_set():
            return
        if not self.established.is_set():
            if not self.outgoing:
                self.reject()
            return
        self.finish("ניתקנו")
        with contextlib.suppress(CallFailed, SipError):
            await self.line.send_in_dialog(self, self.request("BYE"))

    async def transfer(self, number: str, timeout: float = 30.0) -> bool:
        """מעביר את הלקוח למספר אחר דרך המרכזייה (REFER). מחזיר False אם היא לא תומכת בזה."""
        m = self.request("REFER")
        m.set("refer-to", f"<sip:{self.line.cfg.prefix}{number}@{self.line.domain}>")
        m.set("referred-by", f"<{address(self.local)}>")
        self._refer = asyncio.get_running_loop().create_future()
        try:
            if (await self.line.send_in_dialog(self, m)).status not in (200, 202):
                return False
            return await asyncio.wait_for(self._refer, timeout)
        except (CallFailed, SipError, TimeoutError):
            return self.ended.is_set()

    def finish(self, reason: str) -> None:
        if self.ended.is_set():
            return
        self.reason = self.reason or reason
        self.ended.set()
        if self._final:
            self._final.cancel()
        if self._refer and not self._refer.done():
            self._refer.set_result(True)
        if self.rtp:
            self.rtp.close()
        self.line.calls.pop(self.id, None)
        self.on_end()

    def received(self, m: Message, addr) -> None:
        """בקשה שהגיעה בתוך השיחה."""
        line, tag = self.line, param(self.local, "tag")
        if m.method == "ACK":
            if self._final:
                self._final.cancel()
                self._final = None
            if m.body and not self.media:
                with contextlib.suppress(SipError):
                    self.accept(m.body)
        elif m.method == "BYE":
            line.respond(m, m.reply(200, tag), addr)
            self.finish("הלקוח ניתק")
        elif m.method == "CANCEL":
            line.respond(m, m.reply(200, tag), addr)
            if not self.established.is_set():
                line.respond(self._invite, self._invite.reply(487, tag), self._addr)
                self.finish("הלקוח ניתק לפני שענינו")
        elif m.method in ("INVITE", "UPDATE"):          # שינוי תוך כדי שיחה: המתנה, חזרה, או כתובת שמע חדשה
            try:
                if m.body:
                    self.accept(m.body)
            except SipError:
                line.respond(m, m.reply(488, tag), addr)
                return
            if m.get("contact"):
                self.target = address(m.get("contact"))
            answer = {"sendonly": "recvonly", "inactive": "inactive"}.get(self.media.direction if self.media else "", "sendrecv")
            line.respond(m, m.reply(200, tag, line.contact, self.offer(answer) if m.body or m.method == "INVITE" else ""), addr)
        elif m.method == "NOTIFY":
            line.respond(m, m.reply(200, tag), addr)
            code = m.body.split()[1] if m.body.startswith("SIP/2.0") else ""
            if self._refer and not self._refer.done() and code[:1] in ("2", "3", "4", "5", "6"):
                self._refer.set_result(code.startswith("2"))
        elif m.method == "INFO":
            line.respond(m, m.reply(200, tag), addr)
            for part in m.body.splitlines():            # הקשות שמגיעות מחוץ לזרם השמע
                if part.lower().startswith("signal="):
                    self.rtp.on_digit(part.split("=", 1)[1].strip())
        else:
            line.respond(m, m.reply(200 if m.method == "OPTIONS" else 405, tag), addr)


class Line(asyncio.DatagramProtocol):
    def __init__(self, cfg: LineConfig, on_call: Callable[[Call], Awaitable[None]]):
        self.cfg, self.on_call = cfg, on_call
        self.domain = cfg.domain or cfg.server.split(":")[0]
        self.calls: dict[str, Call] = {}
        self.registered = False
        self.problem = ""                                # למה הקו לא מחובר, בעברית
        self.public = ("127.0.0.1", 0)
        self._waiting: dict[tuple[str, str], asyncio.Queue] = {}
        self._replies: dict[tuple[str, str], tuple[float, bytes]] = {}       # תשובות ששלחנו, לבקשות שמגיעות פעמיים
        self._tasks: set[asyncio.Task] = set()
        self._from: set[str] = set(cfg.allow)
        self._closing = False

    # ---- הקמה

    async def start(self) -> None:
        host, port = host_of(f"sip:{self.cfg.server}")
        loop = asyncio.get_running_loop()
        try:
            found = await loop.getaddrinfo(host, port, family=socket.AF_INET, type=socket.SOCK_DGRAM)
        except OSError as e:
            self.problem = f"הכתובת {host} לא נמצאה"
            raise SipError(self.problem) from e
        self.server = found[0][4]
        self._from |= {f[4][0] for f in found}
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(self.server)
            mine = s.getsockname()[0]
        await loop.create_datagram_endpoint(lambda: self, local_addr=("0.0.0.0", self.cfg.port))
        self.local = (mine, self._transport.get_extra_info("sockname")[1])
        self.public = self.local
        if self.cfg.register:
            self._spawn(self._stay_registered())
        else:
            self.registered = True
        self._spawn(self._keep_open())

    async def stop(self) -> None:
        self._closing = True
        for call in list(self.calls.values()):
            await call.hangup()
        for t in list(self._tasks):
            t.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        if self.cfg.register and self.registered:
            with contextlib.suppress(CallFailed, SipError, TimeoutError):
                await asyncio.wait_for(self._register(0), 2)
        self._transport.close()

    def _spawn(self, coro) -> asyncio.Task:
        t = asyncio.get_running_loop().create_task(coro)
        self._tasks.add(t)
        t.add_done_callback(self._tasks.discard)
        return t

    # ---- תעבורה

    def connection_made(self, transport) -> None:
        self._transport = transport

    def error_received(self, exc) -> None:
        log.debug("שגיאת רשת: %s", exc)

    def _send(self, data: bytes, addr) -> None:
        if not self._transport.is_closing():
            self._transport.sendto(data, addr)

    def via(self) -> str:
        return f"SIP/2.0/UDP {self.local[0]}:{self.local[1]};branch=z9hG4bK{token()};rport"

    @property
    def contact(self) -> str:
        return f"<sip:{self.cfg.user or 'sochen'}@{self.public[0]}:{self.public[1]}>"

    def respond(self, request: Message, reply: Message, addr) -> None:
        data = bytes(reply)
        now = asyncio.get_running_loop().time()
        self._replies[request.branch, request.method] = now, data
        if len(self._replies) > 200:
            self._replies = {k: v for k, v in self._replies.items() if now - v[0] < 40}
        self._send(data, addr)

    def _learn_address(self, via: str) -> None:
        """השרת מספר באיזו כתובת הוא רואה אותנו. מאחורי נתב ביתי היא שונה מהכתובת המקומית."""
        host, port = param(via, "received") or self.public[0], param(via, "rport")
        if port.isdigit() and not (ip_address(self.server[0]).is_private and not ip_address(host).is_private):
            self.public = (host, int(port))

    def datagram_received(self, data: bytes, addr) -> None:
        if not data.strip():
            return
        try:
            m = Message.parse(data)
        except (SipError, ValueError, IndexError):
            log.debug("הודעה לא מובנת מ-%s", addr)
            return
        if m.status:
            if q := self._waiting.get((m.branch, m.method)):
                self._learn_address(m.get("via"))
                q.put_nowait(m)
            elif m.method == "INVITE" and m.status >= 200 and (call := self.calls.get(m.get("call-id"))) and call._invite:
                self._ack(call, m)                       # המענה הגיע שוב, כנראה האישור שלנו אבד
            return
        if addr[0] not in self._from:
            log.info("התעלמות מבקשה מכתובת לא מוכרת %s", addr[0])        # סורקי רשת מנסים לחייג דרך כל קו פתוח
            return
        try:
            self._request(m, addr)
        except (SipError, ValueError, IndexError) as e:
            log.warning("בקשה לא תקינה מהמרכזייה: %s", e)

    def _request(self, m: Message, addr) -> None:
        if m.method != "ACK" and (old := self._replies.get((m.branch, m.method))):
            self._send(old[1], addr)
            return
        call = self.calls.get(m.get("call-id"))
        if call:
            call.received(m, addr)
        elif m.method == "INVITE" and not param(m.get("to"), "tag"):
            self._spawn(self._incoming(m, addr))
        elif m.method == "OPTIONS":
            self.respond(m, m.reply(200, token(4)), addr)
        elif m.method == "NOTIFY":                       # הודעות על תא קולי וכדומה
            self.respond(m, m.reply(200, token(4)), addr)
        elif m.method != "ACK":
            self.respond(m, m.reply(481, token(4)), addr)

    async def _incoming(self, m: Message, addr) -> None:
        self.respond(m, m.reply(100), addr)
        call = Call(self, False, m.get("call-id"), f"{m.get('to')};tag={token(4)}", m.get("from"), address(m.get("contact") or m.get("from")))
        call._invite, call._addr, call.route = m, addr, m.all("record-route")
        call.caller = israeli(user_of(m.get("p-asserted-identity") or m.get("from")))
        call.called = israeli(user_of(m.get("to")) or user_of(m.uri))
        self.calls[call.id] = call
        try:
            if m.body:
                read_sdp(m.body)
            call.rtp = await Rtp.open()
        except SipError:
            call.reject(488)
            return
        except OSError:
            call.reject(480)
            return
        self.respond(m, m.reply(180, param(call.local, "tag"), self.contact), addr)
        try:
            await self.on_call(call)
        except Exception:                                # noqa: BLE001 - תקלה בשיחה אחת לא מפילה את הקו
            log.exception("הטיפול בשיחה נכשל")
            await call.hangup()

    # ---- בקשות יוצאות

    async def _transact(self, m: Message, addr, timeout: float = 32.0) -> Message:
        """שולח בקשה, חוזר ושולח אם אין תגובה, ומחזיר את התשובה הסופית."""
        key = m.branch, m.start.split()[0]
        q = self._waiting[key] = asyncio.Queue()
        loop = asyncio.get_running_loop()
        end, wait, quiet = loop.time() + timeout, T1, False
        try:
            self._send(bytes(m), addr)
            while loop.time() < end:
                try:
                    r = await asyncio.wait_for(q.get(), min(end - loop.time(), 3600 if quiet else wait))
                except TimeoutError:
                    if not quiet:
                        self._send(bytes(m), addr)
                        wait = min(wait * 2, T2)
                    continue
                if r.status >= 200:
                    return r
                quiet = True                             # השרת קיבל ועובד על זה
            raise CallFailed("no_answer", 408)
        finally:
            del self._waiting[key]

    def _next_hop(self, m: Message) -> tuple[str, int]:
        return self.server                               # תמיד דרך הספק, גם כשהיעד מאחורי נתב

    def _credentials(self, m: Message, r: Message) -> None:
        """מוסיף לבקשה את תשובת ההזדהות שהשרת ביקש, ומכין אותה לשליחה חוזרת."""
        proxy = r.status == 407
        options = r.all("proxy-authenticate" if proxy else "www-authenticate")
        error: Exception = SipError("השרת דורש הזדהות אבל לא פירט איך")
        for challenge in options:
            try:
                value = authorize(challenge, m.start.split()[0], m.uri, self.cfg.login or self.cfg.user, self.cfg.password)
                break
            except SipError as e:
                error = e
        else:
            raise error
        m.set("proxy-authorization" if proxy else "authorization", value)
        m.set("cseq", f"{m.cseq + 1} {m.start.split()[0]}")
        m.headers = [(n, self.via() if n == "via" else v) for n, v in m.headers]

    async def send_in_dialog(self, call: Call, m: Message) -> Message:
        r = await self._transact(m, self._next_hop(m))
        if r.status in (401, 407):
            self._credentials(m, r)
            call.cseq = m.cseq
            r = await self._transact(m, self._next_hop(m))
        return r

    # ---- הרשמה

    async def _register(self, expires: int) -> int:
        c, uri = self.cfg, f"sip:{self.domain}"
        me = f"<sip:{c.user}@{self.domain}>"
        if not hasattr(self, "_reg"):
            self._reg = (f"{token()}@{self.local[0]}", token(4))
            self._reg_cseq = 0
        self._reg_cseq += 1
        m = Message(f"REGISTER {uri} SIP/2.0", [
            ("via", self.via()), ("max-forwards", "70"), ("from", f"{me};tag={self._reg[1]}"), ("to", me), ("call-id", self._reg[0]),
            ("cseq", f"{self._reg_cseq} REGISTER"), ("contact", f"{self.contact};expires={expires}"), ("expires", str(expires)),
            ("allow", ALLOW), ("user-agent", AGENT)])
        r = await self._transact(m, self.server, 12)
        if r.status in (401, 407):
            self._credentials(m, r)
            self._reg_cseq = m.cseq
            r = await self._transact(m, self.server, 12)
        if r.status == 423 and r.get("min-expires").isdigit():
            return await self._register(int(r.get("min-expires")))
        if r.status != 200:
            raise CallFailed("rejected", r.status)
        mine = [x for x in r.all("contact") if f"{self.public[0]}:{self.public[1]}" in x]
        granted = param(mine[0], "expires") if mine else ""
        return int(granted or r.get("expires") or expires or 0)

    async def _stay_registered(self) -> None:
        wait = 3.0
        while not self._closing:
            try:
                before = self.public
                expires = await self._register(300)
                if self.public != before:                # גילינו את הכתובת הציבורית: נרשמים שוב איתה
                    expires = await self._register(300)
                if not self.registered:
                    log.info("הקו %s מחובר", self.cfg.name)
                self.registered, self.problem, wait = True, "", 3.0
                await asyncio.sleep(max(20.0, expires * 0.8))
            except (CallFailed, SipError) as e:
                status = getattr(e, "status", 0)
                self.registered = False
                self.problem = ("שם המשתמש או הסיסמה שגויים" if status in (401, 403, 407) else
                                "המספר לא מוכר אצל הספק" if status == 404 else
                                "השרת לא מגיב. בדקו את הכתובת ואת החיבור לאינטרנט" if status == 408 else f"השרת סירב ({status or e})")
                log.warning("הקו %s לא מחובר: %s", self.cfg.name, self.problem)
                await asyncio.sleep(wait)
                wait = min(wait * 2, 120)

    async def _keep_open(self) -> None:
        """מנה ריקה כל כמה שניות, כדי שהנתב לא יסגור את הדרך פנימה."""
        while True:
            await asyncio.sleep(20)
            self._send(b"\r\n\r\n", self.server)

    # ---- חיוג

    def _ack(self, call: Call, r: Message) -> None:
        """אישור למענה. שיחה שנענתה מאושרת מול היעד, וכישלון מאושר בתוך אותה בקשה."""
        m = call._invite
        ok = r.status < 300
        head = [("via", self.via() if ok else m.get("via")), ("max-forwards", "70"), ("from", m.get("from")), ("to", r.get("to")),
                ("call-id", call.id), ("cseq", f"{m.cseq} ACK"), *(("route", x) for x in (call.route if ok else []))]
        self._send(bytes(Message(f"ACK {call.target if ok else m.uri} SIP/2.0", head)), self.server)

    async def dial(self, number: str, ring: float = 35.0) -> Call:
        """מחייג וממתין למענה. מעלה CallFailed אם לא ענו."""
        if not self.registered:
            raise CallFailed("error")
        c = self.cfg
        target = f"sip:{c.prefix}{number}@{self.domain}"
        me = f"sip:{c.user or c.caller_id or 'sochen'}@{self.domain}"
        shown = f'"{c.caller_id}" ' if c.caller_id else ""
        call = Call(self, True, f"{token()}@{self.local[0]}", f"{shown}<{me}>;tag={token(4)}", f"<{target}>", target)
        call.caller, call.called = c.caller_id or c.user, number
        call.rtp = await Rtp.open()
        self.calls[call.id] = call
        m = Message(f"INVITE {target} SIP/2.0", [
            ("via", self.via()), ("max-forwards", "70"), ("from", call.local), ("to", call.remote), ("call-id", call.id),
            ("cseq", f"{call.cseq} INVITE"), ("contact", self.contact), ("allow", ALLOW), ("user-agent", AGENT),
            ("content-type", "application/sdp")], call.offer())
        if c.caller_id:
            m.set("p-preferred-identity", f"<sip:{c.caller_id}@{self.domain}>")
        call._invite = m
        try:
            for _ in range(3):
                try:
                    r = await self._transact(m, self.server, ring)
                except (CallFailed, asyncio.CancelledError):
                    self._spawn(self._cancel(call, m))
                    raise
                if r.status < 300:
                    break
                self._ack(call, r)
                if r.status not in (401, 407):
                    raise CallFailed(_failure(r.status), r.status)
                self._credentials(m, r)
                call.cseq = m.cseq
            else:
                raise CallFailed("rejected", 401)
        except BaseException as e:
            call.finish(getattr(e, "reason", "בוטלה"))
            raise
        call.remote, call.route = r.get("to"), r.all("record-route")[::-1]
        call.target = address(r.get("contact")) if r.get("contact") else target
        self._ack(call, r)
        call.established.set()
        try:
            call.accept(r.body)
        except SipError as e:
            await call.hangup()
            raise CallFailed("error", 488) from e
        return call

    async def _cancel(self, call: Call, invite: Message) -> None:
        q = self._waiting[invite.branch, "INVITE"] = asyncio.Queue()
        m = Message(f"CANCEL {invite.uri} SIP/2.0", [(n, v) for n, v in invite.headers if n in ("via", "from", "to", "call-id", "max-forwards")]
                    + [("cseq", f"{invite.cseq} CANCEL")])
        with contextlib.suppress(CallFailed, TimeoutError):
            await self._transact(m, self.server, 5)
            async with asyncio.timeout(6):
                while (r := await q.get()).status < 200:
                    pass
            self._ack(call, r)
            if r.status < 300:                           # ענו בדיוק כשוויתרנו
                call.remote, call.route = r.get("to"), r.all("record-route")[::-1]
                call.target = address(r.get("contact")) if r.get("contact") else call.target
                await self.send_in_dialog(call, call.request("BYE"))
        self._waiting.pop((invite.branch, "INVITE"), None)
