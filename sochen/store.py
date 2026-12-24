"""אחסון מקומי ב-SQLite: שיחות, לידים, פגישות, פניות ורשימת "לא להתקשר". הכול נשאר על המחשב."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timedelta
from pathlib import Path
from statistics import median
from typing import Any

_SCHEMA = """
create table if not exists calls(
  id text primary key, business text not null, direction text, channel text, phone text, started text not null, ended text,
  seconds real, mode text, stage text, outcome text, gender text, name text, summary text, state text, recording text,
  wait real, answer_wait real, wave text);
create table if not exists turns(
  id integer primary key, call_id text not null, at real, role text, text text, meta text);
create table if not exists leads(
  id integer primary key, business text not null, phone text, name text, email text, status text, interest text, notes text,
  call_id text, created text, updated text);
create unique index if not exists leads_phone on leads(business, phone) where phone is not null;
create table if not exists bookings(
  id integer primary key, business text not null, slot text not null, what text, name text, phone text, call_id text,
  status text default 'scheduled', created text, people integer default 1, minutes integer default 0, note text);
create table if not exists tickets(
  id integer primary key, business text not null, kind text, title text, details text, name text, phone text, call_id text,
  status text default 'open', created text, due text);
create table if not exists do_not_call(phone text primary key, reason text, at text);
create table if not exists gaps(
  id integer primary key, business text not null, question text, call_id text, status text default 'open', at text, answered text,
  times integer default 1);
create table if not exists outbox(
  id integer primary key, business text not null, phone text not null, name text, reason text, due text not null, tries integer default 0,
  status text default 'waiting', note text, ticket integer, created text);
