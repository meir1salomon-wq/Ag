"""HP demo checks, without model downloads, microphone or external calls."""

import json
from contextlib import closing

import numpy as np
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from sochen import lite
from sochen.store import Store


async def answer(conv, text):
    return " ".join([say.text async for say in conv.reply(text)])


async def test_sales_demo_is_honest_and_works_without_llm():
    with closing(Store()) as store:
        c = lite.demo("voice", store)
        c.strict = True
        await c.warm()
        assert "דיגיטלית" in c.opening().text
        assert "אוזניות" in await answer(c, "איך את עוזרת לעסק שלי?")
        assert "לשיחה אחת" in await answer(c, "כמה שיחות אפשר לנהל במקביל?")
        assert "אין מחיר" in await answer(c, "כמה זה עולה?")
        assert "אין לי" in await answer(c, "כמה לקוחות תביאי?")
        await answer(c, "יש לכם סניף בצפון הירח?")
        await c.finish()
        assert not any(c.requests.values())


async def test_question_during_product_choice():
    with closing(Store()) as store:
        c = lite.demo("shop", store)
        c.strict = True
        c.opening()
        assert "399" in await answer(c, "אני רוצה לקנות אוזניות לעבודה")
        assert "249" in await answer(c, "כמה עולות אוזניות משרד?")
        assert "לשנה" in await answer(c, "יש אחריות?")
        assert c.state.waiting == "pick" and not c.state.basket
        assert "25" in await answer(c, "כמה עולה משלוח?")
        assert not store.tickets()


async def test_studio_price_and_objection():
    with closing(Store()) as store:
        c = lite.demo("studio", store)
        c.strict = True
        assert not c.b.compliance["recording"]
        assert "מוקלטת" not in c.opening().text
        assert "60" in await answer(c, "כמה עולה שיעור ניסיון?")
        assert await answer(c, "יקר לי מדי")
        assert "גבעתיים" in await answer(c, "איפה אתם נמצאים?")
        assert not any(c.requests.values())


async def test_model_cache_is_offline_and_repairs_bad_files(monkeypatch, tmp_path):
    (tmp_path / "hp").mkdir()
    path = tmp_path / "model"
    path.write_bytes(b"ok")
    entry = dict(path="model", size=2, sha256=lite._digest(path), url="/demo")
    (tmp_path / "hp/models.json").write_text(json.dumps([entry]))
    monkeypatch.setattr(lite, "ROOT", tmp_path)
    attempts = []

    async def fetch(http, url, target, size, digest, progress):
        attempts.append(target)
        target.write_bytes(b"ok")

    monkeypatch.setattr(lite, "_fetch", fetch)
    await lite.prepare(tmp_path)
    assert not attempts
    path.write_bytes(b"no")
    await lite.prepare(tmp_path)
    assert attempts == [path]


def test_lite_loopback_and_single_session():
    class Mouth:
        rate = 16000

        async def say(self, *args, **kwargs):
            return np.ones(1600, np.float32) * 0.1

    with TestClient(lite.create(None, Mouth()), base_url=lite.URL) as client:
        assert "התחלת שיחה" in client.get("/").text
        assert client.get("/api/calls").status_code == 404
        assert client.get("/", headers={"host": "other.example"}).status_code == 400
        url = lite.URL.replace("http:", "ws:") + "/ws/call?business=voice"
        for address, origin in [(url, "https://other.example"), (url + "&rate=0", lite.URL)]:
            with pytest.raises(WebSocketDisconnect), client.websocket_connect(address, headers={"origin": origin}):
                pytest.fail("unsafe connection accepted")
        with client.websocket_connect(url, headers={"origin": lite.URL}) as first:
            assert first.receive_json()["kind"] == "agent"
            with client.websocket_connect(url, headers={"origin": lite.URL}) as second:
                assert second.receive_json()["kind"] == "error"
            first.send_json({"hangup": True})
            while first.receive()["type"] != "websocket.close":
                pass


async def test_price_question_with_dropped_syllable():
    with closing(Store()) as store:
        c = lite.demo("studio", store)
        c.strict = True
        c.opening()
        assert "60" in await answer(c, "שלום, כמה על השיעור ניסיון")
        assert "price_question" not in c.director._detect("כמה אנשים בשיעור ניסיון")


@pytest.mark.parametrize(("heard", "expected"), [
    ("איך התעוזרת לעסק שלי", "אוזניות"),
    ("איך אתה עוזרת לאסק שלי?", "אוזניות"),
    ("כמה שיחות אפשר לנהן ומקביל", "לשיחה אחת"),
])
async def test_demo_handles_noisy_microphone_questions(heard, expected):
    with closing(Store()) as store:
        c = lite.demo("voice", store)
        c.strict = True
        c.opening()
        assert expected in await answer(c, heard)
        assert c.history[-2]["content"] == heard
        assert not c.director.know.exact("כמה שיחות לא לנהן ומקביל")
        assert not c.director.know.exact("איך התעוזרת לעסק 123 שלי")
        assert not store.tickets()


