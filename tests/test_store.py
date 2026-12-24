"""מסד הנתונים: תור חיוגים, מדדים, מחיקה לפי מדיניות, ושדרוג של קובץ ישן."""

import sqlite3
from datetime import datetime, timedelta

import pytest

from sochen.store import Store

NOW = datetime(2026, 12, 23, 11, 20)


@pytest.fixture
def store():
    return Store()


def call(store, cid, days=0, outcome="lead", business="a", seconds=60, wait=0.8, state="{}", phone="0501234567", recording=None):
    at = NOW - timedelta(days=days)
    store.start_call(cid, business, "inbound", "phone", phone, at)
    store.update_call(cid, ended=at.isoformat(), outcome=outcome, seconds=seconds, wait=wait, state=state, recording=recording, summary="סיכום")


# ---- תור החיוגים

def test_queue_skips_duplicates_and_blocked(store):
    assert store.queue_call("a", "0501234567", "דנה", "", NOW)
    assert store.queue_call("a", "0501234567", "דנה", "", NOW) is None              # כבר ממתין
    assert store.queue_call("b", "0501234567", "דנה", "", NOW)                      # עסק אחר, חיוג אחר
    store.block("0529999999", "ביקש", NOW)
    assert store.queue_call("a", "0529999999", "", "", NOW) is None
    store.unblock("0529999999")
    assert store.queue_call("a", "0529999999", "", "", NOW)


def test_queue_waits_for_its_time(store):
    store.queue_call("a", "0501234567", "", "", NOW + timedelta(hours=2))
    assert not store.due_calls(NOW)
    assert len(store.due_calls(NOW + timedelta(hours=2))) == 1


def test_a_number_that_was_called_can_be_queued_again(store):
    n = store.queue_call("a", "0501234567", "", "", NOW)
    store.update_outbox(n, status="done")
    assert store.queue_call("a", "0501234567", "", "", NOW)


def test_callbacks_enter_the_queue_once(store):
    t = store.open_ticket("a", "callback", "לחזור", "", "c1", NOW, "דנה", "0501234567", NOW + timedelta(hours=1))
    store.open_ticket("a", "callback", "בלי מועד", "", "c2", NOW, "רון", "0521111111")
    assert not store.due_callbacks(NOW)
    later = NOW + timedelta(hours=1)
    assert [x["id"] for x in store.due_callbacks(later)] == [t]
    store.queue_call("a", "0501234567", "דנה", "ביקשת שנחזור אליך.", later, ticket=t)
    assert not store.due_callbacks(later)


# ---- מדדים

def test_stats_counts_talks_goals_and_objections(store):
    call(store, "1", 0, "booked", seconds=120, wait=0.5, state='{"objections": {"price": 1}}')
    call(store, "2", 1, "info", seconds=60, wait=0.9, state='{"objections": {"price": 2, "think": 1}}')
    call(store, "3", 1, "no_answer", seconds=30, wait=None)
    call(store, "4", 9, "lead")                                                      # התקופה הקודמת
    call(store, "5", 0, "lead", business="b")
    s = store.stats("a", 7, NOW)
    assert (s["calls"], s["talks"], s["won"], s["seconds"]) == (3, 2, 1, 180)
    assert s["before"]["calls"] == 1 and s["objections"]["price"] == [2, 1] and s["objections"]["think"] == [1, 0]
    assert len(s["daily"]) == 7 and s["daily"][-1] == ["2026-12-23", 1, 1] and s["daily"][-2] == ["2026-12-22", 2, 0]
    assert store.stats(None, 7, NOW)["calls"] == 4


def test_stats_of_an_empty_store(store):
    s = store.stats(None, 30, NOW)
    assert s["calls"] == 0 and s["wait"] is None and len(s["daily"]) == 30


# ---- שמירה ומחיקה

def test_purge_by_business(store):
    call(store, "old", 40, recording="/x/old.webm")
    call(store, "new", 5, recording="/x/new.webm")
    call(store, "other", 40, business="b", recording="/x/other.webm")
    store.add_turn("old", 1, "customer", "שלום")
    assert store.purge(30, "a", NOW) == ["/x/old.webm"]
    assert not store.call("old") and store.call("new") and store.call("other")
    assert not store.rows("select * from turns where call_id='old'")


def test_same_question_is_counted_once(store):
    for q in ("יש לכם חניה?", "יש לכם חניה", "מה עם מזגן?", "יש לכם חניה?"):
        store.add_gap("a", q, "c", NOW, "כן, נראה לי" if q.endswith("חניה") else "")
    top = store.gaps("a")[0]
    assert top["question"] == "יש לכם חניה?" and top["times"] == 3 and top["answered"] == "כן, נראה לי" and len(store.gaps("a")) == 2
    store.close_gap(top["id"])
    store.add_gap("a", "יש לכם חניה?", "c", NOW)
    assert len(store.gaps("a")) == 2                                                 # שאלה שטופלה ונשאלה שוב היא חדשה


def test_recovery_after_a_crash(store):
    store.start_call("c1", "a", "inbound", "phone", "0501234567", NOW)
    store.add_turn("c1", 12.5, "customer", "שלום")
    n = store.queue_call("a", "0501234567", "", "", NOW)
    store.update_outbox(n, status="calling")
    store.recover()
    c = store.call("c1")
    assert c["outcome"] == "interrupted" and c["seconds"] == 12.5 and c["ended"]
    assert store.due_calls(NOW)[0]["id"] == n


def test_old_database_gets_the_new_columns(tmp_path):
    f = tmp_path / "old.db"
    db = sqlite3.connect(f)
    db.execute("create table calls(id text primary key, business text not null, started text not null)")
    db.execute("create table gaps(id integer primary key, business text not null, question text, call_id text, status text default 'open', at text)")
    db.execute("insert into calls values('x','a','2026-01-01T10:00:00')")
    db.execute("insert into gaps(business,question,call_id,at) values('a','יש חניה?','x','2026-01-01')")
    db.commit()
    db.close()
    s = Store(f)
    assert s.call("x")["wave"] is None
    assert s.call("x")["answer_wait"] is None
    s.add_gap("a", "יש חניה?", "y", NOW)
    assert s.gaps("a")[0]["times"] == 2
    s.close()


def test_one_lead_per_phone_keeps_known_details(store):
    store.save_lead("a", "c1", NOW, phone="0501234567", name="דנה", status="חדש", interest="פילאטיס")
    store.save_lead("a", "c2", NOW, phone="0501234567", status="נקבעה פגישה")
    (lead,) = store.leads("a")
    assert lead["name"] == "דנה" and lead["status"] == "נקבעה פגישה" and lead["interest"] == "פילאטיס"


def test_stats_separate_first_sound_from_answer(store):
    for i in range(3):
        call(store, str(i), wait=0.6)
    store.update_call("0", answer_wait=1.0)
    store.update_call("1", answer_wait=2.0)
    stats = store.stats("a", 7, NOW)
    assert stats["wait"] == 0.6 and stats["answer_wait"] == 1.5
    assert store.call("2")["answer_wait"] is None
