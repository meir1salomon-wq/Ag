"""HP demo checks, without model downloads, microphone or external calls."""

import json
from contextlib import closing

import numpy as np
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from sochen import lite
from sochen.store import Store
from sochen.stt import _short_window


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


@pytest.mark.parametrize("frames", [100, 799, 801, 1384, 2999, 3000])
def test_short_window_preserves_last_phoneme(frames):
    x = np.zeros((80, 3000), np.float32)
    x[-1, frames-1] = 1
    result = _short_window(x)
    assert result.flags.c_contiguous and result.shape[1] == min(3000, max(800, ((frames + 99) // 100 + 1)*100))
    assert result[-1, frames-1] == 1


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
