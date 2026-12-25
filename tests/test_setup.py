"""ההתקנה: בחירת מודל לפי המחשב, הורדה שממשיכה אחרי ניתוק, Ollama, קובץ ההגדרות ושורת הפקודה."""

import asyncio
import hashlib
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from sochen import cli, setup
from sochen.config import Config, load_config
from sochen.machine import Machine, choose, detect
from sochen.setup import Setup, SetupError, Source, Speed, Step, download, pull, write_config

FILES = {"model.bin": bytes(range(256)) * 9000, "config.json": b"{}", "onnx/a.onnx": b"x" * 5000, "README.md": b"hi"}


class Fake(BaseHTTPRequestHandler):
    """מחקה את Hugging Face ואת Ollama. ``cut`` מנתק באמצע, ו-``spoil`` שולח בתים שגויים."""
    cut, spoil, models, asked, extra = 0, 0, [], [], []

    def log_message(self, *a):
        pass

    def _json(self, data, status=200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/api/models/gone"):
            return self._json({"error": "not found"}, 404)
        if self.path.startswith("/api/models/"):
            return self._json([{"type": "file", "path": p, "size": len(d), "lfs": {"oid": hashlib.sha256(d).hexdigest()}} for p, d in FILES.items()]
                              + [{"type": "directory", "path": "onnx", "size": 0}, *Fake.extra])
        if self.path == "/api/version":
            return self._json({"version": "1"})
        if self.path == "/api/tags":
            return self._json({"models": [{"name": m} for m in Fake.models]})
        name = re.search(r"/resolve/[^/]+/(.+)$", self.path)[1]
        data, start = FILES[name], 0
        if r := self.headers.get("Range"):
            start = int(r[6:-1])
        Fake.asked.append((name, start))
        self.send_response(206 if start else 200)
        self.send_header("Content-Length", str(len(data) - start))
        self.end_headers()
        body = data[start:]
        if name == "model.bin" and Fake.cut:
            Fake.cut -= 1
            self.wfile.write(body[:len(body) // 2])
            self.wfile.flush()
            return self.connection.close()
        if name == "model.bin" and Fake.spoil:
            Fake.spoil -= 1
            body = b"!" + body[1:]
        self.wfile.write(body)

    def do_POST(self):
        model = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["model"]
        self.send_response(200)
        self.end_headers()
        lines = [{"error": "pull model manifest: file does not exist"}] if model == "gemma4:none" else [
            {"status": "pulling manifest"}, {"status": "pulling", "digest": "a", "total": 100, "completed": 40},
            {"status": "pulling", "digest": "b", "total": 50, "completed": 50}, {"status": "pulling", "digest": "a", "total": 100, "completed": 100},
            {"status": "success"}]
        if len(lines) > 1:
            Fake.models.append(model)
        for d in lines:
            self.wfile.write(json.dumps(d).encode() + b"\n")


@pytest.fixture
def fake(monkeypatch):
    Fake.cut, Fake.spoil, Fake.models, Fake.asked, Fake.extra = 0, 0, [], [], []

    async def quick(_):
        pass
    monkeypatch.setattr(setup.asyncio, "sleep", quick)
    server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


SRC = Source("org/model", "abc", ("*.bin", "onnx/*"), 0.01, "model.bin")


def get(folder, hub, src=SRC):
    step = Step("ears", "")
    asyncio.run(download(src, folder, step, lambda: None, hub))
    return step


def test_downloads_only_what_is_needed(tmp_path, fake):
    step = get(tmp_path / "m", fake)
    assert (tmp_path / "m/model.bin").read_bytes() == FILES["model.bin"] and (tmp_path / "m/onnx/a.onnx").exists()
    assert not (tmp_path / "m/README.md").exists() and step.done == step.total > 0
    Fake.asked.clear()
    assert get(tmp_path / "m", fake).done == step.total and not Fake.asked           # כבר ירד, לא מורידים שוב


def test_a_cut_download_continues_from_the_same_place(tmp_path, fake):
    Fake.cut = 2
    step = get(tmp_path / "m", fake)
    assert (tmp_path / "m/model.bin").read_bytes() == FILES["model.bin"] and step.done == step.total
    starts = [s for n, s in Fake.asked if n == "model.bin"]
    assert starts[0] == 0 and starts[1] > 0 and starts[2] > starts[1]


def test_a_spoiled_file_is_downloaded_again(tmp_path, fake):
    Fake.spoil = 1
    step = get(tmp_path / "m", fake)
    assert (tmp_path / "m/model.bin").read_bytes() == FILES["model.bin"] and step.done == step.total


def test_download_problems_are_explained(tmp_path, fake):
    with pytest.raises(SetupError, match="לא נמצא"):
        get(tmp_path, fake, Source("gone/x", "a", ("*",), 1, "x"))
    with pytest.raises(SetupError, match="החיבור לאינטרנט"):
        get(tmp_path, "http://127.0.0.1:9")
    Fake.extra = [{"type": "file", "path": "onnx/../../../evil.bin", "size": 1}]
    with pytest.raises(SetupError, match="לא תקינה"):
        get(tmp_path / "a", fake)


def test_model_is_pulled_with_progress(fake):
    step = Step("brain", "")
    assert asyncio.run(pull(fake, "gemma4:12b", step, lambda: None)) and (step.done, step.total) == (150, 150)
    assert not asyncio.run(pull(fake, "gemma4:none", step, lambda: None))


def test_ollama_is_started_when_it_sleeps(tmp_path, fake, monkeypatch):
    """מותקן ולא פועל: מפעילים. לא מותקן: אומרים מה לעשות."""
    port = fake.rsplit(":", 1)[1]
    exe, mark = tmp_path / "ollama", tmp_path / "started"
    exe.write_text(f"#!/bin/sh\necho $1 > {mark}\n")
    exe.chmod(0o755)
    ups = iter([False, False, True])

    async def up(url):
        assert port in url
        return next(ups)
    monkeypatch.setattr(setup, "ollama_up", up)
    monkeypatch.setattr(setup, "ollama_exe", lambda: str(exe))
    assert asyncio.run(setup.ollama_start(fake))
    for _ in range(100):
        if mark.exists() and mark.read_text():
            break
        time.sleep(0.02)
    assert mark.read_text().strip() == "serve"
    ups = iter([False, False, False])
    monkeypatch.setattr(setup, "ollama_exe", lambda: "")
    assert not asyncio.run(setup.ollama_start(fake))
    cfg = Config(tmp_path)
    cfg.llm.url = fake
    monkeypatch.setattr(setup, "_installer", lambda m: [])
    with pytest.raises(SetupError, match="ollama.com/download"):
        asyncio.run(setup.ollama_ready(cfg, Machine("windows"), Step("brain", ""), lambda: None))


@pytest.mark.parametrize("machine,model,device", [
    (Machine("windows", 16, 32, "RTX 4090", 24), "gemma4:26b", "cuda"), (Machine("windows", 8, 32, "RTX 3060", 12), "gemma4:12b", "cuda"),
    (Machine("linux", 8, 16, "RTX 4060", 8), "gemma4:e4b", "cuda"), (Machine("mac", 10, 16, apple=True), "gemma4:12b", "auto"),
    (Machine("mac", 12, 48, apple=True), "gemma4:26b", "auto"), (Machine("windows", 8, 16), "", "cpu"),
    (Machine("windows", 8, 16, "GTX 1050", 4), "", "cpu"), (Machine("windows", 2, 4), "", "cpu")])
def test_model_fits_the_machine(machine, model, device):
    c = choose(machine)
    assert next(iter(c.models), "") == model and c.stt_device == device and c.why


def test_without_a_graphics_card_the_model_runs_on_the_processor():
    """8 ג'יגה מספיקים למודל הקטן. הגדול נבדק רק כשיש 16, ורק אם המחשב הוכיח שהוא מהיר. ב-4 ג'יגה אין מקום לאף אחד."""
    got = [(c.brain, c.bigger) for c in (choose(Machine("windows", 4, ram)) for ram in (3.9, 7.7, 15.8))]
    assert got == [("", ""), ("e2b", ""), ("e2b", "e4b")] and "חכם" in choose(Machine("windows", 4, 8)).why
    assert not choose(Machine("windows", 16, 32, "RTX 4090", 24)).brain


def test_this_machine_is_recognised(tmp_path):
    m = detect(tmp_path / "not/yet")
    assert m.ram > 1 and m.cores and m.free > 0 and m.line()


def full(tmp_path, fake, monkeypatch, check=None, free=100, machine=None, **kw):
    monkeypatch.setattr(setup, "EARS", Source("org/ears", "a", ("*.bin",), 0.01, "model.bin"))
    monkeypatch.setattr(setup, "VOICE", Source("org/voice", "a", ("onnx/*",), 0.01, "onnx/a.onnx"))
    monkeypatch.setattr(setup, "READING", Source("org/reading", "a", ("*.bin",), 0.01, "model.bin"))
    cfg = load_config(tmp_path)
    cfg.llm.url = fake
    seen = []
    s = Setup(cfg, lambda: seen.append([x.state for x in s.steps]), machine or Machine("windows", 8, 32, "RTX 3060", 12, free=free), hub=fake, **kw)
    asyncio.run(s.run(check))
    return s, seen


def test_whole_installation(tmp_path, fake, monkeypatch):
    async def check():
        return Speed(0.3, 0.4, 0.2, "שלום", True)
    s, seen = full(tmp_path, fake, monkeypatch, check)
    assert not s.error and [x.state for x in s.steps] == ["done"] * 4 and ["working", "waiting", "waiting", "waiting"] in seen
    assert (tmp_path / "models/whisper-he/model.bin").exists() and (tmp_path / "models/blue/onnx/a.onnx").exists() and not s.missing()
    (tmp_path / "models/blue/reading/model.bin").unlink()
    assert s.missing() == ["voice"]                             # מי שהתקין גרסה קודמת מקבל את החלק החדש במסך ההתקנה
    cfg = load_config(tmp_path)
    assert cfg.llm.model == "gemma4:12b" and cfg.stt.device == "cuda" and cfg.stt.precision == "int8_float16"
    assert s.snapshot()["speed"]["total"] == 0.9 and "זה מהיר" in s.snapshot()["speed"]["verdict"]


def test_a_weak_machine_needs_no_language_model(tmp_path, fake, monkeypatch):
    """מעט זיכרון: לא יורד מודל שפה, Ollama לא מותקנת, והתמלול מכווץ פעם אחת."""
    done = []
    monkeypatch.setattr(setup, "shrink", lambda a, b: done.append((a.name, b.name)))
    monkeypatch.setattr(setup, "ollama_ready", None)
    weak = Machine("windows", 4, 4, free=100)

    async def check():
        return Speed(0.8, 0, 0.9, "שלום", True, light=True)
    s, _ = full(tmp_path, fake, monkeypatch, check, machine=weak)
    assert not s.error and not Fake.models and done == [("model.bin", "model.bin")] and load_config(tmp_path).llm.kind == "none"
    assert s.snapshot()["model"] == "" and s.speed.total == 0.8 and "זה מהיר" in s.speed.verdict
    s, _ = full(tmp_path, fake, monkeypatch, check, machine=weak)
    assert not s.error and len(done) == 1                       # התקנה חוזרת לא מורידה ולא מכווצת שוב

    monkeypatch.undo()
    s, _ = full(tmp_path, fake, monkeypatch, check, machine=weak, model="gemma4:e4b")
    c = load_config(tmp_path)
    assert not s.error and Fake.models == ["gemma4:e4b"] and (c.llm.kind, c.llm.model) == ("ollama", "gemma4:e4b")


def test_the_model_for_a_plain_computer(tmp_path, fake, monkeypatch):
    """בלי כרטיס מסך: יורד המודל הקטן למנוע הפנימי. מחשב מהיר מקבל גם את הגדול, ואם הוא בכל זאת כבד חוזרים."""
    monkeypatch.setattr(setup, "shrink", lambda a, b: None)
    monkeypatch.setattr(setup, "ollama_ready", None)
    monkeypatch.setitem(FILES, "small.gguf", b"s" * 100)
    monkeypatch.setitem(FILES, "big.gguf", b"b" * 200)
    monkeypatch.setattr(setup, "BRAINS", {k: Source(f"org/{k}", "a", (f,), 0.01, f) for k, f in (("e2b", "small.gguf"), ("e4b", "big.gguf"))})

    def go(home, ram, *speeds, **kw):
        speeds = list(speeds)

        async def check():
            return speeds.pop(0)
        s, _ = full(home, fake, monkeypatch, check, machine=Machine("windows", 4, ram, free=100), **kw)
        assert not s.error and not Fake.models and not speeds
        c = load_config(home)
        assert c.llm.kind == "builtin" and c.path(c.llm.model).is_file() and c.calls.limit == 1 and "brain" not in s.missing()
        return c.llm.model.rsplit("/", 1)[1], s
    slow, fast = Speed(0.9, 1.4, 0.6, rate=8), Speed(0.5, 0.8, 0.3, rate=18)
    model, s = go(tmp_path / "a", 8, fast)
    assert model == "small.gguf" and "E2B" in s.snapshot()["model"]
    assert go(tmp_path / "b", 16, slow)[0] == "small.gguf" and "רגע של מחשבה" in slow.verdict
    assert go(tmp_path / "c", 16, fast, Speed(0.5, 1.5, 0.3, rate=9))[0] == "big.gguf"
    assert go(tmp_path / "d", 16, fast, Speed(0.5, 3.5, 0.3, rate=4), fast)[0] == "small.gguf"
    assert go(tmp_path / "e", 8, slow, model="e4b")[0] == "big.gguf"
    assert go(tmp_path / "e", 8, slow)[0] == "big.gguf"         # התקנה חוזרת לא משנה את מה שנבחר
    (tmp_path / "e/models/brain/big.gguf").unlink()
    assert Setup(load_config(tmp_path / "e")).missing() == ["brain"]


def test_slow_machine_gets_the_smaller_model(tmp_path, fake, monkeypatch):
    speeds = [Speed(0.5, 4.0, 0.3), Speed(0.5, 0.9, 0.3)]

    async def check():
        return speeds.pop(0)
    s, _ = full(tmp_path, fake, monkeypatch, check)
    assert Fake.models == ["gemma4:12b", "gemma4:e4b"] and load_config(tmp_path).llm.model == "gemma4:e4b" and s.speed.total == 1.7


def test_installation_stops_with_a_reason(tmp_path, fake, monkeypatch):
    s, _ = full(tmp_path, fake, monkeypatch, free=3)
    assert "פנויים בדיסק" in s.error and not s.running
    s, _ = full(tmp_path / "b", fake, monkeypatch, model="gemma4:none")
    assert "gemma4:none" in s.error and s.step("brain").state == "failed"

    async def broken():
        raise RuntimeError("הכרטיס לא מגיב")
    s, _ = full(tmp_path, fake, monkeypatch, broken)
    assert "הכרטיס לא מגיב" in s.error and s.step("check").state == "failed"


def test_config_update_keeps_what_the_user_wrote(tmp_path):
    (tmp_path / "sochen.yaml").write_text("# שלי\nllm:\n  model: x   # הערה\nstt: {device: cpu}\ncalls: {limit: 4}\n", encoding="utf-8")
    cfg = load_config(tmp_path)
    write_config(cfg, "gemma4:e4b", "cuda", "int8")
    text = (tmp_path / "sochen.yaml").read_text(encoding="utf-8")
    c = load_config(tmp_path)
    assert "# שלי" in text and "# הערה" in text and c.calls.limit == 4 and c.llm.model == "gemma4:e4b" and c.stt.device == "cpu"


def test_transcription_falls_back_to_the_processor(monkeypatch):
    """כרטיס מסך בלי הספריות הנכונות לא עוצר את הסוכן."""
    import faster_whisper

    from sochen import stt
    tried = []

    class Model:
        def __init__(self, path, device, compute_type, **kw):
            tried.append((device, compute_type))
            self.device = device

        def encode(self, features):
            if self.device != "cpu":
                raise RuntimeError("Library cublas64_12.dll is not found")
    monkeypatch.setattr(faster_whisper, "WhisperModel", Model)
    monkeypatch.setattr(stt.Whisper, "_words", lambda self: None)
    monkeypatch.setattr(stt.Whisper, "_transcribe", lambda self, audio, hint: self._m.encode(audio))
    monkeypatch.setattr(stt, "_devices", lambda wanted: ["cuda", "cpu"])
    w = stt.Whisper("x", "auto")
    assert w.device == "cpu" and w.beam == 2 and tried == [("cuda", "default"), ("cpu", "int8")]


def test_command_line(tmp_path, capsys, monkeypatch):
    with pytest.raises(SystemExit):
        cli.main(["--version"])
    (tmp_path / "sochen.yaml").write_text("foo: 1", encoding="utf-8")
    assert cli.main(["--home", str(tmp_path), "doctor"]) == 2 and "foo" in capsys.readouterr().out
    (tmp_path / "sochen.yaml").unlink()
    assert cli.main(["--home", str(tmp_path), "doctor"]) == 1
    out = capsys.readouterr().out
    assert "עוד לא הותקן" in out and "sochen setup" in out
    monkeypatch.chdir(tmp_path)
    assert cli.home() == cli.ROOT and cli.home("x").name == "x"
    (tmp_path / "businesses").mkdir()
    assert cli.home() == tmp_path
