"""קו הטלפון: פירוק הודעות, הזדהות, שמע, ושיחה מלאה בין שני קווים דרך מרכזייה זעירה."""

import asyncio
import struct

import numpy as np
import pytest

from sochen.phone import g711
from sochen.phone.line import CallFailed, Line, LineConfig
from sochen.phone.rtp import FRAME, Rtp
from sochen.phone.sip import Message, SipError, authorize, israeli, param, read_sdp, user_of, write_sdp

INVITE = (b"INVITE sip:100@10.0.0.5:5060;transport=udp SIP/2.0\r\n"
          b"v: SIP/2.0/UDP 1.2.3.4:5060;branch=z9hG4bKabc;rport\r\n"
          b'f: "Cohen, Dana" <sip:+972541234567@provider.co.il;user=phone>;tag=77\r\n'
          b"t: <sip:0331234567@provider.co.il>\r\nCall-ID: x1@1.2.3.4\r\nCSeq: 5 INVITE\r\n"
          b"Record-Route: <sip:p1.co.il;lr>,\r\n <sip:p2.co.il;lr>\r\nm: <sip:gw@1.2.3.4:5080>\r\nc: application/sdp\r\n\r\n"
          b"v=0\r\no=- 1 1 IN IP4 1.2.3.4\r\ns=-\r\nc=IN IP4 1.2.3.4\r\nt=0 0\r\nm=audio 30000 RTP/AVP 18 0 8 96\r\n"
          b"a=rtpmap:96 telephone-event/8000\r\na=sendrecv\r\n")


def test_message_parsing():
    m = Message.parse(INVITE)
    assert m.method == "INVITE" and m.cseq == 5 and m.branch == "z9hG4bKabc" and not m.status
    assert m.all("record-route") == ["<sip:p1.co.il;lr>", "<sip:p2.co.il;lr>"]
    assert user_of(m.get("from")) == "+972541234567" and param(m.get("from"), "tag") == "77"
    again = Message.parse(bytes(m))
    assert again.headers[:3] == m.headers[:3] and again.body == m.body


def test_reply_copies_what_it_must():
    r = Message.parse(bytes(Message.parse(INVITE).reply(180, "mine", "<sip:me@1.1.1.1>")))
    assert r.status == 180 and r.method == "INVITE" and r.branch == "z9hG4bKabc"
    assert param(r.get("to"), "tag") == "mine" and len(r.all("record-route")) == 2
    assert param(Message.parse(INVITE).reply(100, "mine").get("to"), "tag") == ""


@pytest.mark.parametrize("junk", [b"", b"GET / HTTP/1.1\r\n\r\n", b"INVITE x SIP/2.0\r\nnonsense\r\n\r\n"])
def test_junk_is_rejected(junk):
    with pytest.raises(SipError):
        Message.parse(junk)


def test_digest_matches_the_standard_example():
    # הדוגמה מתוך RFC 2069/2617, בלי qop כדי שהתוצאה תהיה קבועה
    out = authorize('Digest realm="testrealm@host.com", nonce="dcd98b7102dd2f0e8b11d0f600bfb0c093", opaque="5ccc"',
                    "GET", "/dir/index.html", "Mufasa", "Circle Of Life")
    assert 'response="670fd8c2df070c60b045671b8b24ff02"' in out and 'opaque="5ccc"' in out
    with pytest.raises(SipError):
        authorize('Digest realm="x", nonce="y", algorithm=SHA-512-256', "GET", "/", "a", "b")


@pytest.mark.parametrize("raw,local", [("+972541234567", "0541234567"), ("972541234567", "0541234567"), ("00972541234567", "0541234567"),
                                       ("+97231234567", "031234567"), ("0541234567", "0541234567"), ("*2700", "2700"), ("+14155550100", "14155550100")])
def test_israeli_numbers(raw, local):
    assert israeli(raw) == local


def test_sdp():
    m = read_sdp(Message.parse(INVITE).body)
    assert (m.host, m.port, m.codec, m.digits, m.direction) == ("1.2.3.4", 30000, 0, 96, "sendrecv")
    assert read_sdp(write_sdp("9.9.9.9", 41000, 1, 1, direction="sendonly")).direction == "sendonly"
    with pytest.raises(SipError):
        read_sdp("v=0\r\nc=IN IP4 1.1.1.1\r\nm=audio 5000 RTP/AVP 18\r\n")


def test_g711_known_values_and_quality():
    assert np.frombuffer(g711.decode(bytes([0x80, 0x00, 0xD5]), 8), "<i2").tolist() == [5504, -5504, 8]
    assert np.frombuffer(g711.decode(bytes([0x00, 0x80, 0xFF]), 0), "<i2").tolist() == [-32124, 32124, 0]
    x = (np.sin(np.arange(4000) * 0.3) * 12000).astype("<i2")
    for kind in (0, 8):
        y = np.frombuffer(g711.decode(g711.encode(x.tobytes(), kind), kind), "<i2")
        assert np.abs(x.astype(int) - y).max() < 520


def packet(seq, value, kind=8, ssrc=1, ts=0):
    return struct.pack("!BBHII", 0x80, kind, seq & 0xFFFF, ts, ssrc) + bytes([value]) * 160


