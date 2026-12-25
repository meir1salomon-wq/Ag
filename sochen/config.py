"""הגדרות המערכת, מקובץ sochen.yaml אחד. כל שדה רשות, וברירות המחדל מתאימות למחשב אחד עם Ollama."""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any

import yaml

from .phone.line import LineConfig


class ConfigError(ValueError):
    pass


_WEEK = {"ראשון": "09:00-20:00", "שני": "09:00-20:00", "שלישי": "09:00-20:00", "רביעי": "09:00-20:00", "חמישי": "09:00-20:00",
         "שישי": "09:00-13:00"}


@dataclass
class Llm:
    kind: str = "ollama"                     # builtin: המנוע הפנימי, שרץ על המעבד בלי כרטיס מסך. ollama, openai לכל שרת תואם (llama.cpp, LM Studio, vLLM), או none: המצב הקל, בלי מודל שפה
    url: str = "http://127.0.0.1:11434"
    model: str = "gemma4:12b"
    temperature: float = 0.6
    context: int = 8192
    api_key: str = ""
    threads: int = 0                         # builtin: על כמה ליבות לחשב. 0 = לפי המחשב
    economy: bool = True                     # המודל קורא ומסכם רק כשצריך. false: אחרי כל תור, ובכל שיחה


@dataclass
class Stt:
    model: str = "models/whisper-he"
    device: str = "auto"                     # auto | cuda | cpu
    precision: str = "default"
    beam: int = 0                            # 0 = לפי החומרה


@dataclass
class VoiceConfig:
    folder: str = "models/blue"
    steps: int = 8                           # יותר צעדים = איכות גבוהה יותר ואיטי יותר. בשיחה חיה בלי כרטיס מסך: 5 לכל היותר
    gpu: bool = False


@dataclass
class Server:
    host: str = "127.0.0.1"                  # 0.0.0.0 כדי להיכנס גם ממחשבים אחרים, ואז חובה סיסמה
    port: int = 8700
    password: str = ""
    names: list[str] = field(default_factory=list)      # שמות נוספים שדרכם נכנסים, אם יש כתובת אינטרנט
    certificate: str = ""                    # תעודת HTTPS. נדרשת לשיחה מהדפדפן ממחשב אחר
    key: str = ""


@dataclass
class Calls:
    limit: int = 2                           # כמה שיחות קוליות במקביל
    record: bool = True
    ring: float = 35.0


@dataclass
class Outbound:
    hours: dict[str, str] = field(default_factory=lambda: dict(_WEEK))      # מתי מותר להתקשר ללקוחות
    callbacks: bool = False                  # לחזור לבד ללקוחות שביקשו שיחזרו אליהם
    tries: int = 3
    retry_minutes: int = 120


@dataclass
class Config:
    home: Path
    llm: Llm = field(default_factory=Llm)
    stt: Stt = field(default_factory=Stt)
    voice: VoiceConfig = field(default_factory=VoiceConfig)
    server: Server = field(default_factory=Server)
    calls: Calls = field(default_factory=Calls)
    outbound: Outbound = field(default_factory=Outbound)
    phone: list[LineConfig] = field(default_factory=list)

    @property
    def file(self) -> Path:
        return self.home / "sochen.yaml"

    @property
    def businesses(self) -> Path:
        return self.home / "businesses"

    @property
    def data(self) -> Path:
        return self.home / "data"

    def path(self, value: str) -> Path:
        p = Path(value).expanduser()
        return p if p.is_absolute() else self.home / p


def _section(cls: type, raw: Any, name: str, file: Path) -> Any:
    if not isinstance(raw, dict):
        raise ConfigError(f"בקובץ {file}: החלק '{name}' לא במבנה הנכון.")
    known = {f.name: f for f in fields(cls)}
    if extra := set(raw) - set(known):
        raise ConfigError(f"בקובץ {file}: בחלק '{name}' יש שדה לא מוכר: '{sorted(map(str, extra))[0]}'. אפשרי: {', '.join(known)}.")
    out = {}
    for k, v in raw.items():
        want = str(known[k].type)
        try:
            out[k] = (bool(v) if want == "bool" else int(v) if want == "int" else float(v) if want == "float"
                      else str(v if v is not None else "") if want == "str" else v or known[k].default_factory())
        except (TypeError, ValueError) as e:
            raise ConfigError(f"בקובץ {file}: הערך של {name}.{k} צריך להיות מספר.") from e
    return cls(**out)


def load_config(home: str | Path) -> Config:
    home = Path(home).expanduser().resolve()
    cfg = Config(home)
    if not cfg.file.exists():
        return cfg
    try:
        raw = yaml.safe_load(cfg.file.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        line = getattr(getattr(e, "problem_mark", None), "line", None)
        raise ConfigError(f"הקובץ {cfg.file} לא תקין{f' בשורה {line + 1}' if line is not None else ''}.") from e
    parts = {"llm": Llm, "stt": Stt, "voice": VoiceConfig, "server": Server, "calls": Calls, "outbound": Outbound}
    if not isinstance(raw, dict) or (extra := set(raw) - set(parts) - {"phone"}):
        raise ConfigError(f"בקובץ {cfg.file} יש חלק לא מוכר: '{sorted(map(str, extra))[0] if isinstance(raw, dict) else raw}'.")
    for name, cls in parts.items():
        if raw.get(name):
            setattr(cfg, name, _section(cls, raw[name], name, cfg.file))
    for i, line in enumerate(raw.get("phone") or []):
        if not isinstance(line, dict) or not line.get("server"):
            raise ConfigError(f"בקובץ {cfg.file}: לקו טלפון מספר {i + 1} חסרה כתובת שרת (server).")
        cfg.phone.append(_section(LineConfig, {"name": f"קו {i + 1}", **line}, "phone", cfg.file))
        cfg.phone[-1].numbers = {str(k): str(v) for k, v in cfg.phone[-1].numbers.items()}
    if cfg.llm.kind not in ("builtin", "ollama", "openai", "none"):
        raise ConfigError(f"בקובץ {cfg.file}: llm.kind צריך להיות builtin, ollama, openai או none.")
    if cfg.server.host not in ("127.0.0.1", "localhost", "::1") and not cfg.server.password:
        raise ConfigError(f"בקובץ {cfg.file}: כשהשרת פתוח למחשבים אחרים (server.host) חובה להגדיר server.password. "
                          "יש שם הקלטות ופרטים של לקוחות.")
    return cfg