async def test_first_laptop_transcript_survives_correction_and_repetition():
    with closing(Store()) as store:
        c = lite.demo("voice", store)
        c.strict = True
        c.opening()
        replies = [await answer(c, c.hear(text)) for text in [
            "איי, מה נשמע, מה שלום איך?", "איי, מה נשמע, מה שלום איך? מתה סוגר",
            "צריכה להדגים את הקישורים שלך", "עצריך להדגים לי תקישורים",
            "מה תפקידי, חמאטוס?", "מה תפקידך, מה עד עושה",
        ]]
        assert len(set(replies)) == len(replies)
        assert "אוזניות" in replies[2] and "שקט בנסיעות" in replies[3]
        assert "לקוחות" in replies[4] and "התפקיד" in replies[5]
        assert not any(word in " ".join(replies) for word in ("נחזור", "לקוחה", "הצוות", "אברר"))
        assert not store.tickets()


async def test_showcase_choice_objection_and_no_real_order():
    with closing(Store()) as store:
        c = lite.demo("voice", store)
        c.strict = True
        c.opening()
        assert "אוזניות" in await answer(c, "שלום")
        assert "נסיעות" in await answer(c, "כן")
        assert "399" in await answer(c, "אני בעיקר נוסע ברכבת")
        assert "150" in await answer(c, "זה יקר לי מדי")
        assert "249" in await answer(c, "למעשה אני בעיקר בזום")
        assert "לשנה" in await answer(c, "יש אחריות?")
        assert "הדגמה" in await answer(c, "כן")
        await answer(c, "לא תודה")
        assert c.ended and not c.transfer and not c.state.actions
        await c.finish()
        assert not store.tickets() and not any(c.requests.values())


async def test_showcase_rewind_and_service():
    with closing(Store()) as store:
        c = lite.demo("voice", store)
        c.strict = True
        c.opening()
        assert "אוזניות" in await answer(c, "תמכרי לי משהו")
        assert c.rewind() == "תמכרי לי משהו" and c.state.stage == "open"
        assert "פילאטיס" in await answer(c, "יש לי סטודיו לפילאטיס")
        assert "60" in await answer(c, "כמה עולה שיעור ניסיון?")
        assert "לא קבענו" in await answer(c, "בערב")
        assert not store.tickets()


@pytest.mark.parametrize("q", ["לא רוצה הדגמה", "בלי הדגמה בבקשה", "אל תדגימי", "תשלחי לי קישור", "לא תודה"])
async def test_showcase_respects_no_and_does_not_fake_links(q):
    with closing(Store()) as store:
        c = lite.demo("voice", store)
        c.opening()
        reply = await answer(c, q)
        assert "נכנסת לחנות" not in reply and "שלחתי" not in reply and not c.state.actions


async def test_prime_prepares_four_public_openers_only():
    class Probe:
        def __init__(self):
            self.prepared = []

        async def say(self, text, voice, who, speed, keep):
            assert voice == "noa" and who is None and keep
            self.prepared.append(text)

    probe = Probe()
    await lite.prime(probe)
    assert len(set(probe.prepared)) == 4


async def test_only_selected_asr_is_downloaded_once(monkeypatch, tmp_path):
    (tmp_path / "hp").mkdir()
    cache = tmp_path / "models"
    packed = tmp_path / "packed"
    packed.write_bytes(b"small")
    raw = tmp_path / "large"
    raw.write_bytes(b"original")
    manifest = [dict(path="ears/model.bin", url="/fast", size=8, sha256=lite._digest(raw)),
                dict(path="ivrit-v2/model.bin", url="/he", size=8, sha256=lite._digest(raw),
                     compressed_size=5, compressed_sha256=lite._digest(packed))]
    (tmp_path / "hp/models.json").write_text(json.dumps(manifest))
    calls = []

    async def fetch(http, url, target, size, digest, progress):
        calls.append(url)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw.read_bytes())

    monkeypatch.setattr(lite, "ROOT", tmp_path)
    monkeypatch.setattr(lite, "_fetch", fetch)
    monkeypatch.setattr(lite, "shrink", lambda src, dst: dst.write_bytes(packed.read_bytes()))
    for fast in [False, False, True, True, False]:
        await lite.prepare(cache, fast)
    assert calls == ["/he", "/fast"]


@pytest.mark.parametrize(("budget", "result"), [("שלוש מאות", "249"), ("מאתיים", "לחרוג"), ("450 שקל", "399")])
async def test_budget_after_price_objection(budget, result):
    with closing(Store()) as store:
        c = lite.demo("voice", store)
        c.strict = True
        c.opening()
        await answer(c, "תמכרי לי אוזניות")
        assert "399" in await answer(c, "אני בעיקר ברכבת")
        assert "תקציב" in await answer(c, "יקר לי")
        assert result in await answer(c, budget)
        assert not c.state.actions
