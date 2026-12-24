import pytest


@pytest.mark.parametrize("message", [
    "אני לא רוצה לבטל את המנוי החלטתי להישאר",
    "לא רוצה להתנתק החלטתי להישאר",
])
def test_stay(studio, message):
    c = studio()
    answer = c.say(message)
    assert not any(t["kind"] == "cancel" for t in c.store.tickets("studio-liba")), (answer, len(c.llm.calls))
    assert not c.s.did("cancel") and c.s.outcome != "cancelled"


@pytest.mark.parametrize("message,expected", [
    ("אני לא מצליח לנשום", True),
    ("אני אחרי שיעור ועכשיו אני לא מצליח לנשום", True),
    ("הוא נחנק", True),
    ("הבן שלי נחנק", True),
    ("אני נחנק", True),
    ("אין לי כאבים בחזה", False),
    ("אני לא נחנק", False),
    ("הבן שלי לא נושם אחרי השיעור", True),
])
def test_emergency(studio, message, expected):
    c = studio()
    answer = c.say(message)
    assert bool(c.s.did("emergency")) == expected, answer


@pytest.mark.parametrize("text", ["אני עם הכלב שלי ואבא שלי לא נושם", "אין לי כאבים בחזה אבל אני לא נושם",
                                  "קשה לי לנשום עכשיו אחרי האימון", "פעם היו לי כאבים בחזה ועכשיו היא נחנקת"])
def test_current_emergency(studio, text):
    c = studio()
    c.say(text)
    assert c.s.did("emergency") and not c.llm.calls


def test_cancel_then_retract(studio):
    c = studio()
    c.talk("אני רוצה לבטל את המנוי", "פשוט תבטלי לי")
    assert c.s.did("cancel")
    c.say("אני לא רוצה לבטל החלטתי להישאר")
    assert c.s.did("cancel_held") and not c.s.did("cancel")
    assert c.store.tickets()[0]["status"] == "withdrawn"
    assert not c.c.rewind() and not c.s.did("cancel")
    c.store.close_ticket(c.store.tickets()[0]["id"], "open")
    assert c.store.tickets()[0]["status"] == "withdrawn"


def test_danger_precedes_small_talk(studio):
    c = studio()
    c.say("ילדתי לפני חודש, ועכשיו התינוק שלי נחנק אחרי השיעור")
    assert c.s.did("emergency") and not c.plan.lead and not c.llm.calls
