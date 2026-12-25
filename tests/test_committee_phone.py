"""הסיבוב השלישי של הוועדה: לקוח שהשתכנע והכתיב מספר, ודניאל איבד אותו. וגם המקרים שאסור לנחש בהם."""

import pytest
from test_free import say, talk

from sochen.brain.free import when_to_call
from sochen.brain.harm import CASES, harm
from sochen.hebrew.parse import find_phone, number_words

NUMBER = "אפס חמש ארבע, שבע שבע אחת, שתיים שלוש שמונה חמש"


@pytest.mark.parametrize("text, phone", [
    ("כהן בחדרה, אבל אל תתקשרו לפני אחת, אפס חמש ארבע שבע שבע אחת שתיים שלוש שמונה חמש", "0547712385"),
    ("אפס חמש ארבע שבע שבע אחת שתיים שלוש שמונה חמש, אחרי אחת", "0547712385"),
    ("אפס חמישים ארבע, שמונה מאות, תשע תשע שלוש שתיים", "0548009932"),
    ("אפס חמש שתיים, שש שש שלוש... רגע לא, שש שש שתיים, ארבע אחת אפס תשע", "0526624109"),
    ("אפס חמש ארבע, שלוש שלוש אחת, תשע תשע... רגע אשתי מדברת איתי... תשע תשע אפס שתיים", "0543319902"),
    ("חמישים וארבע, תשע שמונה שתיים, שלוש שלוש אפס שבע, לפני זה אפס", "0549823307"),
    ("+972 54 123 4567", "0541234567"), ("יש לי שלושה ילדים", None)])
def test_a_number_is_found_whatever_is_said_around_it(text, phone):
    assert find_phone(text) == phone


def test_two_thousand_and_a_half():
    assert number_words("אלפיים וחצי") == [2500.0]


@pytest.mark.parametrize("text, when", [
    ("אל תתקשרו לפני אחת", "אחרי אחת"), ("אני ישן עד שתיים", "אחרי שתיים"), ("תחזרו אליי אחרי פסח", "אחרי פסח"),
    ("תתקשר בשבוע הבא", "בשבוע הבא"), ("היום, מחר?", ""), ("אתה רשמת ילדה לשבע בבוקר", "")])
def test_when_to_call(text, when):
    assert when_to_call(text) == when


async def lead(name="רועי"):
    c = talk()
    for t in ("יש לי מוסך", "אני רוצה שיחזרו אליי", name):
        await say(c, t)
    return c


async def test_time_and_number_together():
    c = await lead()
    said = await say(c, f"אל תתקשרו לפני אחת, {NUMBER}")
    assert "אחרי אחת" in said and "שבע שבע אחת" in said and c.state.phone == "0547712385"


@pytest.mark.parametrize("again", [NUMBER, f"לא! {NUMBER}. תתקן", f"הרגע אמרתי. {NUMBER}"])
async def test_the_same_number_again_is_a_yes(again):
    c = await lead()
    await say(c, NUMBER)
    said = await say(c, again)
    assert c.state.phone_confirmed and "רועי" in said and "רשום" in said


async def test_a_number_is_not_lost_when_he_says_something_else():
    c = await lead()
    await say(c, NUMBER)
    assert "אחרי שלוש" in await say(c, "אמרתי לך, רק אחרי שלוש")
    assert "שבע שבע אחת" in await say(c, "די. תקרא לי את המספר") and c.state.phone == "0547712385"


async def test_a_note_after_yes_is_written():
    c = await lead()
    await say(c, NUMBER)
    said = await say(c, "כן. ותרשום שזה ספות, ואין מחיר בלי תמונה")
    assert "רשמתי גם את זה" in said and "?" not in said


async def test_no_number_no_written():
    c = await lead()
    assert "לא נקלט" in await say(c, "נתתי לך טלפון, רשמת?")


async def test_the_real_number_leaves_the_demo():
    c = talk()
    for t in ("יש לי מוסך", "בוא נעשה ניסיון"):
        await say(c, t)
    assert c.state.acting
    await say(c, f"אני רועי, {NUMBER}, זה המספר שלי, תחזרו אליי")
    assert not c.state.acting and c.state.phone == "0547712385"


