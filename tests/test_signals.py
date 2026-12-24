import pytest

from sochen.brain.knowledge import stem
from sochen.brain.signals import detect, fixed

HAS = [
    ("תגידי, את רובוט?", "ask_bot"), ("אני מדבר עם בוט עכשיו?", "ask_bot"), ("זה הקלטה?", "ask_bot"),
    ("את בן אדם אמיתי או מחשב", "ask_bot"), ("את נשמעת כמו רובוט", "ask_bot"),
    ("אפשר לדבר עם נציג אנושי בבקשה", "want_human"), ("תעבירי אותי למנהל", "want_human"), ("תן לי בן אדם", "want_human"),
    ("תורידו אותי מהרשימה", "opt_out"), ("אל תתקשרו אליי יותר", "opt_out"), ("תפסיקו כבר להתקשר", "opt_out"),
    ("זה יקר לי", "obj:price"), ("אין לי תקציב לזה", "obj:price"), ("אפשר לקבל הנחה?", "discount"),
    ("אני צריכה לחשוב על זה", "obj:think"), ("אני אחזור אלייך", "obj:think"),
    ("אני צריך להתייעץ עם אשתי", "obj:consult"), ("אני כבר עובדת עם חברה אחרת", "obj:competitor"),
    ("אין לי זמן עכשיו", "obj:time"), ("אני בנהיגה", "obj:time"), ("תשלחי לי פרטים בווטסאפ", "obj:send_info"),
    ("איך אני יודע שזה לא עוקץ", "obj:trust"), ("יש התחייבות?", "obj:commitment"), ("אולי אחרי החגים", "obj:later"),
    ("לא מעוניינת תודה", "obj:not_interested"), ("אני לא צריך את זה", "obj:no_need"), ("אני לא צריכה את זה", "obj:no_need"), ("לא מאמין לכם", "obj:trust"), ("הצינור דולף", "problem"),
    ("אני רוצה לבטל את המנוי", "cancel"), ("אני רוצה להתנתק מכם", "cancel"),
    ("האינטרנט לא עובד", "problem"), ("המזגן לא מקרר", "problem"), ("אין לי אינטרנט", "problem"),
    ("איך נרשמים?", "buy"), ("יאללה, בואי נתקדם", "buy"), ("מתי אפשר להתחיל?", "buy"),
    ("כמה זה עולה?", "price_question"), ("מה המחיר", "price_question"),
    ("נמאס לי, פעם שלישית שאני מתקשר", "mood:angry"), ("הגעתם לתא הקולי של", "voicemail"),
    ("טוב תודה רבה ביי", "bye"), ("תודה, יום טוב", "bye"), ("חייבת אותי פעמיים", None), ("חייבתם אותי פעמיים", "billing"),
    ("מה אמרת?", "repeat"), ("רגע שנייה", "hold"), ("יש ריח של גז בבית", "emergency"), ("אני בת 15", "minor"),
    ("טעות במספר", "wrong_number"),
]
HAS_NOT = [
    ("אני רוצה לדעת כמה זה עולה", "buy"), ("אפשר לבטל בכל רגע?", "cancel"), ("לא מעוניין להירשם", "buy"),
    ("אני בן 45", "minor"), ("יש לכם נציג שמדבר רוסית?", "ask_bot"), ("זה לא יקר בכלל", None),
    ("ההנחה נשמעת טוב", "opt_out"), ("המזגן עושה רעש", "obj:time"), ("כן", "bye"), ("יום טוב לך, רציתי לשאול כמה עולה מנוי", "bye"),
]


@pytest.mark.parametrize("text,signal", [c for c in HAS if c[1]])
def test_detects(text, signal):
    assert signal in detect(text), detect(text)


@pytest.mark.parametrize("text,signal", [c for c in HAS_NOT if c[1]])
def test_does_not_detect(text, signal):
    assert signal not in detect(text), detect(text)


def test_not_expensive_is_not_an_objection():
    assert "obj:price" not in detect("זה לא יקר בכלל")


@pytest.mark.parametrize("text,expected", [("עדיין לא עובד", False), ("עכשיו זה עובד!", True), ("ניסיתי ולא עזר", False),
                                           ("כבר עשיתי את זה", False), ("איפה הכפתור הזה?", None)])
def test_fixed(text, expected):
    assert fixed(text) == expected


# ---- מילה אחת בכל הצורות שלה

@pytest.mark.parametrize("a,b", [("משלוח", "משלוחים"), ("מידה", "מידות"), ("הנחה", "הנחות"), ("משפחה", "משפחות"), ("שולחן", "שולחנות"), ("שן", "שיניים"), ("מנה", "מנות"),
                                 ("מכנסיים", "במכנסיים"), ("השנה", "לשנה"), ("רשת", "ברשת"), ("בית", "הבית"), ("כרטיסייה", "כרטיסיה"), ("תשלומים", "ובתשלומים")])
def test_the_same_word(a, b):
    assert stem(a) == stem(b)


@pytest.mark.parametrize("a,b", [("פעמיים", "פעמים"), ("שנתיים", "שנים"), ("אחרית", "אחריות"), ("לאחר", "אחר")])
def test_not_the_same_word(a, b):
    assert stem(a) != stem(b)
