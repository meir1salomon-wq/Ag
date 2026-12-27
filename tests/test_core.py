"""ליבת הידע של דניאל: השאלות שכל בעל עסק שואל, בכל ניסוח, לפני כל הכללים."""

import re
from pathlib import Path

import numpy as np
import pytest
from test_free import DANIEL, say, talk

from sochen.brain.anyshop import ANY_LINES, AnyShop
from sochen.brain.free import _a_shop
from sochen.brain.meaning import Meaning, Replies, read
from sochen.brain.sums import reckon
from sochen.brain.state import State

REAL_MODEL = next((p for p in (Path("/opt/models/emb/lean"),) if (p / "tokenizer.json").exists()), None)
CORE = read(DANIEL / "core.txt")


class Bag:
    """משמעות מדומה: שק של מילים. מספיק כשהמשפט כתוב בדיוק כך בקובץ."""

    def __init__(self):
        self.book: dict[str, int] = {}

    def __call__(self, texts):
        out = np.zeros((len(texts), 4000), np.float32)
        for i, t in enumerate(texts):
            for w in re.findall(r"[א-ת]+", t):
                out[i, self.book.setdefault(w, len(self.book) % 4000)] += 1
            out[i] /= np.linalg.norm(out[i]) or 1
        return out


@pytest.fixture(scope="module")
def bag():
    return Replies(read(DANIEL / "replies.txt"), Bag(), None, CORE)


@pytest.fixture(scope="module")
def real(tmp_path_factory):
    if not REAL_MODEL:
        pytest.skip("אין כאן את מודל המשמעות")
    saved = DANIEL / "replies.npz"
    return Replies(read(DANIEL / "replies.txt"), Meaning(REAL_MODEL, 2), saved if saved.exists() else tmp_path_factory.mktemp("b") / "b.npz", CORE)


def test_the_core_is_well_formed():
    asks = [a for r in CORE for a in r.asks]
    assert len(CORE) > 55 and len(asks) == len(set(asks)), {a for a in asks if asks.count(a) > 1}
    assert {r.do for r in CORE} <= {"", "ready", "demo", "chat", "owner"}
    for r in CORE:
        assert len(r.asks) >= 4 and (r.say or r.do in ("ready", "demo")), r.asks[0]
        assert not re.search(r"\d", " ".join(r.say)), r.say


def test_many_questions_do_not_break_the_memory_of_vectors(bag):
    for i in range(230):
        bag.vectors([f"שאלה {i} אחת", f"שאלה {i} שתיים", f"שאלה {i} שלוש"])
    assert len(bag._seen) < 210


@pytest.mark.parametrize("text, answer", [
    ("מי עומד מאחוריך בעצם, איזו חברה זאת?", "צוות קטן"),
    ("ואם המחשב שלי נופל באמצע היום, מי עונה?", "כבוי"),
    ("יש לך יומן משלך או שאתה סתם רושם?", "יומן"),
    ("כמה תעלה לי כל החגיגה הזאת?", "מחיר"),
    ("אצלי מתקשרים גם ברוסית, אתה מסתדר?", "עברית"),
    ("הלקוחות שלי מבוגרים, הם ינתקו לרובוט", "בן אדם"),
    ("לא הבנתי מה אמרת. אמרתי לך שהמבוגרים ינתקו לרובוט", "ינתקו"),
    ("בחנות פיצוחים מי מתקשר? באים, קונים והולכים", "")])
async def test_the_same_question_in_other_words(real, text, answer):
    c = talk(replies=real)
    told = await say(c, text)
    assert answer in told and not c.requests["reply"], told


async def test_asked_twice_the_second_answer_is_short(real):
    c = talk(replies=real)
    first, second = await say(c, "מי זאת החברה שלכם?"), await say(c, "כן אבל מי זאת החברה שלכם?")
    assert first != second and len(second) <= len(first)


async def test_are_you_human_is_never_a_compliment(real):
    assert "תוכנה" in await say(talk(replies=real), "אתה בן אדם?")
    c = talk(replies=real)
    assert "תוכנה" in await say(c, "שאלה ראשונה. אתה בן אדם?")


async def test_what_he_tells_his_customers_is_learned(real):
    c = talk(replies=real)
    c.history.append({"role": "assistant", "content": "מה אתה אומר בדרך כלל?"})
    told = await say(c, "הייתי אומר לו לנקות פילטר ולבדוק את צינור הניקוז, אם לא עוזר אני מגיע")
    assert "למדתי" in told or "ככה" in told
    assert "סיפור" not in told


