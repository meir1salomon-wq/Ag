"""השרת: הרשאות, נתונים, לימוד הסוכן, תור חיוגים, צ'אט ושיחה קולית מהדפדפן."""

import csv
import io
import json
import re
import shutil
import time
from datetime import datetime

import numpy as np
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from conftest import ROOT, FakeLLM
from sochen.app import App
from sochen.config import Config, Server
from sochen.server.web import create
from sochen.stt import Heard


WS = "ws://localhost:8700"


class Llm(FakeLLM):
    ok = True

    async def health(self):
        return self.ok, "" if self.ok else "השרת של מודל השפה לא עונה."

    async def close(self):
        pass


class Stt:
    async def transcribe(self, audio, hint=""):
        return Heard("כמה עולה שיעור ניסיון?", 0.0, -0.2, 0.01)


class Mouth:
    rate = 16000

    async def say(self, text, voice, listener=None, speed=1.0, keep=False):
        if voice == "אין":
            raise ValueError("אין קול בשם 'אין'.")
        return np.full(int(16000 * 0.01 * len(text)), 0.1, np.float32)


@pytest.fixture
def home(tmp_path):
    shutil.copytree(ROOT / "businesses", tmp_path / "businesses")
    return tmp_path


def site(home, llm=None, **server):
    core = App(Config(home, server=Server(**server)), stt=Stt(), mouth=Mouth(), llm=llm or Llm())
    return core, TestClient(create(core), base_url="http://localhost:8700")


@pytest.fixture
def web(home):
    core, client = site(home)
    with client:
        yield core, client


def ready(client):
    for _ in range(100):
        if not client.get("/api/status").json()["loading"]:
            return
        time.sleep(0.01)
    raise AssertionError("המערכת לא עלתה")


def test_the_model_reads_the_business_before_the_first_call(home):
    class Reader(Llm):
        def __init__(self):
            super().__init__()
            self.read_ahead = []

        async def read(self, system):
            self.read_ahead.append(system)

    llm = Reader()
    core, client = site(home, llm)
    with client:
        ready(client)
        time.sleep(0.05)
        first, = llm.read_ahead
        assert next(iter(core.businesses.values())).name in first
        talk(client, "שלום", "ביי", business="studio-liba")
        time.sleep(0.05)
        assert "סטודיו ליבה" in llm.read_ahead[-1]


def talk(client, *lines, business="studio-liba"):
    """שיחת צ'אט שלמה. מחזיר את מזהה השיחה ואת מה שהסוכן אמר."""
    with client.websocket_connect(f"{WS}/ws/chat?business={business}") as ws:
        cid = ws.receive_json()["id"]
        said = [ws.receive_json()["text"]]
        for line in lines:
            ws.send_json({"text": line})
            while (m := ws.receive_json())["kind"] != "card":
                said.append(m["text"])
    for _ in range(100):
        if (client.get(f"/api/calls/{cid}").json()).get("ended"):
            break
        time.sleep(0.01)
    return cid, said


# ---- הרשאות

def test_page_and_headers(web):
    _, c = web
    r = c.get("/")
    assert r.status_code == 200 and 'dir="rtl"' in r.text and "default-src 'self'" in r.headers["content-security-policy"]
    assert c.get("/static/js/main.js").status_code == 200 and c.get("/static/../web.py").status_code == 404


@pytest.mark.parametrize("headers,code", [
    ({"host": "evil.com"}, 403), ({"host": "127.0.0.1:8700"}, 200), ({"host": "192.168.1.20:8700"}, 200), ({"host": "[::1]:8700"}, 200),
    ({"origin": "http://evil.com"}, 403), ({"origin": "http://localhost:8700"}, 200), ({"origin": "null"}, 403)])
def test_foreign_sites_cannot_reach_the_server(web, headers, code):
    assert web[1].get("/api/status", headers=headers).status_code == code


def test_foreign_site_cannot_open_a_socket(web):
    with pytest.raises(WebSocketDisconnect), web[1].websocket_connect(f"{WS}/ws/chat?business=galnet", headers={"origin": "http://evil.com"}):
        pass


def test_password(home):
    _, c = site(home, password="סוד-12", names=["sochen.example.com"])
    with c:
        assert c.get("/api/status").status_code == 401 and c.get("/").status_code == 200
        with pytest.raises(WebSocketDisconnect), c.websocket_connect(f"{WS}/ws/watch"):
            pass
        assert c.post("/api/login", json={"password": "לא"}).status_code == 401
        assert c.post("/api/login", json={"password": "סוד-12"}, headers={"host": "sochen.example.com"}).status_code == 200
        r = c.post("/api/login", json={"password": "סוד-12"})
        assert "httponly" in r.headers["set-cookie"].lower() and "samesite=strict" in r.headers["set-cookie"].lower()
        assert c.get("/api/status").json()["password"] is True


# ---- מצב

def test_status(web):
    core, c = web
    ready(c)
    s = c.get("/api/status").json()
    assert not s["problems"] and {b["id"] for b in s["businesses"]} == {"daniel", "studio-liba", "galnet"} and s["lines"] == []
    core.llm.ok = False
    assert "לא עונה" in c.get("/api/status").json()["problems"]["llm"]


