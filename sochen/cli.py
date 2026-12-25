"""שורת הפקודה: sochen מפעיל את הסוכן ופותח את לוח הבקרה. שאר הפקודות: setup, doctor, chat, simulate."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import logging
import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

from . import __version__
from .config import Config, ConfigError, load_config

ROOT = Path(__file__).resolve().parent.parent


def home(given: str = "") -> Path:
    """התיקייה של ההתקנה: מה שנבחר, או התיקייה הנוכחית אם יש בה עסקים, או תיקיית התוכנה."""
    if given or os.environ.get("SOCHEN_HOME"):
        return Path(given or os.environ["SOCHEN_HOME"])
    here = Path.cwd()
    return here if (here / "businesses").is_dir() or (here / "sochen.yaml").exists() else ROOT


def _say(text: str = "", mark: str = "") -> None:
    print(f"{mark} {text}".strip(), flush=True)


def _url(cfg: Config) -> str:
    host = "localhost" if cfg.server.host in ("0.0.0.0", "127.0.0.1", "::", "::1") else cfg.server.host
    return f"{'https' if cfg.server.certificate else 'http'}://{host}:{cfg.server.port}"


def _busy(cfg: Config) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", cfg.server.port)) == 0


# ------------------------------------------------------------------ הפעלה

def serve(cfg: Config, browser: bool = True) -> int:
    import uvicorn

    from .app import App
    from .server.web import create

    url = _url(cfg)
    if _busy(cfg):
        _say(f"הסוכן כבר פועל, או שתוכנה אחרת משתמשת בפורט {cfg.server.port}. לוח הבקרה: {url}")
        if browser:
            webbrowser.open(url)
        return 1
    core = App(cfg)
    server = uvicorn.Server(uvicorn.Config(create(core), host=cfg.server.host, port=cfg.server.port, log_level="warning", ws_max_size=2 ** 20,
                                           ssl_certfile=cfg.server.certificate or None, ssl_keyfile=cfg.server.key or None))

    def announce() -> None:
        while not server.started:
            if server.should_exit:
                return
            time.sleep(0.05)
        _say(f"Sochen {__version__}: {url}")
        _say("הסוכן פועל. כדי לעצור, סוגרים את החלון הזה.")
        if browser:
            webbrowser.open(url)
    threading.Thread(target=announce, daemon=True).start()
    with contextlib.suppress(KeyboardInterrupt):
        server.run()
    return 0


# ------------------------------------------------------------------ התקנה

def _bar(done: int, total: int) -> str:
    part = done / total if total else 0
    return f"[{'#' * int(part * 24):<24}] {part:4.0%}  {done / 1e9:.1f}/{total / 1e9:.1f} GB"


def install(cfg: Config, model: str = "", yes: bool = False) -> int:
    from .app import App

    async def go() -> int:
        core = App(cfg)
        s = core.setup
        s.model = model
        s.look()
        view = s.snapshot()
        _say(f"המחשב: {view['machine']}")
        if view["problem"]:
            _say(view["problem"])
            return 1
        _say(view["why"])
        _say(f"{'מודל השפה: ' + view['model'] + '. ' if view['model'] else ''}בסך הכול יורדים עד {view['size']} ג'יגה, פעם אחת בלבד. פנויים בדיסק {view['free']} ג'יגה.")
        if not yes and sys.stdin.isatty() and input("להמשיך? [Enter = כן, n = לא] ").strip().lower() in ("n", "no", "לא", "ל"):
            return 1
        shown: dict[str, str] = {}

        def tell() -> None:
            for st in s.steps:
                if st.state != "waiting" and shown.get(st.id) not in ("done", "failed"):
                    if st.id not in shown:
                        _say(f"\n{st.title}")
                    shown[st.id] = st.state
                    if st.state == "working" and sys.stdout.isatty():
                        print(f"\r  {_bar(st.done, st.total) if st.total else st.note:<72}", end="", flush=True)
                    elif st.state == "done":
                        print("\r  מוכן" + " " * 70, flush=True)
        s.tell = tell
        await s.run(core.try_out)
        await core.stop()
        _say()
        if s.error:
            _say(s.error)
            return 1
        _report(s.speed)
        _say("ההתקנה הסתיימה. להפעלה: sochen")
        return 0
    return asyncio.run(go())


def _report(speed) -> None:
    _say(f"אומדן זמן העיבוד המקומי הוא {speed.wait} (הקשבה {speed.hear}, חשיבה {speed.think}, דיבור {speed.speak}).")
    _say(speed.verdict)
    if not speed.clear:
        _say(f"שימו לב: כשהסוכן הקשיב לעצמו הוא שמע \"{speed.heard}\". ייתכן שיש בעיה בקול או בתמלול.")


# ------------------------------------------------------------------ בדיקת תקינות

def doctor(cfg: Config) -> int:
    """עובר על כל מה שצריך לעבוד, ואומר מה לא ואיך מתקנים."""
    from .app import App
    from .machine import detect
    from .setup import SetupError, measure

    async def go() -> int:
        bad = 0

        def check(ok: bool, text: str, fix: str = "") -> bool:
            nonlocal bad
            bad += not ok
            _say(text if ok or not fix else f"{text} {fix}", "[ V ]" if ok else "[ X ]")
            return ok
        m = detect(cfg.home)
        check(not m.problem, m.problem or f"המחשב: {m.line()}")
        check(m.free > 3, f"מקום פנוי בדיסק: {m.free:.0f} ג'יגה")
        core = App(cfg)
        check(bool(core.businesses), f"עסקים: {', '.join(b.name for b in core.businesses.values()) or 'אין'}", "מוסיפים עסק בלוח הבקרה, תחת \"העסק\".")
        for text in core.broken.values():
            check(False, text)
        await core._load_models()
        for key, name in (("stt", "התמלול"), ("voice", "הקול")):
            check(key not in core.problems, core.problems.get(key) or f"{name} עובד{f' על {core.stt.device}' if key == 'stt' else ''}")
        if hasattr(core.llm, "start"):
            await core.llm.start()
        ok, detail = await core.brain()
        check(ok, "מצב קל, בלי מודל שפה" if core.llm is None else f"המודל {cfg.llm.model} זמין" if ok else detail)
        for line in cfg.phone:
            check(bool(line.user and line.password and line.business in core.businesses), f"קו הטלפון {line.name}: {line.user}@{line.server}",
                  "חסרים שם משתמש, סיסמה, או עסק קיים (business).")
        if not cfg.phone:
            _say("קו טלפון עוד לא הוגדר. אפשר לדבר עם הסוכן מהדפדפן גם בלעדיו.", "[ - ]")
        if ok and not core.problems and core.businesses:
            try:
                _report(await measure(core.llm, core.stt, core.mouth, next(iter(core.businesses.values()))))
            except (SetupError, RuntimeError) as e:
                check(False, f"השיחה לבדיקה נכשלה: {e}")
        await core.stop()
        _say("הכול תקין." if not bad else f"נמצאו {bad} בעיות." + ("" if ok and not core.problems else " להתקנת מה שחסר: sochen setup"))
        return int(bool(bad))
    return asyncio.run(go())


# ------------------------------------------------------------------ צ'אט

def chat(cfg: Config, business: str = "", outbound: bool = False) -> int:
    """שיחה בכתב מהמסוף, לבדיקה מהירה של עסק. לא נשמרת בלוח הבקרה."""
    from .app import App, Refused
    from .brain.conversation import Conversation
    from .brain.free import FreeConversation
    from .store import Store

    async def go() -> int:
        core = App(cfg)
        try:
            b = core.business(business or next(iter(core.businesses), ""))
        except Refused as e:
            _say(str(e))
            return 1
        if hasattr(core.llm, "start") and not await core.llm.start():
            _say(core.llm.engine.problem)
            return 1
        core.understand()
        extra = {"knowledge": core.knowledge, "replies": core._replies.get(b.id)} if b.free and core.llm else {}
        conv = (FreeConversation if extra else Conversation)(b, core.llm, Store(), **extra, direction="outbound" if outbound else "inbound", channel="chat")
        _say(f"{b.agent.name}: {conv.opening().text}")
        while not conv.ended:
            try:
                text = (await asyncio.to_thread(input, "> ")).strip()
            except (EOFError, KeyboardInterrupt):
                break
            if text:
                print(f"{b.agent.name}: ", end="", flush=True)
                async for s in conv.reply(text):
                    print(s.text, end=" ", flush=True)
                print()
        result = await conv.finish()
        _say(f"\n{result['summary']}")
        await core.stop()
        return 0
    return asyncio.run(go())


# ------------------------------------------------------------------ לקוחות מדומים

_OUTCOMES = {"booked": "נקבעה פגישה", "lead": "השאיר פרטים", "ordered": "הזמין", "callback": "לחזור אליו", "info_sent": "מחכה לפרטים", "info": "קיבל תשובות",
             "retained": "נשאר לקוח", "undecided": "עוד מתלבט", "cancelled": "ביטל", "solved": "התקלה נפתרה", "ticket": "נפתחה פנייה", "transferred": "הועבר לנציג",
             "visit_cancelled": "ביטל מועד", "not_interested": "לא מעוניין", "opt_out": "ביקש שלא יתקשרו", "no_answer": "לא ענה"}


def simulate(cfg: Config, business: str = "", only: str = "", brief: bool = False) -> int:
    """הסוכן מדבר עם לקוחות שהמודל משחק. מראה את השיחות, ובסוף מה עבד ומה חסר לו במידע."""
    from .app import App, Refused
    from .brain.llm import LLMError
    from .sim import measure, play_all
    from .sim.customers import for_business

    async def go() -> int:
        core = App(cfg)
        try:
            b = core.business(business or next(iter(core.businesses), ""))
        except Refused as e:
            _say(str(e))
            return 1
        if core.llm is None:
            _say("הלקוחות המדומים צריכים מודל שפה, והמחשב הזה במצב הקל. אפשר להוסיף מודל: sochen setup --model gemma4:e4b")
            return 1
        everyone = for_business(b)
        wanted = [c for c in everyone if not only or c.id in only.split(",")]
        if not wanted:
            _say(f"אין לקוח כזה. אפשר לבחור מתוך: {', '.join(c.id for c in everyone)}")
            return 1
        talks = []

        def tell(who: str, text: str) -> None:
            if not brief:
                _say(f"  {b.agent.name if who == 'agent' else 'לקוח'}: {text}")
        try:
            _say(f"{len(wanted)} שיחות עם לקוחות מדומים של {b.name}.")
            async for t in play_all(b, core.llm, wanted, tell=tell):
                talks.append(t)
                _say(f"{t.customer.who}, {t.customer.label}: {_OUTCOMES.get(t.outcome, t.outcome)}", "[ V ]" if t.good else "[ ! ]")
                _say()
        except LLMError as e:
            _say(f"{e}. להתקנת מה שחסר: sochen setup")
            return 1
        finally:
            await core.stop()
        m = measure(talks)
        _say(f"{m['good']} מתוך {m['calls']} שיחות הגיעו למה שהלקוח רצה.")
        _say(f"הסוכן דיבר {m['turns']} פעמים, בדרך כלל {m['words']:g} מילים. {m['questions']:.0%} מהן נגמרו בשאלה.")
        _say(f"{m['at_once']:.0%} מהתשובות נאמרו מיד, בלי לחכות למודל.")
        if m["gaps"]:
            _say("שאלות שלא הייתה לו עליהן תשובה. כדאי להוסיף אותן בלוח הבקרה, תחת \"העסק\":")
            for q in m["gaps"]:
                _say(f"- {q}")
        return 0
    return asyncio.run(go())


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr, sys.stdin):          # ב-Windows ברירת המחדל לא יודעת עברית
        with contextlib.suppress(AttributeError, ValueError):
            stream.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="sochen", description="סוכן קולי בעברית, שרץ כולו על המחשב שלך.")
    p.add_argument("--home", default="", help="תיקיית ההתקנה, אם היא לא התיקייה הנוכחית")
    p.add_argument("--no-browser", action="store_true", help="בלי לפתוח את הדפדפן")
    p.add_argument("--verbose", action="store_true", help="יומן מפורט")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", metavar="פקודה")
    s = sub.add_parser("setup", help="התקנת המודלים והתאמה למחשב")
    s.add_argument("--model", default="", help="e2b או e4b למנוע הפנימי, או שם של מודל מהספרייה של Ollama")
    s.add_argument("--yes", action="store_true", help="בלי לשאול")
    sub.add_parser("doctor", help="בדיקה שהכול עובד, ומה לתקן")
    c = sub.add_parser("chat", help="שיחה בכתב עם הסוכן, כאן בחלון")
    c.add_argument("business", nargs="?", default="", help="שם התיקייה של העסק")
    c.add_argument("--outbound", action="store_true", help="הסוכן הוא זה שמתקשר")
    m = sub.add_parser("simulate", help="הסוכן מדבר עם לקוחות מדומים, ורואים איפה הוא נתקע")
    m.add_argument("business", nargs="?", default="", help="שם התיקייה של העסק")
    m.add_argument("--only", default="", help="רק לקוחות מסוימים, למשל ready,price")
    m.add_argument("--brief", action="store_true", help="רק הסיכום, בלי השיחות עצמן")
    a = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO if a.verbose else logging.WARNING, format="%(asctime)s %(name)s: %(message)s", datefmt="%H:%M:%S")
    try:
        cfg = load_config(home(a.home))
    except ConfigError as e:
        _say(str(e))
        return 2
    if a.command == "setup":
        return install(cfg, a.model, a.yes)
    if a.command == "doctor":
        if not a.verbose:
            logging.disable(logging.ERROR)                      # כל בעיה כבר מודפסת בשורה משלה
        return doctor(cfg)
    if a.command == "chat":
        return chat(cfg, a.business, a.outbound)
    if a.command == "simulate":
        return simulate(cfg, a.business, a.only, a.brief)
    return serve(cfg, not a.no_browser)


if __name__ == "__main__":
    sys.exit(main())