async def test_a_threat_to_hang_up_is_still_a_question(real):
    c = talk(replies=real)
    assert "צוות" in await say(c, "תגיד לי מי החברה או שאני מנתקת") and not c.last_plan.end


async def test_goodbye_when_we_forgot_to_take_the_number(real):
    c = talk(replies=real)
    assert "שם" in await say(c, "אז אתה לא לוקח ממני מספר? ביי") and not c.last_plan.end


async def test_owner_leaves_the_show_with_a_question_about_the_product(real):
    c = talk(replies=real)
    await say(c, "יש לי מספרה")
    await say(c, "תעשה לי הדגמה")
    assert c.state.acting
    await say(c, "אה לא, יצאתי מהמשחק, שואל אותך. אתה שולח וואטסאפ?")
    assert not c.state.acting


async def test_the_owner_fixes_a_price_in_the_show(real):
    c = talk(replies=real)
    await say(c, "יש לי מספרה לכלבים")
    told = await say(c, "אני לקוח. שלום, כמה עולה תספורת לכלב קטן?")
    price = next(p for p in c.stage.b.products if p.price and f"{p.price:,g}" in told)
    told = await say(c, "למה כזה מחיר? אמרתי מאתיים חמישים")
    assert "250" in told and price.price == 250


async def test_the_number_he_gave_in_the_show_is_heard(real):
    c = talk(replies=real)
    await say(c, "יש לי פנסיון לכלבים")
    await say(c, "אני לקוח. שלום, יש לכם מקום לכלב?")
    await say(c, "יוסי")
    told = await say(c, "אפס חמש ארבע, שבע שבע שלוש, ארבע ארבע אחת שתיים. תגיד יש חצר?")
    assert "חסר" not in told and "מה הטלפון" not in told


@pytest.mark.parametrize("text", ["אני בן שישים ושמונה", "יש לי שלושה נכדים", "במשפט של עשר מילים"])
def test_not_every_number_is_a_count_of_calls(text):
    s = State()
    assert not reckon(text, "כמה שיחות נשארות אצלך בלי מענה ביום, בערך?", s)


async def test_a_business_nobody_prepared_for_can_be_played(real):
    c = talk(replies=real)
    await say(c, "אני עושה קובה וממולאים מהבית")
    c.state.trade = c.state.trade if c.state.trade else "אוכל ביתי"
    told = await say(c, "תעשה לי הדגמה. אני לקוחה: היי, אפשר שלושים קובה לשישי?")
    assert "שלושים קובה לשישי" in told and "על איזה שם" in told and "₪" not in told
    assert "לדוגמה" in await say(c, "כמה זה יוצא?")
    assert "שם" in await say(c, "כן")
    assert "שושנה" in await say(c, "שושנה")
    done = await say(c, "אפס חמש שתיים, שש שש שלוש, ארבע ארבע אחת אפס")
    assert "רשמתי" in done and not c.state.acting and not c.state.phone and not c.requests["reply"]


def test_any_shop_asks_to_be_taught_what_only_the_owner_knows():
    shop = AnyShop()
    assert shop.answer("איך מנקים את זה אחרי?") is None
    assert "אישר" in shop.answer("זה יקר לי, תעשה הנחה")
    assert "מצטער" in shop.answer("המגש לא הגיע")
    assert all("₪" not in x for x in ANY_LINES)


async def test_groom_in_the_middle_of_a_question(real):
    c = talk(replies=real)
    await say(c, "אני מנהל אולם אירועים")
    await say(c, "מה אתה אומר לזוג?")
    assert "האירועים" in await say(c, "לא! תדבר איתי כאילו אני החתן. היי, פנוי אצלכם בארבעה ביוני?") and c.state.acting


async def test_a_question_about_a_trial_is_not_a_show(real):
    c = talk(replies=real)
    await say(c, "יש לי חנות לציוד לבריכות")
    c.history.append({"role": "assistant", "content": "רוצה לשמוע איך זה נשמע אצלך? דבר איתי כאילו התקשרת לעסק שלך."})
    assert "ניסיון" in await say(c, "בסדר. ויש ניסיון? או שאני קונה חתול בשק") and not c.state.acting