def test_broken_business_is_reported_and_the_rest_work(home):
    (home / "businesses" / "bad").mkdir()
    (home / "businesses" / "bad" / "business.yaml").write_text("name: [", encoding="utf-8")
    _, c = site(home)
    with c:
        s = c.get("/api/status").json()
        assert "bad" in s["broken"] and len(s["businesses"]) == 3
        assert c.get("/api/businesses/bad").json()["text"] == "name: ["


# ---- צ'אט ונתונים

def test_chat_books_and_shows_everywhere(web):
    _, c = web
    cid, said = talk(c, "היי, אפשר לקבוע שיעור ניסיון?", "הראשון", "דנה כהן", "0501234567", "כן")
    assert "סטודיו ליבה" in said[0] and "דנה" in said[3] and "שיעור ניסיון" in said[-1]
    one = c.get(f"/api/calls/{cid}").json()
    assert one["outcome"] == "booked" and one["name"] == "דנה כהן" and one["channel"] == "chat" and not one["has_recording"]
    assert [t["role"] for t in one["turns"]][:3] == ["agent", "customer", "agent"]
    w = c.get("/api/work?business=studio-liba").json()
    assert w["bookings"][0]["name"] == "דנה כהן" and w["leads"][0]["phone"] == "0501234567"
    assert not c.get("/api/work?business=galnet").json()["bookings"]
    assert c.get("/api/stats?days=7").json()["won"] == 1
    assert c.post(f"/api/bookings/{w['bookings'][0]['id']}/cancel").json()["ok"]
    assert c.get("/api/work").json()["bookings"][0]["status"] == "cancelled"
    assert c.get("/api/calls/אין").status_code == 404 and c.get(f"/api/calls/{cid}/recording").status_code == 404


def test_export_is_safe_to_open_in_excel(web):
    core, c = web
    core.store.save_lead("galnet", "x", datetime.now(), phone="0501234567", name="=cmd|' /C calc'!A0", interest="סיב, 1000 \"מגה\"")
    r = c.get("/api/export/leads.csv")
    rows = list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert rows[0]["phone"] == "050-1234567" and rows[0]["name"].startswith("'=") and rows[0]["interest"] == "סיב, 1000 \"מגה\""
    assert "people" in c.get("/api/export/bookings.csv").text.splitlines()[0]
    assert c.get("/api/export/calls.csv").status_code == 404


# ---- לימוד

def test_answering_a_gap_teaches_the_agent(web):
    core, c = web
    core.store.start_call("c1", "studio-liba", "inbound", "phone", "0501234567", datetime.now())
    core.store.add_gap("studio-liba", "אפשר להגיע עם כלב?", "c1", datetime.now())
    gap = c.get("/api/work").json()["gaps"][0]
    assert c.post(f"/api/gaps/{gap['id']}", json={"answer": "לצערנו לא, יש מתאמנים עם אלרגיה.", "call_back": True}).status_code == 200
    w = c.get("/api/work").json()
    assert not w["gaps"] and w["outbox"][0]["phone"] == "0501234567" and "אלרגיה" in w["outbox"][0]["reason"]
    assert "אלרגיה" in talk(c, "אפשר להגיע עם כלב?")[1][1]
    assert c.post(f"/api/gaps/{gap['id']}", json={"answer": "x"}).status_code == 404


def test_dismissing_a_gap(web):
    core, c = web
    core.store.add_gap("galnet", "שאלה לא קשורה?", "c1", datetime.now())
    c.post(f"/api/gaps/{core.store.gaps()[0]['id']}", json={})
    assert not core.store.gaps() and "לא קשורה" not in c.get("/api/businesses/galnet").json()["text"]


def test_teach_from_a_transcript(web):
    _, c = web
    assert c.post("/api/teach", json={"business": "galnet", "question": "יש IP קבוע?", "answer": "כן, ב-20 שקלים לחודש."}).status_code == 200
    assert "20 שקלים" in talk(c, "יש IP קבוע?", business="galnet")[1][1]
    assert c.post("/api/teach", json={"business": "galnet", "question": "", "answer": "x"}).status_code == 422
    assert c.post("/api/teach", json={"business": "אין", "question": "א", "answer": "ב"}).status_code == 409


# ---- חיוג

def test_outbox_reads_a_pasted_list(web):
    _, c = web
    c.post("/api/blocked", json={"phone": "052-9999999"})
    r = c.post("/api/outbox", json={"business": "studio-liba", "reason": "השארת פרטים.",
                                    "list": "050-1234567 דנה כהן\n+972 52-765-4321\tיוסי לוי\n\nבלי מספר\n0529999999 חסום\n050 123 4567 כפול\n"}).json()
    assert r["added"] == 2 and len(r["skipped"]) == 3
    rows = {x["phone"]: x["name"] for x in c.get("/api/work").json()["outbox"]}
    assert rows == {"0501234567": "דנה כהן", "0527654321": "יוסי לוי"}
    item = c.get("/api/work").json()["outbox"][0]["id"]
    c.delete(f"/api/outbox/{item}")
    assert c.get("/api/work").json()["outbox"][0]["status"] == "cancelled"
    assert c.post("/api/outbox", json={"business": "studio-liba", "list": "0501112222", "due": "מחר"}).status_code == 422