create index if not exists turns_call on turns(call_id);
create index if not exists calls_business on calls(business, started);
"""


GOOD = {"booked", "ordered", "lead", "solved", "retained"}                                        # שיחות שהגיעו למטרה
SILENT = {"no_answer", "voicemail", "busy", "failed", "bad_number", "wrong_number", "interrupted"}               # לא הייתה שיחה עם לקוח


def _summary(rows: list[dict]) -> dict:
    talks = [r for r in rows if r["outcome"] not in SILENT]
    waits = [r["wait"] for r in rows if r["wait"] is not None]
    answers = [r["answer_wait"] for r in rows if r["answer_wait"] is not None]
    return {"calls": len(rows), "talks": len(talks), "won": sum(r["outcome"] in GOOD for r in rows),
            "seconds": round(sum(r["seconds"] or 0 for r in talks)), "wait": median(waits) if waits else None,
            "answer_wait": median(answers) if answers else None}


class Store:
    def __init__(self, path: str | Path = ":memory:"):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        with self._lock:
            self._db.executescript("pragma journal_mode=wal; pragma foreign_keys=on;" + _SCHEMA)
            self._upgrade()

    def _upgrade(self) -> None:
        """מסד נתונים שנוצר בגרסה קודמת מקבל את העמודות שנוספו מאז."""
        fresh = sqlite3.connect(":memory:")
        fresh.executescript(_SCHEMA)
        for (table,) in fresh.execute("select name from sqlite_master where type='table'").fetchall():
            have = {r["name"] for r in self._db.execute(f"pragma table_info({table})")}
            for _, name, kind, _, default, _ in fresh.execute(f"pragma table_info({table})").fetchall():
                if name not in have:
                    self._db.execute(f"alter table {table} add column {name} {kind}{f' default {default}' if default else ''}")
        fresh.close()

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def _run(self, sql: str, args: tuple = ()) -> sqlite3.Cursor:
        with self._lock:
            cur = self._db.execute(sql, args)
            self._db.commit()
            return cur

    def rows(self, sql: str, args: tuple = ()) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._db.execute(sql, args).fetchall()]

    # ---- שיחות

    def recover(self) -> None:
        """אחרי כיבוי פתאומי של המחשב: שיחות שנקטעו נסגרות, וחיוגים שהיו באמצע חוזרים לתור."""
        self._run("update calls set outcome='interrupted', ended=started, "
                  "seconds=coalesce((select max(at) from turns where call_id=calls.id),0) where ended is null")
        self._run("update outbox set status='waiting' where status='calling'")

    def start_call(self, call_id: str, business: str, direction: str, channel: str, phone: str | None, at: datetime) -> None:
        self._run("insert into calls(id,business,direction,channel,phone,started) values(?,?,?,?,?,?)",
                  (call_id, business, direction, channel, phone, at.isoformat(timespec="seconds")))

    def add_turn(self, call_id: str, at: float, role: str, text: str, meta: dict | None = None) -> None:
        self._run("insert into turns(call_id,at,role,text,meta) values(?,?,?,?,?)",
                  (call_id, round(at, 2), role, text, json.dumps(meta or {}, ensure_ascii=False)))

    def last_turn(self, call_id: str) -> int:
        return self.rows("select coalesce(max(id),0) as id from turns where call_id=?", (call_id,))[0]["id"]

    def drop_turns(self, call_id: str, after: int) -> None:
        self._run("delete from turns where call_id=? and id>?", (call_id, after))

    def update_call(self, call_id: str, **fields: Any) -> None:
        cols = ", ".join(f"{k}=?" for k in fields)
        self._run(f"update calls set {cols} where id=?", (*fields.values(), call_id))

    def call(self, call_id: str) -> dict | None:
        found = self.rows("select * from calls where id=?", (call_id,))
        if not found:
            return None
        found[0]["turns"] = self.rows("select at,role,text,meta from turns where call_id=? order by id", (call_id,))
        return found[0]

    def calls(self, business: str | None = None, limit: int = 100) -> list[dict]:
        where, args = ("where business=?", (business,)) if business else ("", ())
        return self.rows(f"select * from calls {where} order by started desc, rowid desc limit ?", (*args, limit))

    def last_call_with(self, business: str, phone: str) -> dict | None:
        r = self.rows("select * from calls where business=? and phone=? and summary is not null order by started desc, rowid desc limit 1",
                      (business, phone))
        return r[0] if r else None

    # ---- לידים, פגישות, פניות

    def save_lead(self, business: str, call_id: str, at: datetime, **f: Any) -> int:
        """ליד אחד לכל טלפון. שיחה נוספת מעדכנת את הקיים, ולא מוחקת פרט שכבר ידוע."""
        ts = at.isoformat(timespec="seconds")
        phone = f.get("phone")
        with self._lock:
            old = self.rows("select * from leads where business=? and phone=?", (business, phone)) if phone else []
            old = old or self.rows("select * from leads where call_id=?", (call_id,))
            keys = ("phone", "name", "email", "status", "interest", "notes")
            if old:
                vals = [f.get(k) or old[0][k] for k in keys]
                self._run("update leads set phone=?,name=?,email=?,status=?,interest=?,notes=?,call_id=?,updated=? where id=?",
                          (*vals, call_id, ts, old[0]["id"]))
                return old[0]["id"]
            return self._run("insert into leads(business,phone,name,email,status,interest,notes,call_id,created,updated) "
                             "values(?,?,?,?,?,?,?,?,?,?)", (business, *(f.get(k) for k in keys), call_id, ts, ts)).lastrowid

    def leads(self, business: str | None = None) -> list[dict]:
        where, args = ("where business=?", (business,)) if business else ("", ())
        return self.rows(f"select * from leads {where} order by updated desc", args)

    def book(self, business: str, slot: str, what: str, call_id: str, at: datetime, name: str | None = None,
             phone: str | None = None, people: int = 1, minutes: int = 0, note: str = "") -> int:
        return self._run("insert into bookings(business,slot,what,name,phone,call_id,created,people,minutes,note) values(?,?,?,?,?,?,?,?,?,?)",
                         (business, slot, what, name, phone, call_id, at.isoformat(timespec="seconds"), people, minutes, note)).lastrowid

    def update_booking(self, booking_id: int, **fields: Any) -> None:
        cols = ", ".join(f"{k}=?" for k in fields)
        self._run(f"update bookings set {cols} where id=?", (*fields.values(), booking_id))

    def taken(self, business: str, heads: bool = True) -> list[tuple[str, int, int]]:
        """השעות התפוסות: מתי, לכמה דקות, וכמה מקומות. ``heads``: סופרים אנשים. בלי זה סופרים הזמנות, כמו שולחנות."""
        rows = self.rows("select slot, people, minutes from bookings where business=? and status='scheduled'", (business,))
        return [(r["slot"], r["minutes"] or 0, max(1, r["people"] or 1) if heads else 1) for r in rows]

    def next_booking(self, business: str, phone: str, now: datetime) -> dict | None:
        """המועד הקרוב של הלקוח הזה, אם קבע."""
        r = self.rows("select * from bookings where business=? and phone=? and status='scheduled' and slot>=? order by slot limit 1",
                      (business, phone, now.isoformat(timespec="minutes")))
        return r[0] if r else None

    def bookings(self, business: str | None = None) -> list[dict]:
        where, args = ("where business=?", (business,)) if business else ("", ())
        return self.rows(f"select * from bookings {where} order by slot", args)

    def open_ticket(self, business: str, kind: str, title: str, details: str, call_id: str, at: datetime,
                    name: str | None = None, phone: str | None = None, due: datetime | None = None) -> int:
        return self._run("insert into tickets(business,kind,title,details,name,phone,call_id,created,due) values(?,?,?,?,?,?,?,?,?)",
                         (business, kind, title, details, name, phone, call_id, at.isoformat(timespec="seconds"),
                          due.isoformat(timespec="minutes") if due else None)).lastrowid

    def fill_contact(self, call_id: str, name: str | None, phone: str | None) -> None:
        """השם והטלפון נאספים לפעמים אחרי שהפנייה כבר נפתחה. כאן הם מושלמים בדיעבד."""
        for table in ("tickets", "bookings"):
            self._run(f"update {table} set name=coalesce(name,?), phone=coalesce(phone,?) where call_id=?", (name, phone, call_id))

    def add_to_ticket(self, call_id: str, kind: str, text: str) -> None:
        """הלקוח הוסיף משהו על פנייה שכבר נפתחה בשיחה הזאת. בלי ``kind``: על האחרונה."""
        if not kind:
            self._run("update tickets set details=trim(coalesce(details,'') || char(10) || ?, char(10)) where id=(select max(id) from tickets where call_id=?)", (text, call_id))
            return
        self._run("update tickets set details=trim(coalesce(details,'') || char(10) || ?, char(10)) where call_id=? and kind=?", (text, call_id, kind))

    def update_order(self, call_id: str, title: str, details: str) -> bool:
        """הלקוח שינה הזמנה שהצוות עוד לא טיפל בה. שקר כשאין כבר מה לעדכן."""
        return bool(self._run("update tickets set title=?, details=? where call_id=? and kind='order' and status='open'", (title, details, call_id)).rowcount)

    def withdraw_order(self, call_id: str) -> bool:
        return bool(self._run("""update tickets set status='withdrawn', title='בקשת הזמנה שנמשכה'
                                 where call_id=? and kind='order' and status='open'""", (call_id,)).rowcount)

    def withdraw_cancel(self, call_id: str) -> None:
        self._run("""update tickets set status='withdrawn', title='בקשת ביטול שנמשכה',
                     details=trim(coalesce(details,'') || char(10) || ?, char(10))
                     where call_id=? and kind='cancel' and status='open'""",
                  ("לא לבצע! הלקוח ביקש באותה שיחה לעצור את הביטול.", call_id))

    def close_ticket(self, ticket_id: int, status: str = "done") -> None:
        self._run("update tickets set status=? where id=? and status!='withdrawn'", (status, ticket_id))

    def tickets(self, business: str | None = None) -> list[dict]:
        where, args = ("where business=?", (business,)) if business else ("", ())
        return self.rows(f"select * from tickets {where} order by id desc", args)

    # ---- לא להתקשר, פערי ידע

    def block(self, phone: str, reason: str, at: datetime) -> None:
        self._run("insert or replace into do_not_call values(?,?,?)", (phone, reason, at.isoformat(timespec="seconds")))

    def unblock(self, phone: str) -> None:
        self._run("delete from do_not_call where phone=?", (phone,))

    def blocked(self) -> list[dict]:
        return self.rows("select * from do_not_call order by at desc")

    def is_blocked(self, phone: str | None) -> bool:
        return bool(phone and self.rows("select 1 from do_not_call where phone=?", (phone,)))

    def add_gap(self, business: str, question: str, call_id: str, at: datetime, answered: str = "") -> None:
        """שאלה שאין לה תשובה במידע. ``answered`` כשהסוכן ענה בכל זאת, כדי שבעל העסק יוכל לבדוק.

        שאלה שכבר מחכה לתשובה לא נרשמת שוב, רק נספרת: מה ששואלים הרבה עולה לראש הרשימה.
        """
        same = lambda q: "".join(c for c in q if c.isalnum())
        if old := next((g for g in self.gaps(business) if same(g["question"]) == same(question)), None):
            self._run("update gaps set times=times+1, call_id=?, at=?, answered=coalesce(nullif(?,''),answered) where id=?",
                      (call_id, at.isoformat(timespec="seconds"), answered, old["id"]))
            return
        self._run("insert into gaps(business,question,call_id,at,answered) values(?,?,?,?,?)",
                  (business, question, call_id, at.isoformat(timespec="seconds"), answered))

    def gaps(self, business: str | None = None) -> list[dict]:
        where, args = ("and business=?", (business,)) if business else ("", ())
        return self.rows(f"select * from gaps where status='open' {where} order by times desc, at desc", args)

    def close_gap(self, gap_id: int) -> None:
        self._run("update gaps set status='done' where id=?", (gap_id,))

    # ---- מדדים ותחזוקה

    def stats(self, business: str | None = None, days: int = 30, now: datetime | None = None) -> dict:
        """המדדים של התקופה, ולצידם אלה של התקופה שלפניה."""
        end = (now or datetime.now()).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        start = end - timedelta(days=days)
        where, args = ("and business=?", (business,)) if business else ("", ())
        rows = self.rows(f"select outcome,seconds,started,state,wait,answer_wait from calls where started>=? and started<? {where} and ended is not null",
                         ((start - timedelta(days=days)).isoformat(), end.isoformat(), *args))
        current = [r for r in rows if r["started"] >= start.isoformat()]
        daily = {(start + timedelta(days=i)).date().isoformat(): [0, 0] for i in range(days)}
        outcomes: dict[str, int] = {}
        objections: dict[str, list[int]] = {}
        for r in current:
            won = r["outcome"] in GOOD
            day = daily[r["started"][:10]]
            day[0] += 1
            day[1] += won
            outcomes[r["outcome"] or "info"] = outcomes.get(r["outcome"] or "info", 0) + 1
            for k in (json.loads(r["state"] or "{}").get("objections") or {}):
                seen = objections.setdefault(k, [0, 0])
                seen[0] += 1
                seen[1] += won
        by_count = lambda d, n: dict(sorted(d.items(), key=lambda kv: -n(kv[1])))
        return _summary(current) | {"before": _summary([r for r in rows if r["started"] < start.isoformat()]),
                                    "daily": [[d, *v] for d, v in daily.items()], "outcomes": by_count(outcomes, int),
                                    "objections": by_count(objections, lambda v: v[0])}

    # ---- תור החיוגים

    def queue_call(self, business: str, phone: str, name: str, reason: str, due: datetime, ticket: int | None = None) -> int | None:
        """מוסיף חיוג לתור. מספר חסום או מספר שכבר ממתין לא נוסף, ואז חוזר None."""
        if self.is_blocked(phone) or self.rows("select 1 from outbox where business=? and phone=? and status in ('waiting','calling')", (business, phone)):
            return None
        return self._run("insert into outbox(business,phone,name,reason,due,ticket,created) values(?,?,?,?,?,?,?)",
                         (business, phone, name, reason, due.isoformat(timespec="minutes"), ticket, datetime.now().isoformat(timespec="seconds"))).lastrowid

    def due_calls(self, now: datetime) -> list[dict]:
        return self.rows("select * from outbox where status='waiting' and due<=? order by due", (now.isoformat(timespec="minutes"),))

    def due_callbacks(self, now: datetime) -> list[dict]:
        """לקוחות שביקשו שיחזרו אליהם והגיע הזמן, ועוד לא נכנסו לתור."""
        return self.rows("select * from tickets where kind='callback' and status='open' and phone is not null and due is not null and due<=? "
                         "and id not in (select ticket from outbox where ticket is not null)", (now.isoformat(timespec="minutes"),))

    def why_we_called(self, business: str, phone: str, now: datetime) -> str:
        """למה התקשרנו לאחרונה למספר הזה, אם התקשרנו."""
        r = self.rows("select reason from outbox where business=? and phone=? and tries>0 and created>=? order by id desc limit 1",
                      (business, phone, (now - timedelta(days=7)).isoformat(timespec="seconds")))
        return (r[0]["reason"] or "").strip() if r else ""

    def outbox(self, business: str | None = None) -> list[dict]:
        where, args = ("where business=?", (business,)) if business else ("", ())
        return self.rows(f"select * from outbox {where} order by id desc limit 300", args)

    def update_outbox(self, item: int, **fields: Any) -> None:
        cols = ", ".join(f"{k}=?" for k in fields)
        self._run(f"update outbox set {cols} where id=?", (*fields.values(), item))

    def purge(self, days: int, business: str | None = None, now: datetime | None = None) -> list[str]:
        """מוחק שיחות ישנות לפי מדיניות השמירה. מחזיר את קובצי ההקלטה שצריך למחוק מהדיסק."""
        before = ((now or datetime.now()) - timedelta(days=days)).isoformat(timespec="seconds")
        where, args = ("and business=?", (before, business)) if business else ("", (before,))
        old = self.rows(f"select id,recording from calls where started<? {where}", args)
        for r in old:
            self._run("delete from turns where call_id=?", (r["id"],))
            self._run("delete from calls where id=?", (r["id"],))
        return [r["recording"] for r in old if r["recording"]]