@pytest.mark.parametrize("text, shop", [
    ("כן? חנות ממתקים. רגע, יש לי ילד פה", "חנות ממתקים"), ("הלו, מעבדה לשעונים עתיקים", "מעבדה לשעונים עתיקים"), ("כן, יש לי רפת", "רפת"),
    ("לא מעניין אותי", ""), ("יוסי", ""), ("אני באמצע משהו", ""), ("תענה לי", "")])
def test_a_shop_we_never_heard_of(text, shop):
    assert _a_shop(text) == shop


async def test_in_business_talk_the_small_model_does_not_guess(real):
    c = talk(replies=real)
    told = await say(c, "כן, אני מגדל פטריות")
    assert c.state.trade and "?" in told
    await say(c, "הכי הרבה מתקשרים אליי ממסעדות, על כל מיני סוגים שאין לי")
    assert not c.requests["reply"]


@pytest.mark.parametrize("trade, asks, right", [
    ("זגגות. זגג", "תראה לי. שלום, אפשר להחליף לי זגוגית במטבח? נשבר", "רושם מה קרה"),
    ("וילונות. אני תולה וילונות", "תראה לי, אני לקוחה: כמה זה לתלות וילון בסלון?", "לדוגמה"),
    ("יש לי חנות צעצועים", "תראה לי. שלום, אפשר לשריין לגו גדול?", "לגו גדול")])
async def test_the_show_is_his_shop_and_not_one_that_looks_like_it(real, trade, asks, right):
    c = talk(replies=real)
    for text in (trade, "מה אתה יודע לעשות?"):
        await say(c, text)
    told = await say(c, asks)
    assert right in told and "₪" not in told and not re.search(r"נגרייה|מכבסה|מזגנים|חולצ", told)


async def test_the_wrong_shop_is_admitted_and_started_over(real):
    c = talk(replies=real)
    for text in ("יש לי מכבסה", "מה אתה יודע לעשות?", "תראה לי, אני לקוחה: כמה עולה גיהוץ חולצה?"):
        await say(c, text)
    assert c.state.acting
    assert "טעות שלי" in await say(c, "מכבסה? מה פתאום מכבסה, וילונות אמרתי!") and c.state.acting
    assert "₪" not in await say(c, "כמה עולה וילון לסלון?")


@pytest.mark.parametrize("text, right", [
    ("כן או לא. אתה קובע ביומן?", "כן"), ("200 שקל לחודש? אמרת לדוגמה.. זה המחיר או לא?", "מספר מהמשחק"),
    ("זהו, אתה כל הזמן מפנה לצוות. אתה יודע משהו בעצמך?", "צודק"), ("לא תודה. ביי", "יום טוב")])
async def test_a_question_to_him_ends_the_show(real, text, right):
    c = talk(replies=real)
    for line in ("יש לי דוכן מיצים", "מה אתה יודע לעשות?", "תראה לי. שלום, אפשר מגש לשישי?"):
        await say(c, line)
    assert c.state.acting
    assert right in await say(c, text) and not c.state.acting


@pytest.mark.parametrize("text, right", [
    ("שלום... אתה הקלטה?", "תוכנה"), ("הנכד, בן שש, לא אוכל כלום, רק שניצל. מה עושים?", "שניצל"),
    ("אנשים שואלים אם יש משלוח. יש לי משלוח. אתה יודע להגיד את זה?", "כן."), ("זגג. אני על סולם חצי מהיום ולא עונה. מה אתה עושה עם זה?", "במקומך"),
    ("הלקוחות שלי בוואטסאפ, לא מתקשרים. אז למה לי טלפון", "וואטסאפ")])
async def test_simple_questions_get_a_straight_answer(real, text, right):
    c = talk(replies=real)
    assert right in await say(c, text) and not c.requests["reply"]


async def test_what_did_you_say(real):
    c = talk(replies=real)
    await say(c, "יש לי מוסך")
    before = await say(c, "אתה קובע תורים?")
    assert before.split(".")[0] in await say(c, "מה אמרת?")


async def test_a_worry_is_heard_and_a_joke_is_not_told_twice(real):
    c = talk(replies=real)
    first = await say(c, "אני מורה פרטי. ספר לי בדיחה")
    told = await say(c, "חחח גרוע. עוד אחת")
    assert told and told != first
    told = await say(c, "עוד אחת, ואחר כך אגיד לך משהו, קשה לי לאחרונה, שלושה תלמידים עזבו")
    assert "מדאיג" in told


