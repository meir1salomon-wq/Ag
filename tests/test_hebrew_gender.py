import pytest

from sochen.hebrew.gender import adapt, detect


@pytest.mark.parametrize("text,expected", [
    ("אני מחפשת סטודיו לפילאטיס", "f"),
    ("אני ממש לא מעוניינת תודה", "f"),
    ("לא מעוניינת", "f"),
    ("אני צריך לחשוב על זה", "m"),
    ("צריכה להתייעץ עם בעלי", "f"),
    ("אני גבר, למה את מדברת אליי ככה", "m"),
    ("כמה זה עולה?", None),
    ("אני רוצה לדעת מחיר", None),
    ("אשתי מעוניינת במנוי", None),
    ("הבת שלי צריכה שיעור", None),
    ("זה בטוח?", None),
    ("אני אמא לשלושה ילדים", "f"),
])
def test_detect(text, expected):
    assert detect(text) == expected


@pytest.mark.parametrize("text,gender,expected", [
    ("אם אתה מעוניין, תוכל להגיע מחר", "f", "אם את מעוניינת, תוכלי להגיע מחר"),
    ("את מוזמנת, תרצי לשמוע?", "m", "אתה מוזמן, תרצה לשמוע?"),
    ("את צריכה לבוא לראות את המקום", "m", "אתה צריך לבוא לראות את המקום"),
    ("תוכל לראות את הספר", "f", "תוכלי לראות את הספר"),
    ("המקום פתוח בערב", "f", "המקום פתוח בערב"),
    ("אתה לא חייב להחליט", "f", "את לא חייבת להחליט"),
    ("אם אתה רוצה", None, "אם אתה רוצה"),
])
def test_adapt(text, gender, expected):
    assert adapt(text, gender) == expected


def test_a_word_that_loses_its_ending_gets_a_final_letter():
    from sochen.brain.business import fill
    from sochen.hebrew.numbers import FEM, MASC
    assert fill("ואני רק צריכ<|ה> מספר", MASC) == "ואני רק צריך מספר" and fill("ואני רק צריך<|ה> מספר", FEM) == "ואני רק צריכה מספר"
    assert fill("{תמשיכ|תמשיכי|תמשיכו}, ויש לי טיפ", MASC, MASC).startswith("תמשיכ,") and fill("מוכנ{|ה|ים}", MASC, MASC) == "מוכן"