def test_blocked_list(web):
    _, c = web
    assert c.post("/api/blocked", json={"phone": "12"}).status_code == 422
    c.post("/api/blocked", json={"phone": "+972-50-1234567"})
    assert c.get("/api/work").json()["blocked"][0]["phone"] == "0501234567"
    c.post("/api/blocked", json={"phone": "0501234567", "remove": True})
    assert not c.get("/api/work").json()["blocked"]


def test_dial_without_a_line(web):
    r = web[1].post("/api/dial", json={"business": "galnet", "phone": "0501234567"})
    assert r.status_code == 409 and "קו טלפון" in r.json()["error"]


# ---- עסקים

def test_edit_business(web):
    core, c = web
    data = c.get("/api/businesses/galnet").json()["data"]
    data["agent"]["name"] = "רון"
    assert c.put("/api/businesses/galnet", json={"data": data, "knowledge": "פתוח גם בחגים."}).status_code == 200
    assert core.business("galnet").agent.name == "רון" and c.get("/api/businesses/galnet").json()["knowledge"] == "פתוח גם בחגים.\n"
    r = c.put("/api/businesses/galnet", json={"text": "name: ["})
    assert r.status_code == 422 and r.json()["error"] and core.business("galnet").agent.name == "רון"
    assert c.post("/api/businesses", json={"id": "new-one", "name": "חדש", "kind": "hair"}).json() == {"id": "new-one"}
    assert "new-one" in core.businesses and c.get("/api/businesses/..%2F..").status_code in (404, 422)


def test_the_questionnaire_over_the_web(web):
    core, client = web
    assert {"id": "hair", "label": "מספרה"} in client.get("/api/kinds").json()["kinds"]
    bid = client.post("/api/businesses", json={"name": "מספרת דנה", "kind": "hair"}).json()["id"]
    assert re.fullmatch(r"[a-z0-9-]+", bid)                                           # שם התיקייה נגזר מהשם, ואף אחד לא מתבקש לכתוב באנגלית
    cards = client.get(f"/api/businesses/{bid}/interview").json()["cards"]
    assert [c["id"] for c in cards][:3] == ["agent", "pitch", "place"] and not next(c for c in cards if c["id"] == "parking")["done"]
    cards = client.post(f"/api/businesses/{bid}/interview", json={"card": "parking", "value": {"a": "יש חניה בחצר."}}).json()["cards"]
    parking = next(c for c in cards if c["id"] == "parking")
    assert parking["done"] and parking["says"].startswith("יש חניה בחצר.") and core.business(bid).faq


def test_hear_a_voice(web):
    _, c = web
    ready(c)
    r = c.get("/api/voice?voice=noa&text=שלום")
    assert r.status_code == 200 and r.content[:4] == b"RIFF"
    assert c.get("/api/voice?voice=אין").status_code == 404


# ---- שיחה קולית מהדפדפן

def test_voice_call_from_the_browser(web):
    core, c = web
    ready(c)
    rng, kinds, audio = np.random.default_rng(1), [], 0
    with c.websocket_connect(f"{WS}/ws/watch") as watch, c.websocket_connect(f"{WS}/ws/call?business=studio-liba&rate=16000") as ws:
        cid = ws.receive_json()["id"]
        assert watch.receive_json()["kind"] == "started"
        ws.send_bytes((rng.normal(0, 60, 1600)).astype("<i2").tobytes())
        while "agent" not in kinds or not audio:
            m = ws.receive()
            if m.get("bytes"):
                audio += len(m["bytes"])
            elif m.get("text"):
                kinds.append(json.loads(m["text"])["kind"])
        assert c.get("/api/live").json()[0]["id"] == cid
        assert c.post(f"/api/live/{cid}/hangup").json()["ok"]
        with pytest.raises(WebSocketDisconnect):
            while True:
                if ws.receive()["type"] == "websocket.close":
                    raise WebSocketDisconnect
    for _ in range(200):
        if not core.live:
            break
        time.sleep(0.01)
    call = c.get(f"/api/calls/{cid}").json()
    assert call["ended"] and call["turns"][0]["role"] == "agent" and call["has_recording"]
    assert c.get(f"/api/calls/{cid}/recording").headers["content-type"].startswith("audio/")


def test_voice_call_is_refused_when_full(home):
    core, c = site(home)
    core.cfg.calls.limit = 0
    with c:
        ready(c)
        with c.websocket_connect(f"{WS}/ws/call?business=galnet&rate=48000") as ws:
            assert "תפוסים" in ws.receive_json()["text"]
        with c.websocket_connect(f"{WS}/ws/chat?business=nope") as ws:
            assert ws.receive_json()["kind"] == "error"