def test_rtp_order_loss_and_new_source():
    r, got = Rtp(), []
    r.remote, r.on_audio = ("1.1.1.1", 5), lambda pcm: got.append(np.frombuffer(pcm, "<i2")[0])
    val = lambda b: np.frombuffer(g711.decode(bytes([b]), 8), "<i2")[0]
    for seq, v in ((65534, 1), (65535, 2), (1, 4), (0, 3), (2, 5)):          # שתיים שהתחלפו, סביב איפוס המונה
        r.datagram_received(packet(seq, v), ("2.2.2.2", 9))
    assert got == [val(x) for x in (1, 2, 3, 4, 5)] and r.remote == ("2.2.2.2", 9)
    got.clear()
    for seq, v in ((4, 7), (5, 8), (6, 9)):                                   # מנה 3 אבדה
        r.datagram_received(packet(seq, v), ("2.2.2.2", 9))
    assert got == [0, val(7), val(8), val(9)]
    r.datagram_received(packet(7, 1), ("6.6.6.6", 9))                         # זר שמנסה להשחיל קול
    assert len(got) == 4
    r.datagram_received(packet(3, 6, ssrc=2), ("2.2.2.2", 9))                 # השיחה הועברה, והמונה התחיל מחדש
    assert got[-1] == val(6)


def test_rtp_digits_once_each():
    r, keys = Rtp(), []
    r.remote, r.on_digit = ("1.1.1.1", 5), keys.append
    for seq, ts, key in ((1, 100, 5), (2, 100, 5), (3, 100, 5), (4, 900, 5), (5, 1700, 11)):
        r.datagram_received(struct.pack("!BBHIIBBH", 0x80, 101, seq, ts, 1, key, 10, 160), ("1.1.1.1", 5))
    assert keys == ["5", "5", "#"]


class Exchange(asyncio.DatagramProtocol):
    """מרכזייה זעירה: רושמת טלפונים עם סיסמה ומעבירה הודעות ביניהם."""

    def __init__(self):
        self.phones, self.paths, self.seen = {}, {}, []

    def connection_made(self, t):
        self.t = t

    def datagram_received(self, data, addr):
        if not data.strip():
            return
        m = Message.parse(data)
        self.seen.append(m.start.split(" SIP")[0])
        if m.status:                                                          # תשובה חוזרת בדרך שממנה באה הבקשה
            self.t.sendto(data, self.paths[m.branch])
            return
        if m.method == "REGISTER":
            r = m.reply(200, "reg", m.get("contact")) if "response=" in m.get("authorization") else m.reply(401, "reg")
            if r.status == 401:
                r.set("www-authenticate", 'Digest realm="r", nonce="n", qop="auth"')
            else:
                self.phones[user_of(m.get("to"))] = addr
            r.headers = [(n, v + f";received={addr[0]};rport={addr[1]}" if n == "via" else v) for n, v in r.headers]
            self.t.sendto(bytes(r), addr)
            return
        self.paths[m.branch] = addr
        to = self.phones.get(user_of(m.uri))
        if to:
            self.t.sendto(data, to)
        elif m.method != "ACK":
            self.t.sendto(bytes(m.reply(404, "x")), addr)


@pytest.fixture
async def office():
    loop = asyncio.get_running_loop()
    t, exchange = await loop.create_datagram_endpoint(Exchange, local_addr=("127.0.0.1", 0))
    calls: asyncio.Queue = asyncio.Queue()
    port = t.get_extra_info("sockname")[1]
    lines = [Line(LineConfig(u, f"127.0.0.1:{port}", u, "pw"), calls.put) for u in ("agent", "dana")]
    for x in lines:
        await x.start()
    async with asyncio.timeout(5):
        while not all(x.registered for x in lines):
            await asyncio.sleep(0.01)
    yield (*lines, calls, exchange)
    for x in lines:
        await x.stop()
    t.close()


async def test_call_between_two_phones(office):
    agent, dana, calls, _ = office
    dialing = asyncio.create_task(dana.dial("agent"))
    inbound = await asyncio.wait_for(calls.get(), 3)
    await inbound.answer()
    outbound = await asyncio.wait_for(dialing, 3)
    heard = bytearray()
    outbound.rtp.on_audio = heard.extend
    inbound.rtp.send((np.ones(1600) * 8000).astype("<i2").tobytes())
    await asyncio.sleep(0.4)
    assert np.frombuffer(bytes(heard), "<i2").max() > 7500 and len(heard) >= 10 * FRAME
    await outbound.hangup()
    await asyncio.wait_for(inbound.ended.wait(), 2)
    assert inbound.reason == "הלקוח ניתק" and not agent.calls and not dana.calls


async def test_busy_missing_and_abandoned(office):
    agent, dana, calls, _ = office
    dialing = asyncio.create_task(dana.dial("agent"))
    (await asyncio.wait_for(calls.get(), 3)).reject()
    with pytest.raises(CallFailed) as e:
        await dialing
    assert e.value.reason == "busy"
    with pytest.raises(CallFailed) as e:
        await dana.dial("nobody")
    assert e.value.reason == "bad_number"
    with pytest.raises(CallFailed) as e:
        await dana.dial("agent", ring=0.3)
    assert e.value.reason == "no_answer"
    ringing = await asyncio.wait_for(calls.get(), 3)
    await asyncio.wait_for(ringing.ended.wait(), 2)
    assert "לפני שענינו" in ringing.reason


async def test_strangers_are_ignored(office):
    agent, *_, exchange = office
    agent._from.clear()                                                       # כאילו הבקשה באה מכתובת שלא מוכרת
    before = len(exchange.seen)
    exchange.t.sendto(INVITE, agent.local)
    await asyncio.sleep(0.1)
    assert len(exchange.seen) == before and not agent.calls