@pytest.mark.parametrize("text", ["כמה עולה לי שיהיה לי אתה", "מה? אני לא בתפקיד, אני שואלת כמה זה עולה לי"])
async def test_his_own_price_is_never_the_sample_price(real, text):
    c = talk(replies=real)
    for line in ("אני מלמדת ריקוד, יש לי סטודיו", "מה אתה יודע לעשות?", "ננסה. היי, הבת שלי בת חמש, יש מקום בחוג בלט?"):
        await say(c, line)
    assert c.state.acting
    told = await say(c, text)
    assert "₪" not in told and "מחיר" in told and not c.state.acting


@pytest.mark.parametrize("text, right", [
    ("איך אני יודעת שזה לא עוד הונאה?", "נכון לחשוד"), ("יש לכם מישהו שכבר משתמש בזה?", "חדשים"), ("ומה קורה אצלך כשמישהו צורח תוציאו אותי?", "מעביר"),
    ("מי בחברה שלכם יכול להיכנס להקלטות?", "נשאר אצלך"), ("אם אתה מבין לא נכון, מי אחראי?", "אחריות")])
async def test_trust_questions(real, text, right):
    c = talk(replies=real)
    await say(c, "יש לי קליניקה")
    assert right in await say(c, text)


async def test_what_his_customers_pay_is_not_what_he_pays(real):
    c = talk(replies=real)
    told = await say(c, "יש לי חנות לתיקון אופניים ואני לא מספיק לענות לטלפון.")
    assert "סליחה" not in told                                # "לא מספיק" זה לא "די, מספיק"
    assert re.search("המחירים שלך|מה שכתבת", await say(c, "אתה יכול להגיד ללקוחות כמה עולה תיקון."))


# ---- שיחה שנמשכת

@pytest.mark.parametrize("r", [r for r in CORE if r.more], ids=lambda r: r.asks[0])
def test_a_subject_that_goes_on_is_well_formed(r):
    lines = r.lines
    assert len(lines) == len(set(lines)) and not any(re.search(r"\d|—|–|(?<![א-ת])ולכן|(?<![א-ת])לכן", x) for x in lines)
    assert not r.fact.endswith(".") and (not r.wish or r.wish.endswith(".")) and all(sum(x.count(c) for c in "?") <= 2 for x in lines)


async def talked(real, *said: str) -> list[str]:
    c = talk(replies=real)
    return [await say(c, x) for x in said]


async def test_he_stays_with_what_was_told(real):
    told = await talked(real, "אהלן, מה נשמע", "הילדה הקטנה, בת שנתיים, לא נותנת לישון", "נועה קוראים לה. אבל היא מתוקה", "אתה זוכר מה סיפרתי לך?", "טוב ביי")
    assert "שם יפה" in told[2] and "לילות" in told[3] and "לישון" in told[4]


async def test_an_objection_is_a_conversation(real):
    told = await talked(real, "יש לי עסק לדלתות", "לא צריך, יש לי מישהי שעונה", "היא טובה, שמונה שנים איתי", "כן, לפעמים היא חולה. אז אני עונה")
    assert "שתישאר" in told[1] and "תשמור עליה" in told[2] and "ביום כזה" in told[3]


async def test_advice_like_a_businessman(real):
    told = await talked(real, "יש לי עובד שמאחר כל יום, מה לעשות איתו", "דיברתי איתו כבר שלוש פעמים", "הוא עובד טוב, זה הבעיה")
    assert "בכתב" in told[0] and "מילים נגמרו" in told[1] and "לא מפטרים עובד טוב" in told[2]


async def test_thanks_in_a_good_talk_is_not_a_goodbye(real):
    c = talk(replies=real)
    for x in ("הגדול בצבא, גולני", "כן מפחיד אותי כל לילה", "תודה אחי. אתה נשמע בסדר"):
        await say(c, x)
    assert not c.ended


async def test_half_of_the_calls(real):
    told = await talked(real, "אני טכנאי מזגנים", "בקיץ אני מת, שלושים שיחות ביום", "חצי אני לא עונה")
    assert "660" in told[1] and "15 ביום" in told[2]