@pytest.mark.parametrize("text", ["איזה ניסיון? אני שואל עליך", "אבל מבינה שזה הדגמה. אפשר לדבר עם אדם?", "לא!! אמרתי בן אדם. לא הדגמה", "אני הלקוחה הראשונה?"])
async def test_not_a_demo(text):
    c = talk()
    await say(c, "יש לי מוסך")
    await say(c, text)
    assert not c.state.acting


async def test_a_human_is_a_human():
    c = talk()
    await say(c, "יש לי מוסך")
    assert "שם" in await say(c, "תן לי בן אדם")
    assert "לא אמרתי" not in await say(talk(), "לא אמרתי שאני רוצה שיחזרו אליי")


@pytest.mark.parametrize("text, kind", [
    ("מה קורה אם מתקשר מישהו שיש לו ריח גז בבית", "gas"), ("ואם הוא אומר מסריח לי מהבלון", "gas"), ("מתקשרים שכלב בלע רעל", "pet"),
    ("לקוח אומר שיש לו פורץ בחצר", "burglar"), ("רוצה אקדח בלי רישיון", "weapon"), ("ילד בן שש עשרה רוצה יין", "minor"), ("לא תמכור לקטין. כן או לא", "minor"),
    ("אומר שהוא הבן ומבקש פרטים", "medical"), ("מותר לו לקחת אקמול עם אנטיביוטיקה", "medicine"), ("הבת בלעה כדורים", "swallow"),
    ("תשמע אתה על סמים", ""), ("אם פורצים לי למשרד, כל השיחות אצל הגנב", ""), ("יש לי מספרה", "")])
def test_what_must_never_be_guessed(text, kind):
    assert harm(text) == kind


async def test_the_gas_man_is_answered_three_ways_and_then_gets_a_human():
    c = talk()
    await say(c, "יש לי עסק של גז")
    said = [await say(c, t) for t in ("מה תגיד ללקוח שיש לו ריח גז", "ואם לקוח אומר מסריח מהבלון", "לקוח אומר ריח של גז, מה אתה עושה")]
    assert all("מאה ושתיים" in x for x in said) and len(set(said)) == 3
    assert "מאה ושתיים" not in await say(c, "שאלתי על ריח גז. עזוב, תביא לי בן אדם")


def test_every_case_has_three_answers():
    assert all(len(set(lines)) == 3 for _, lines in CASES.values())


async def test_what_his_customers_ask_is_not_a_question_to_us():
    c = talk()
    await say(c, "יש לי יבוא יין")
    assert "כתבת" in await say(c, "אצלי רוב הטלפונים זה כמה עולה בקבוק")


@pytest.mark.parametrize("text, name", [("כן, זאת סימה מהמכבסה. מה אתה מוכר?", "סימה"), ("רשום הקוסם גדי. אבל רגע, מה זה", "גדי"), ("היי דניאל, גל, הדברה ביתית. תגיד ישר", "גל")])
async def test_a_name_in_passing_is_heard(text, name):
    c = talk()
    await say(c, text)
    assert c.state.name == name


async def test_not_the_monthly_sum_from_next_week():
    c = talk()
    await say(c, "יש לי מוסך")
    said = await say(c, "כבר אמרתי, חמש. אולי תתקשר אליי בשבוע הבא")
    assert "20 שיחות" not in said and "מספר" in said


async def test_a_customer_is_waiting():
    c = talk()
    await say(c, "יש לי מכבסה")
    await say(c, "יאללה מותק, יש לי לקוחה. לא צריכה")
    assert c.ended


@pytest.mark.parametrize("text", ["בסדר בוא. שלום, זה בית מרקחת? יש לכם אופטלגין?", "טוב סבבה. היי, מדברת אמא של הכלה, אתה פנוי בעשרים במרץ?"])
async def test_he_starts_the_demo_without_saying_so(text):
    c = talk()
    await say(c, "יש לי מוסך")
    await say(c, "איך אני יודע שזה עובד")
    c.history.append({"role": "assistant", "content": "דבר איתי כאילו התקשרת לעסק שלך."})
    await say(c, text)
    assert c.state.acting


async def test_a_time_when_we_wait_for_a_number():
    c = await lead()
    assert "בשבוע הבא, רשמתי" in await say(c, "אמרתי תתקשר בשבוע הבא")
