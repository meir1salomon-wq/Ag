"""הודעות SIP: פירוק, בנייה, הזדהות (Digest) ותיאור השמע (SDP). בלי רשת, כדי שיהיה קל לבדוק."""

from __future__ import annotations

import hashlib
import re
import secrets
from dataclasses import dataclass, field

_SHORT = {"v": "via", "f": "from", "t": "to", "i": "call-id", "m": "contact", "l": "content-length", "c": "content-type",
          "k": "supported", "r": "refer-to", "o": "event", "x": "session-expires", "b": "referred-by"}
_NAMES = {"via": "Via", "from": "From", "to": "To", "call-id": "Call-ID", "cseq": "CSeq", "contact": "Contact",
          "content-length": "Content-Length", "content-type": "Content-Type", "max-forwards": "Max-Forwards", "allow": "Allow",
          "expires": "Expires", "user-agent": "User-Agent", "record-route": "Record-Route", "route": "Route", "supported": "Supported",
          "authorization": "Authorization", "proxy-authorization": "Proxy-Authorization", "refer-to": "Refer-To", "reason": "Reason",
          "referred-by": "Referred-By", "event": "Event", "accept": "Accept"}
_LISTS = {"via", "route", "record-route", "contact"}

REASONS = {100: "Trying", 180: "Ringing", 200: "OK", 202: "Accepted", 400: "Bad Request", 404: "Not Found", 405: "Method Not Allowed",
           480: "Temporarily Unavailable", 481: "Call/Transaction Does Not Exist", 486: "Busy Here", 487: "Request Terminated",
           488: "Not Acceptable Here", 491: "Request Pending", 500: "Server Error", 603: "Decline"}


class SipError(ValueError):
    pass


def _split(value: str) -> list[str]:
    """מפצל רשימה בפסיקים, בלי לשבור פסיק שנמצא בתוך מירכאות או סוגריים."""
    out, depth, quoted, start = [], 0, False, 0
    for i, c in enumerate(value):
        if c == '"' and value[i - 1:i] != "\\":
            quoted = not quoted
        elif not quoted and c in "<>":
            depth += 1 if c == "<" else -1
        elif c == "," and not quoted and depth <= 0:
            out.append(value[start:i].strip())
            start = i + 1
    return [x for x in (*out, value[start:].strip()) if x]


@dataclass
class Message:
    start: str
    headers: list[tuple[str, str]] = field(default_factory=list)      # שמות באותיות קטנות
    body: str = ""

    @classmethod
    def parse(cls, data: bytes) -> Message:
        head, _, body = data.partition(b"\r\n\r\n")
        lines = re.sub(r"\r\n[ \t]+", " ", head.decode("utf-8", "replace").lstrip("\r\n")).split("\r\n")
        if not lines or "SIP/2.0" not in lines[0]:
            raise SipError("לא הודעת SIP")
        headers = []
        for line in lines[1:]:
            name, sep, value = line.partition(":")
            if not sep:
                raise SipError(f"כותרת לא תקינה: {line[:40]}")
            name = name.strip().lower()
            name = _SHORT.get(name, name)
            headers += [(name, v) for v in (_split(value.strip()) if name in _LISTS else [value.strip()])]
        return cls(lines[0], headers, body.decode("utf-8", "replace"))

    def __bytes__(self) -> bytes:
        body = self.body.encode()
        lines = [self.start, *(f"{_NAMES.get(n, n.title())}: {v}" for n, v in self.headers), f"Content-Length: {len(body)}", "", ""]
        return "\r\n".join(lines).encode() + body

    def get(self, name: str, default: str = "") -> str:
        return next((v for n, v in self.headers if n == name), default)

    def all(self, name: str) -> list[str]:
        return [v for n, v in self.headers if n == name]

    def set(self, name: str, value: str) -> None:
        self.headers = [(n, v) for n, v in self.headers if n != name] + [(name, value)]

    @property
    def status(self) -> int:
        """קוד התשובה, או 0 אם זו בקשה."""
        return int(self.start.split()[1]) if self.start.startswith("SIP/2.0") else 0

    @property
    def method(self) -> str:
        return self.get("cseq").split()[-1].upper() if self.status else self.start.split()[0].upper()

    @property
    def cseq(self) -> int:
        return int(self.get("cseq", "0").split()[0])

    @property
    def uri(self) -> str:
        return self.start.split()[1]

    @property
    def branch(self) -> str:
        return param(self.get("via"), "branch")

    def reply(self, status: int, tag: str = "", contact: str = "", body: str = "") -> Message:
        """תשובה לבקשה הזאת, עם הכותרות שחייבים להעתיק ממנה."""
        keep = [(n, v) for n, v in self.headers if n in ("via", "from", "call-id", "cseq") or n == "record-route" and status < 300]
        to = self.get("to")
        if tag and status > 100 and not param(to, "tag"):
            to += f";tag={tag}"
        extra = [("to", to), *([("contact", contact)] if contact else []),
                 *([("content-type", "application/sdp")] if body else [])]
        return Message(f"SIP/2.0 {status} {REASONS.get(status, 'OK')}", keep + extra, body)


def param(value: str, name: str) -> str:
    """פרמטר מתוך כותרת, למשל tag או branch. רק מחוץ לסוגריים המשולשים."""
    m = re.search(rf";\s*{name}(?:\s*=\s*(\"[^\"]*\"|[^;,\s]+))?(?=[;,\s]|$)", re.sub(r"<[^>]*>", "", value), re.I)
    return (m.group(1) or "").strip('"') if m else ""