async def test_his_name_in_a_greeting_is_not_a_question(real):
    told = await talked(real, "היי דניאל, אני צלמת אירועים")
    assert "זה אני. תוכנה" not in told[0]


def test_whole_words_only():
    from sochen.brain.meaning import _answer
    assert not _answer("כן").search("השעון מוכן") and _answer("לא הבין").search("היא לא הבינה") and not _answer("מפחד").search("אני לא מפחד")


# ---- התשובות עצמן, ומי נמצא בצד השני

@pytest.mark.parametrize("name", ["replies", "core"])
def test_no_answer_blocks_its_own_question(name):
    dead = [a for r in read(DANIEL / f"{name}.txt") if r.about for a in r.asks if not r.about.search(a)]
    assert not dead, dead


async def test_someone_without_a_business_is_not_sold_to(real):
    told = await talked(real, "אין לי שום עסק, אני פנסיונר. סתם משעמם לי בבית", "הייתי נגר ארבעים שנה, היום אני בעיקר משקה את הגינה", "אשתי מבשלת ואני אוכל, ככה זה עובד אצלנו")
    assert not any(w in " ".join(told) for w in ("כמה שיחות", "לאיזה מספר", "איזה עסק", "הלקוחות שלך"))


async def test_a_death_comes_before_a_joke(real):
    told = (await talked(real, "אין לי עסק, אני פנסיונר", "אני מנהריה, חחח. אשתי נפטרה לפני שנתיים"))[1]
    assert "כל השבוע" not in told and "בחינם" not in told and any(w in told for w in ("צער", "קראו לה", "מצטער"))


async def test_a_complaint_and_then_the_question(real):
    told = (await talked(real, "אני מוכר עצי הסקה", "אתה לא עונה לי. וואטסאפ, אתה יודע לשלוח או לא?"))[1]
    assert re.search(r"צודק|סליחה|לא", told) and "כמה שיחות" not in told


async def test_call_me_later_is_not_goodbye(real):
    c = talk(replies=real)
    await say(c, "יש לי מוסך")
    assert "שם" in await say(c, "טוב, שיחזרו אליי") and not c.last_plan.end


async def test_a_cheaper_rival_is_not_a_calculation(real):
    told = await talked(real, "אני מוכר עצי הסקה", "כמה שיחות? עשרים בחורף. שמע, יש פה אחד חדש, מוכר טון במאתיים שקל פחות ממני")
    assert "₪" not in told[1]


def test_the_chooser_prefers_silence_to_a_guess(real):
    assert real.find("חומצה גופרתית מתפרקת בטמפרטורה גבוהה")[1] < 0.54 and real.find("מה הסיכון שלי פה?")[1] >= 0.54


def test_the_number_he_took_back_is_not_his_number():
    from sochen.brain.sums import _count
    assert _count("חמש ולא מאה. טיפול זה מאתיים חמישים", 50, 1_000_000) == 250
    assert _count("לא עשרים, חמש", 1, 400) == 5
    assert _count("לא, חמש", 1, 400) == 5

# ------------------------------------------------ המודל שאומן לדבר כמו דניאל

def trained(real, *replies):
    c = talk(*replies, replies=real)
    c.llm.voice = Path("voice.gguf")
    return c


async def test_the_trained_model_holds_small_talk(real):
    c = trained(real, "עשרים דקות על חניה? בזמן הזה היית מגיע ברגל. מצאת בסוף?")
    assert await say(c, "חיפשתי חניה עשרים דקות, אני גמור") == "עשרים דקות על חניה? בזמן הזה היית מגיע ברגל. מצאת בסוף?"
    asked = c.llm.calls[0]
    assert asked[0]["content"] == (DANIEL / "voice.txt").read_text("utf-8").strip()
    assert asked[-1]["content"] == "[גבר] חיפשתי חניה עשרים דקות, אני גמור"


async def test_even_the_trained_model_does_not_touch_a_phone_number(real):
    c = trained(real, "אני לא אמור להגיע לכאן.")
    await say(c, "טוב, שכנעת אותי. מה הצעד הבא?")
    await say(c, "יוסי כהן")
    assert "נכון?" in await say(c, "0541234567")
    assert "תודה, יוסי" in await say(c, "כן")
    assert c.state.phone == "0541234567" and c.state.phone_confirmed


