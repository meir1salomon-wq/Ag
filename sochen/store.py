"""אחסון מקומי ב-SQLite: שיחות, לידים, פגישות, פניות ורשימת "לא להתקשר". הכול נשאר על המחשב."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

_SCHEMA = """
create table if not exists calls(
  id text primary key, business text not null, direction text, channel text, phone text, started text not null, ended text,
  seconds real, mode text, stage text, outcome text, gender text, name text, summary text, state text, recording text,
  wait real);
create table if not exists turns(
  id integer primary key, call_id text not null, at real, role text, text text, meta text);
create table if not exists leads(
  id integer primary key, business text not null, phone text, name text, email text, status text, interest text, notes text,
  call_id text, created text, updated text);
create unique index if not exists leads_phone on leads(business, phone) where phone is not null;
create table if not exists bookings(
  id integer primary key, business text not null, slot text not null, what text, name text, phone text, call_id text,
  status text default 'scheduled', created text);
create table if not exists tickets(
  id integer primary key, business text not null, kind text, title text, details text, name text, phone text, call_id text,
  status text default 'open', created text, due text);
create table if not exists do_not_call(phone text primary key, reason text, at text);
create table if not exists gaps(
  id integer primary key, business text not null, question text, call_id text, status text default 'open', at text, answered text);
create index if not exists turns_call on turns(call_id);
create index if not exists calls_business on calls(business, started);
"""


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
            for _, name, kind, *_ in fresh.execute(f"pragma table_info({table})").fetchall():
                if name not in have:
                    self._db.execute(f"alter table {table} add column {name} {kind}")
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
        return self.rows(f"select * from calls {where} order by started desc limit ?", (*args, limit))

    def last_call_with(self, business: str, phone: str) -> dict | None:
        r = self.rows("select * from calls where business=? and phone=? and summary is not null order by started desc limit 1",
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
             phone: str | None = None) -> int:
        return self._run("insert into bookings(business,slot,what,name,phone,call_id,created) values(?,?,?,?,?,?,?)",
                         (business, slot, what, name, phone, call_id, at.isoformat(timespec="seconds"))).lastrowid

    def update_booking(self, booking_id: int, **fields: Any) -> None:
        cols = ", ".join(f"{k}=?" for k in fields)
        self._run(f"update bookings set {cols} where id=?", (*fields.values(), booking_id))

    def taken(self, business: str) -> list[str]:
        return [r["slot"] for r in self.rows("select slot from bookings where business=? and status='scheduled'", (business,))]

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

    def close_ticket(self, ticket_id: int, status: str = "done") -> None:
        self._run("update tickets set status=? where id=?", (status, ticket_id))

    def tickets(self, business: str | None = None) -> list[dict]:
        where, args = ("where business=?", (business,)) if business else ("", ())
        return self.rows(f"select * from tickets {where} order by id desc", args)

    # ---- לא להתקשר, פערי ידע

    def block(self, phone: str, reason: str, at: datetime) -> None:
        self._run("insert or replace into do_not_call values(?,?,?)", (phone, reason, at.isoformat(timespec="seconds")))

    def is_blocked(self, phone: str | None) -> bool:
        return bool(phone and self.rows("select 1 from do_not_call where phone=?", (phone,)))

    def add_gap(self, business: str, question: str, call_id: str, at: datetime, answered: str = "") -> None:
        """שאלה שאין לה תשובה במידע. ``answered`` כשהסוכן ענה בכל זאת, כדי שבעל העסק יוכל לבדוק."""
        self._run("insert into gaps(business,question,call_id,at,answered) values(?,?,?,?,?)",
                  (business, question, call_id, at.isoformat(timespec="seconds"), answered))

    def gaps(self, business: str | None = None) -> list[dict]:
        where, args = ("and business=?", (business,)) if business else ("", ())
        return self.rows(f"select * from gaps where status='open' {where} order by id desc", args)

    def close_gap(self, gap_id: int) -> None:
        self._run("update gaps set status='done' where id=?", (gap_id,))

    # ---- מדדים ותחזוקה

    def stats(self, business: str | None = None, days: int = 30, now: datetime | None = None) -> dict:
        since = ((now or datetime.now()) - timedelta(days=days)).isoformat(timespec="seconds")
        where, args = ("and business=?", (since, business)) if business else ("", (since,))
        rows = self.rows(f"select outcome,mode,seconds,started,state from calls where started>=? {where} and ended is not null", args)
        good = {"booked", "ordered", "lead", "solved", "retained"}
        by: dict[str, int] = {}
        objections: dict[str, int] = {}
        for r in rows:
            by[r["outcome"] or "other"] = by.get(r["outcome"] or "other", 0) + 1
            for k in (json.loads(r["state"] or "{}").get("objections") or {}):
                objections[k] = objections.get(k, 0) + 1
        return {"calls": len(rows), "success": sum(v for k, v in by.items() if k in good), "outcomes": by,
                "avg_seconds": round(sum(r["seconds"] or 0 for r in rows) / len(rows), 1) if rows else 0,
                "objections": dict(sorted(objections.items(), key=lambda kv: -kv[1]))}

    def purge(self, days: int, now: datetime | None = None) -> list[str]:
        """מוחק שיחות ישנות לפי מדיניות השמירה. מחזיר את קובצי ההקלטה שצריך למחוק מהדיסק."""
        before = ((now or datetime.now()) - timedelta(days=days)).isoformat(timespec="seconds")
        old = self.rows("select id,recording from calls where started<?", (before,))
        for r in old:
            self._run("delete from turns where call_id=?", (r["id"],))
            self._run("delete from calls where id=?", (r["id"],))
        return [r["recording"] for r in old if r["recording"]]