def address(value: str) -> str:
    """הכתובת עצמה מתוך כותרת כמו From או Contact."""
    m = re.search(r"<([^>]+)>", value)
    return m.group(1) if m else value.split(";")[0].strip()


def user_of(value: str) -> str:
    m = re.search(r"sips?:([^@;>]+)@", value) or re.search(r"tel:([+\d-]+)", value)
    return m.group(1).split(":")[0].replace("%2B", "+") if m else ""


def host_of(uri: str) -> tuple[str, int]:
    m = re.search(r"sips?:(?:[^@>]*@)?(\[[^\]]+\]|[^:;>\s?]+)(?::(\d+))?", uri)
    if not m:
        raise SipError(f"כתובת לא תקינה: {uri[:60]}")
    return m.group(1).strip("[]"), int(m.group(2) or 5060)


def israeli(number: str) -> str:
    """מספר בכל צורה שהספק שולח, לצורה המקומית: +972541234567 ← 0541234567."""
    digits = re.sub(r"[^\d+]", "", number)
    digits = re.sub(r"^(?:\+|00)?972(?=\d{8,9}$)", "0", digits)
    return digits.lstrip("+")


def token(size: int = 8) -> str:
    return secrets.token_hex(size)


# ---- הזדהות

def authorize(challenge: str, method: str, uri: str, user: str, password: str, count: int = 1) -> str:
    """התשובה לאתגר ההזדהות של השרת (RFC 2617 ו-RFC 7616)."""
    kind, _, rest = challenge.strip().partition(" ")
    if kind.lower() != "digest":
        raise SipError(f"שיטת הזדהות לא נתמכת: {kind}")
    p = {k.lower(): (a or b) for k, a, b in re.findall(r'(\w+)\s*=\s*(?:"([^"]*)"|([^,\s]+))', rest)}
    algorithm = p.get("algorithm", "MD5")
    base = algorithm.lower().removesuffix("-sess")
    if base not in ("md5", "sha-256"):
        raise SipError(f"אלגוריתם הזדהות לא נתמך: {algorithm}")

    def h(*parts: str) -> str:
        return hashlib.new("md5" if base == "md5" else "sha256", ":".join(parts).encode()).hexdigest()

    realm, nonce, cnonce, nc = p.get("realm", ""), p.get("nonce", ""), token(), f"{count:08x}"
    ha1 = h(user, realm, password)
    if algorithm.lower().endswith("-sess"):
        ha1 = h(ha1, nonce, cnonce)
    ha2 = h(method, uri)
    out = [f'username="{user}"', f'realm="{realm}"', f'nonce="{nonce}"', f'uri="{uri}"']
    if "auth" in [q.strip() for q in p.get("qop", "").split(",")]:
        out += [f'response="{h(ha1, nonce, nc, cnonce, "auth", ha2)}"', "qop=auth", f"nc={nc}", f'cnonce="{cnonce}"']
    else:
        out.append(f'response="{h(ha1, nonce, ha2)}"')
    if "algorithm" in p:
        out.append(f"algorithm={algorithm}")
    if "opaque" in p:
        out.append(f'opaque="{p["opaque"]}"')
    return "Digest " + ", ".join(out)


# ---- תיאור השמע

@dataclass
class Media:
    host: str
    port: int
    codec: int                 # 8 = A-law, 0 = µ-law
    digits: int | None = None  # סוג המנה שבה מגיעות הקשות
    direction: str = "sendrecv"


def read_sdp(body: str) -> Media:
    host, port, payloads, digits, direction, audio = "", 0, [], None, "sendrecv", False
    for line in body.replace("\r", "").split("\n"):
        k, _, v = line.partition("=")
        if k == "m":
            audio = v.startswith("audio") and not port
            if audio:
                parts = v.split()
                port, payloads = int(parts[1].split("/")[0]), [int(x) for x in parts[3:] if x.isdigit()]
        elif k == "c" and (audio or not host):
            host = v.split()[-1].split("/")[0]
        elif k == "a" and (audio or not port):
            if m := re.match(r"rtpmap:(\d+)\s+telephone-event/8000", v, re.I):
                digits = int(m.group(1))
            elif v in ("sendrecv", "sendonly", "recvonly", "inactive"):
                direction = v
    codec = next((p for p in payloads if p in (8, 0)), None)
    if codec is None or not port:
        raise SipError("הצד השני לא תומך בקידוד G.711")
    return Media(host, port, codec, digits, direction)


def write_sdp(host: str, port: int, session: int, version: int, codecs: tuple[int, ...] = (8, 0), digits: int = 101,
              direction: str = "sendrecv") -> str:
    names = {8: "PCMA/8000", 0: "PCMU/8000"}
    return "\r\n".join([
        "v=0", f"o=- {session} {version} IN IP4 {host}", "s=-", f"c=IN IP4 {host}", "t=0 0",
        f"m=audio {port} RTP/AVP {' '.join(map(str, codecs))} {digits}", *(f"a=rtpmap:{c} {names[c]}" for c in codecs),
        f"a=rtpmap:{digits} telephone-event/8000", f"a=fmtp:{digits} 0-16", "a=ptime:20", f"a={direction}", ""])