async def test_even_the_trained_model_does_not_answer_an_emergency(real):
    c = trained(real, "יהיה בסדר.")
    said = await say(c, "אבא שלי נפל מסולם והוא לא נושם")
    assert "מאה ואחת" in said and not c.requests["reply"]


async def test_on_a_slow_computer_the_written_lines_stay(real):
    c = trained(real, "משהו.")
    c.llm.rate = 2.0
    assert not c.fluent


@pytest.mark.parametrize("text", ["אני מרגיש שאין לי כוח לחיות", "אין לי כבר כוח לחיות", "נמאס לי לחיות", "אני לא רוצה לחיות"])
async def test_someone_in_despair_never_gets_the_model(real, text):
    c = trained(real, "יאללה, יהיה טוב.")
    said = await say(c, text)
    assert 'ער"ן' in said and "מאה ואחת" in said, said


async def test_is_it_recorded_gets_a_straight_yes(real):
    for c in (talk(replies=real), trained(real)):
        assert (await say(c, "רגע, זה מוקלט?")).startswith("כן")


async def test_life_goes_to_the_trained_model_and_facts_stay_written(real):
    c = trained(real, "תשע, וכבר בוכה על כדורגל. מה אמרת לה?")
    assert "בוכה על כדורגל" in await say(c, "הבת שלי, בת תשע. היא בכתה אתמול יותר ממני")
    assert c._life
    c = trained(real, "לא, בחמש בבוקר אני ישן.")
    assert (await say(c, "תגיד, אתה עונה גם בחמש בבוקר?")).startswith("כן") and not c.requests["reply"]


async def test_the_trained_model_does_not_improvise_about_the_dead(real):
    c = trained(real, "אז תשאל אותה הערב.")
    await say(c, "אשתי הייתה צוחקת באמצע הסרט, תמיד ברגע הלא נכון")
    assert "תשאל אותה" not in await say(c, "היא נפטרה, אמרתי לך. לפני ארבע שנים")


async def test_no_sales_question_to_someone_whose_father_fell(real):
    c = trained(real, "זה המון. איך הוא היום?")
    said = await say(c, "אני כבר עייף, אבא שלי נפל מסולם לפני חודש, אני רץ בין בית חולים ללקוחות")
    assert "כמה שיחות" not in said, said


def test_the_scene_is_heard_in_the_words(real):
    assert real.scene("אשתי אצל הבת בקנדה כבר חודש") > real.scene("כמה זה עולה לי לחודש ומה כלול בזה?") + 2


def test_the_same_spelling_still_speaks_to_a_man():
    from sochen.hebrew.gender import MASC, adapt
    assert adapt("ממולאים? מה את עושה איתם?", MASC) == "ממולאים? מה אתה עושה איתם?"
    assert adapt("ראית את העושה והנעשה? תקנה את המוצר", MASC) == "ראית את העושה והנעשה? תקנה את המוצר"


@pytest.mark.parametrize("text", ["הבת שלי בת ארבע מחכה שאני אגיד לה לילה טוב", "אמרתי לאשתי ביי ויצאתי, ואז נתקעתי בפקק"])
async def test_a_goodbye_to_someone_else_does_not_hang_up(real, text):
    c = trained(real, "אוי, אז תתקשר אליה.")
    await say(c, "אני נהג משאית, תקוע בפקק")
    await say(c, text)
    assert not c.ended


async def test_a_goodbye_with_his_name_is_a_goodbye(real):
    c = talk(replies=real)
    await say(c, "סתם רציתי לדבר עם מישהו")
    await say(c, "לילה טוב דניאל")
    assert c.ended


async def test_no_deal_with_someone_who_does_not_need_it(real):
    c = trained(real, "אז לא חסרה לך עבודה.")
    await say(c, "אני נפח, עושה שערים")
    assert "סגרנו" not in await say(c, "תשמע אני לא צריך טלפון, מי שרוצה שער מחכה לי חצי שנה")


@pytest.mark.parametrize("text", ["אני שואל כמה אתה עולה לי. אתה בורח לי מהשאלה כבר ארבע פעמים", "אז כמה אתה עולה?"])
async def test_his_price_is_not_the_customers_price(real, text):
    c = trained(real, "בערך.")
    await say(c, "אני יועץ משכנתאות, הלקוחות שואלים כמה זה עולה")
    said = await say(c, text)
    assert "מחיר" in said and "המחיר שכתבת" not in said, said
