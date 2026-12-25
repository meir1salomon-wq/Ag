"""לא שואלים לקוח את מה שהוא כבר סיפר, גם כשזה רק חצי מהשאלה."""

import pytest
from conftest import NOW, Call
from kinds_kit import filled

from sochen.brain.discovery import parts, still_open
from sochen.hebrew.parse import find_when

# (סוג העסק, מה הלקוח כבר אמר, מה נשאר לשאול מתוך שתי השאלות של העסק)
OPEN = [
    ("home", "שלום, יש לי נזילה מתחת לכיור", "ומתי זה התחיל?", "ובאיזו עיר זה?"),
    ("home", "המזגן לא מקרר כבר שבוע", "", "ובאיזו עיר זה?"),
    ("home", "יש לי סתימה באמבטיה, זה דחוף. ברמת גן", "ומתי זה התחיל?", ""),
    ("home", "היי, אני צריך טכנאי", "מה קרה, ומתי זה התחיל?", "ובאיזו עיר זה?"),
    ("home", "כמה עולה ביקור של טכנאי?", "מה קרה, ומתי זה התחיל?", "ובאיזו עיר זה?"),
    ("shop", "אני מחפשת אוזניות לריצה", "", "ומה הכי חשוב לך בזה?"),
    ("shop", "אני מחפשת אוזניות", "זה בשביל עצמך, או מתנה?", "ומה הכי חשוב לך בזה?"),
    ("cleaning", "דירת 4 חדרים במודיעין", "", ""),
    ("cleaning", "סיימנו שיפוץ וצריך ניקיון יסודי", "", "ומה הגודל בערך, ובאיזו עיר?"),
    ("moving", "מתל אביב לחיפה, 3 חדרים", "ומתי זה?", "ויש מעלית?"),
    ("moving", "אני עובר דירה בתחילת החודש, קומה 4 בלי מעלית", "מאיפה לאן?", "וכמה חדרים?"),
    ("courses", "היי, אני רוצה ללמוד משהו חדש", "איזה קורס מעניין אותך, ובשביל מה?", "ויש לך כבר ניסיון בתחום, או שמתחילים מאפס?"),
    ("courses", "אני רוצה ללמוד עיצוב גרפי, אין לי שום ניסיון", "וזה לעבודה, או בשביל עצמך?", ""),
    ("realestate", "אני רוצה למכור את הדירה שלי", "", "באיזה אזור, ומה התקציב בערך?"),
    ("realestate", "אני מתעניין בדירה שפרסמתם", "זה לקנייה, למכירה או לשכירות?", "באיזה אזור, ומה התקציב בערך?"),
    ("realestate", "מחפש לקנות בגבעתיים, עד שני מיליון", "", ""),
    ("garage", "יש לי נורת מנוע דולקת, קיה ספורטאז' 2018", "", ""),
    ("garage", "יש לי מאזדה 3 ואני צריך טסט", "ומאיזו שנה?", ""),
    ("vet", "היי, הכלבה שלי לא אוכלת מאתמול", "", ""),
    ("vet", "יש לי חתול", "", "ומה קורה איתו?"),
    ("events", "היי, אנחנו מתחתנים ומחפשים מקום", "ומתי זה?", "וכמה אורחים בערך?"),
    ("events", "בר מצווה ביוני, 250 אורחים", "", ""),
    ("lodging", "יש לכם פנוי לסוף שבוע הבא? אנחנו זוג", "ולכמה לילות?", ""),
    ("insurance", "אני רוצה הצעת מחיר לביטוח רכב, נגמר לי בסוף החודש", "", ""),
    ("software", "יש לי מספרה, אנחנו שלושה", "", "ואיך זה מתנהל אצלכם היום?"),
    ("office", "שלום, אני צריך עורך דין לגירושין", "", "ויש תאריך שלחוץ לך עד אליו?"),
    ("office", "שלום, אני צריך להתייעץ עם עורך דין", "במה מדובר, בקצרה?", "ויש תאריך שלחוץ לך עד אליו?"),
    ("hair", "אני רוצה לצבוע שורשים, אף פעם לא הייתי אצלכם", "", ""),
    ("dental", "יש לי כאב שיניים נוראי", "", "ומתי הייתה הבדיקה האחרונה?"),
    ("clinic", "כואב לי הגב כבר שבועיים", "", ""),
    ("clinic", "היי, רציתי לשאול כמה עולה טיפול", "מה מביא אותך אלינו?", "וכמה זמן זה כבר ככה?"),
    ("internet", "אנחנו שניים, והקליטה בחדר שינה חלשה", "", ""),
    ("bakery", "אני צריכה עוגה לשישי, ל-15 אנשים", "", ""),
]


@pytest.mark.parametrize("kind, said, first, second", OPEN)
def test_what_is_left_to_ask(kind, said, first, second):
    b = filled(kind)
    d = Call(b).c.director
    d.said.append(said)
    d._learn(said, d._detect(said))
    assert [d._open(q) for q in b.discovery[:2]] == [first, second]


def test_a_question_is_split_and_put_back():
    assert parts("ומאיפה לאן, ומתי?") == ["מאיפה לאן", "מתי"]
    assert parts("מה מביא אותך אלינו?") == ["מה מביא אותך אלינו"]
    assert still_open("באיזו עיר זה, ומתי?", ["בחיפה"], NOW) == "ומתי זה?"


def test_the_part_left_unanswered_joins_the_next_question():
    c = Call(filled("moving"))
    assert "מאיפה לאן, ומתי?" in c.say("שלום, כמה עולה הובלה?")
    assert c.say("מתל אביב לחיפה, 3 חדרים").endswith("ומתי זה, ויש מעלית?")
    assert not c.llm.calls


@pytest.mark.parametrize("kind, said, never", [
    ("home", "שלום, יש לי נזילה מתחת לכיור", "מה קרה"), ("cleaning", "אני צריכה ניקיון לדירת 4 חדרים במודיעין", "לבית"), ("garage", "יש לי נורת מנוע דולקת בקיה ספורטאז' 2018", "איזה רכב"),
    ("realestate", "אני רוצה למכור את הדירה שלי", "למכירה"), ("software", "יש לי מספרה, אנחנו שלושה, מחפשים תוכנה", "מה העסק")])
def test_it_is_never_asked_again(kind, said, never):
    c = Call(filled(kind))
    assert never not in c.say(said)
    assert never not in c.say("אוקיי")


@pytest.mark.parametrize("text", ["זה ככה מאתמול בערב", "לפני יומיים", "היום אנחנו עובדים עם יומן נייר", "ארוחת בוקר כלולה?", "בפעם שעברה באתי"])
def test_the_past_is_not_an_appointment(text):
    assert not find_when(text, NOW)


@pytest.mark.parametrize("text", ["אפשר מחר בבוקר?", "לארוחת ערב מחר", "ביום שני בערב"])
def test_and_the_future_is(text):
    assert find_when(text, NOW)


# ---- כשמבקשים שם או טלפון, ומקבלים משהו אחר

@pytest.mark.parametrize("said", ["דור לוי", "שמחה כהן", "בן ארי", "שני כהן", "שני", "אדם", "מעין שלו", "ליעד אוחיון", "עוז שדה", "אגם"])
def test_a_name_that_is_also_a_word(said):
    c = Call(filled("home"))
    c.talk("היי, אני רוצה להשאיר פרטים")
    c.say(said)
    assert c.s.name == said


@pytest.mark.parametrize("said", ["ברמת גן", "אנחנו זוג", "שני לילות", "בן חודשיים וחצי", "קומה רביעית", "כלב לברדור", "נזילה מתחת לכיור", "הכי מוקדם"])
def test_a_fact_is_not_a_name(said):
    c = Call(filled("home"))
    c.talk("היי, אני רוצה להשאיר פרטים")
    reply = c.say(said)
    assert c.s.name is None and c.s.waiting == "name" and reply.endswith("?")
    c.talk("דנה לוי", "0541234567", "כן")
    c.finish()
    lead, = c.store.leads()
    assert said in str(dict(lead))
