"""מצב קל: מחשב בלי כרטיס מסך ובלי מודל שפה. מה שאין לו מודל שיפתור, הקוד צריך לפתור."""

import random

import numpy as np
import pytest

from sochen.brain import sense, signals
from sochen.brain.listen import mender
from sochen.brain.playbook import LINES
from sochen.brain.rehearse import rehearsed
from sochen.hebrew.mend import distance
from sochen.tts import Mouth, Phrase

from conftest import NOW, Call, says


@pytest.fixture
def light(businesses):
    def make(name="studio-liba", **k):
        c = Call(businesses[name], **k)
        c.c.llm = None
        return c
    return make


# ---- תיקון שמיעה

@pytest.mark.parametrize(("heard", "meant"), [
    ("כמה עולה שיעור ניסיום?", "כמה עולה שיעור ניסיון?"), ("אפשר לקבועתור למחר?", "אפשר לקבוע תור למחר?"), ("אני רוצה לבתל את המנוי", "אני רוצה לבטל את המנוי"),
])
def test_a_misheard_word_is_understood(businesses, heard, meant):
    assert mender(businesses["studio-liba"]).choose(heard) == meant


@pytest.mark.parametrize("text", [
    "אני שוקלת להתחיל להתאמן", "הגב שלי פשוט הרוס", "קוראים לי אביגיל בן דרור", "נולדתי ב-1984", "כמה עולה שיעור ניסיון?", "לא, תודה", "יש לכם חניה?",
])
def test_what_was_heard_well_stays(businesses, text):
    assert mender(businesses["studio-liba"]).choose(text) == text


def test_names_and_numbers_are_never_corrected(light):
    c = light()
    c.s.waiting = "name"
    assert c.c.hear("מיכל ניסיום") == "מיכל ניסיום"


def test_the_other_hypothesis_wins_when_it_makes_sense(businesses):
    assert mender(businesses["studio-liba"]).choose("כמה הולך שמור ניסיון", ("כמה עולה שיעור ניסיון",)) == "כמה עולה שיעור ניסיון"


def test_sounds_alike():
    assert distance("קבוע", "כבוע") < 1 < distance("קבוע", "מחיר")


def test_the_log_keeps_what_was_really_heard(light):
    c = light()
    c.say(c.c.hear("כמה עולה שיעור ניסיום?"))
    turn = next(t for t in c.store.rows("select * from turns where role='customer'"))
    assert turn["text"] == "כמה עולה שיעור ניסיון?" and "ניסיום" in str(turn["meta"])


# ---- כשלא ברור מה נאמר

def _two(c):
    """משפט שהמסווג מתלבט בו בין שתיים."""
    c.talk("היי, כמה עולה שיעור ניסיון?", "פעם ראשונה שלי")
    c.s.meant = "אממ וואלה זה", "think", "price"


def test_two_guesses_become_a_question(light):
    for one, two in (("think", "price"), ("price", "consult")):
        for g in ("m", "f", None):
            c = light()
            c.s.gender = g
            said = c.c.director.line("meant_two", one=c.c.director.fill(LINES["meant"][one]), two=c.c.director.fill(LINES["meant"][two]))
            assert said.endswith("?") and "או ש" in said and "$" not in said and "{" not in said


@pytest.mark.parametrize(("answer", "key"), [("המחיר", "price"), ("השני", "price"), ("צריך לחשוב", "think"), ("כן", "think"), ("הראשון", "think")])
def test_the_answer_is_taken_as_what_was_meant(light, answer, key):
    c = light()
    _two(c)
    c.say(answer)
    assert c.s.objections.get(key) and not c.s.meant


def test_a_clear_new_sentence_beats_the_question(light):
    c = light()
    _two(c)
    assert "חני" in c.say("יש לכם חניה שם?") and not c.s.meant


def test_not_understood_twice_does_not_nag(light):
    c = light()
    c.talk("היי, כמה עולה שיעור ניסיון?", "פעם ראשונה שלי")
    said = [c.say(x) for x in ("גלגול שמיניות באוויר בחיי", "פלא פלאים של ממש אחי", "סהר ירח כוכב ים")]
    assert sum(says(x, k) for x in said for k in ("meant_open", "meant_one", "meant_two")) <= 1


def test_the_first_sentence_is_never_questioned(light):
    for text in ("היי, אני מחפשת משהו לגב", "שלום, אני צריכה עזרה דחופה עם משהו"):
        c = light()
        assert not any(says(c.say(text), k) for k in ("meant_open", "meant_one", "meant_two"))


def test_an_unknown_question_is_never_swallowed(light):
    c = light()
    said = c.talk("היי, כמה עולה שיעור ניסיון?", "עם קוצב לב מותר?")
    assert c.s.owed and ("אברר" in said or "אבדוק" in said or "לברר" in said)


def test_with_a_model_nothing_changes():
    sig = signals.detect("אני קצת בין לבין")
    assert sense.read("אני קצת בין לבין", "sales", sig).options and not sense.read("אני קצת בין לבין", "sales", sig).near


# ---- חזרות והקלטה מראש

def test_rehearsal_puts_the_common_things_first(businesses):
    said = rehearsed(businesses["studio-liba"], lambda *a, **k: [], lambda: NOW, calls=25)
    first = [p.text for p in said[:150]]
    assert any("ליבה" in x for x in first[:6]) and any("שישים" in x for x in first)
    assert len(said) == len(set(said)) and not any("דנה" in p.text and "נעים" in p.text for p in said)


def test_rehearsal_stops_when_a_real_call_starts(businesses):
    everything = rehearsed(businesses["studio-liba"], lambda *a, **k: [], lambda: NOW, calls=8)
    assert len(rehearsed(businesses["studio-liba"], lambda *a, **k: [], lambda: NOW, stop=lambda: True, calls=8)) < len(everything)


def test_a_recorded_wording_is_preferred(light):
    c = light()
    d = c.c.director
    want = LINES["goodbye"][-1]
    d.ready = lambda text: text == d.fill(want)
    assert d.line("goodbye") == d.fill(want) and d.line("goodbye") != d.fill(want)      # ואף פעם לא פעמיים ברצף


async def test_the_mouth_knows_what_is_ready(tmp_path):
    class Engine:
        name, rate = "x", 24000

        def voices(self):
            return ["a"]

        def synthesize(self, text, voice, listener, speed):
            return np.array([random.random()] * 2400, np.float32)
    m = Mouth(Engine(), tmp_path)
    await m.prepare([Phrase("שלום לך")], "a")
    assert m.ready("שלום לך", "a") and not m.ready("שלום לך", "a", "f") and not m.ready("להתראות", "a")


# ---------------------------------------------------------------- מה שקרה בשיחות שלמות בלי מודל

def _call(kind: str, *said: str):
    import calls_kit
    c = calls_kit.Call(calls_kit.business(kind), "[מודל]")
    c.c.llm = None
    return c, [c.talk(x) for x in said]


@pytest.mark.parametrize("not_a_name", ["השני", "וואו זה המון", "טוב שיבוא טכנאי", "מתי שאפשר"])
def test_a_plain_word_is_not_a_name(not_a_name):
    c, _ = _call("events", "היי, אנחנו מתחתנים", "באוגוסט, בערך 200 איש", "מה?", not_a_name)
    assert c.c.state.waiting == "name" and not c.c.state.name


@pytest.mark.parametrize("name", ["נועה", "אבו חמד", "ילנה", "רקפת"])
def test_a_name_is_still_a_name(name):
    c, _ = _call("events", "היי, אנחנו מתחתנים", "באוגוסט, בערך 200 איש", name)
    assert c.c.state.name == name


def test_ok_come_is_a_yes():
    _, said = _call("home", "היי, המזגן שלי מטפטף", "כן זה דחוף", "יקר לי", "טוב בואו")
    assert "מדבר" in said[-1] or "שם" in said[-1]


def test_a_course_we_do_not_have_is_not_replaced_by_another():
    _, said = _call("courses", "היי, הבת שלי רוצה ללמוד אנגלית")
    assert "אברר" in said[0] and "כדאי לך" not in said[0]
    _, said = _call("courses", "היי, אני רוצה ללמוד עיצוב גרפי")
    assert "אברר" not in said[0]


def test_describing_an_animal_keeps_the_call_going():
    _, said = _call("vet", "שלום, החתול שלי לא אוכל", "יומיים", "הוא מקיא קצת")
    assert not any(x in " ".join(said[1:]) for x in ("למה הכוונה", "תספר לי", "יופי"))
    assert "היום" in said[2]


def test_working_evenings_is_not_a_wish_for_the_evening():
    from sochen.hebrew.parse import find_when
    assert not find_when("אני עובד בערבים", NOW) and find_when("רק בערב", NOW)


def test_what_a_garage_was_asked_for_is_not_asked_again():
    _, said = _call("garage", "היי, צריך טסט", "מאזדה 2014")
    assert "ומה צריך" not in said[1]


def test_the_two_plans_and_not_the_trial():
    _, said = _call("studio", "היי, מה ההבדל בין שתי החבילות?")
    assert "420" in said[0] or "540" in said[0]


@pytest.mark.parametrize("asked", ["בשישי אתם בכלל עובדים?", "בשישי אתם פתוחים?"])
def test_the_day_can_come_first(asked):
    _, said = _call("studio", f"היי, {asked}")
    assert "ביום שישי אנחנו" in said[0]


def test_cancelling_is_heard_even_when_we_asked_for_a_name():
    c, said = _call("insurance", "שלום, אני מחפש ביטוח", "על הבריאות", "כבר שמונה שנים", "אני רוצה לבטל", "לא, זהו, החלטתי")
    assert c.c.state.mode == "retention" and "ביטול" in said[-1]


@pytest.mark.parametrize("said_now, ok", [("מוקדם מדי לי", lambda h: h > 9), ("אפשר מוקדם יותר?", lambda h: True)])
def test_too_early_gets_a_later_hour(said_now, ok):
    c, said = _call("beauty", "היי, אפשר לקבוע לק ג'ל?", "יש משהו מחר?", said_now)
    assert c.c.state.waiting == "slot" and all(ok(x.start.hour) for x in c.c.state.slots)


def test_a_diet_goes_with_the_order():
    c, said = _call("bakery", "היי, אני צריכה עוגה ליום הולדת", "לשבת הקרובה", "בערך עשרים איש", "בלי גלוטן, זה אפשרי?", "מעולה בואי נזמין", "יעל", "לאסוף", "0523334444")
    assert any("בלי גלוטן" in x for x in c.c.state.order_notes) and any("בלי גלוטן" in x for x in said[4:])


def test_today_with_a_spreadsheet_is_not_a_date():
    c, said = _call("software", "היי, אנחנו מחפשים מערכת לניהול לקוחות", "עשרים עובדים", "היום באקסל", "זה מתחבר לוואטסאפ?")
    assert "רשמתי" not in said[2] and not c.c.state.name


def test_where_he_is_does_not_answer_what_the_lights_do():
    _, said = _call("garage", "היי, האוטו לא מניע", "אני בפתח תקווה", "2012")
    assert said[1].endswith("דולקים כרגיל?") and said[2].endswith("דולקים כרגיל?")


def test_a_name_after_an_offer_is_a_yes():
    c, _ = _call("office", "שלום, פיטרו אותי אתמול", "עבדתי שם חמש שנים", "משה")
    assert c.c.state.name == "משה" and c.c.state.waiting == "slot"


def test_a_couple_is_two():
    c, _ = _call("restaurant", "היי, יש לכם מקום להערב?", "זוג")
    assert c.c.state.people == 2


def test_a_detail_after_the_booking_is_kept():
    c, said = _call("hair", "היי, אפשר תור לפן?", "הראשון", "שרית", "0523334444", "כן", "אה ויש לי שיער ממש ארוך")
    assert "רשמתי" in said[-1] or "הוספתי" in said[-1]
    assert c.c.state.wishes


def test_a_budget_is_not_a_complaint():
    _, said = _call("realestate", "היי, אני מחפש דירה ברמת גן", "ארבעה חדרים", "התקציב שלי שני מיליון")
    assert "יקר" not in said[-1]


def test_a_move_is_not_priced_like_a_sofa():
    _, said = _call("moving", "היי, אנחנו עוברים דירה בסוף החודש", "מחיפה לנתניה", "שלושה חדרים", "כמה זה יוצא בערך?")
    assert "450" not in said[-1]


# ------------------------------------------------------------ תקלה, כמו שזה נשמע בשיחה אמיתית


def test_what_the_customer_already_tried_is_not_asked_again(light):
    c = light("galnet")
    c.say("שלום, האינטרנט אצלי בבית לא עובד מהבוקר")
    said = c.say("כן, ניסיתי לכבות ולהדליק את הראוטר וזה לא עזר")        # ענה על מה שעשה, ולא על הנורה
    assert says(said, "support_tried") and said.endswith("הנורה הראשית דולקת?")
    assert "כבל דק" in c.say("יש שם נורה אדומה")                             # לפי העץ עכשיו מאתחלים, אבל את זה כבר עשה


def test_a_better_answer_to_an_earlier_question_changes_the_way(light):
    c = light("galnet")
    c.say("אין אינטרנט")
    assert "בשקע אחר" in c.say("לא")
    assert "מנתקים את הנתב מהחשמל" in c.say("יש פה דווקא נורה כתומה")
    assert "עד שלושים" in c.say("כבוי")                                      # עכשיו "כבוי" הוא מה שביקשנו, ולא תשובה על הנורה


def test_the_light_came_on_is_not_yet_internet(light):
    c = light("galnet")
    c.say("אין אינטרנט")
    c.say("אין שם אור בכלל")
    assert "יש אינטרנט?" in c.say("נדלק") and c.s.outcome != "solved"


def test_a_name_is_asked_when_someone_will_call_back(light, monkeypatch):
    c = light("galnet", phone="0501234567")
    monkeypatch.setattr(c.c.director.b, "handoff", {})
    assert c.say("אני רוצה לדבר עם בן אדם").endswith("?") and c.s.waiting == "name"
    c.say("יוסי לוי")
    assert c.s.name == "יוסי לוי"


# ------------------------------------------------------------ תשובה של מילה אחת


def test_a_word_the_model_kept_repeating_was_said_once():
    """הקול האמיתי חשף את זה: "לא. לא. לא. לא." נחשב מודל שנתקע, ותשובות קצרות פשוט נזרקו."""
    from sochen.stt import single
    assert single("לא. לא. לא. לא.", 1.1) == "לא." and single("כן כן כן כ", 1.0) == "כן" and single("דנה דנה", 1.2) == "דנה"
    assert single("שיעור ניסיון", 1.5) == "שיעור ניסיון" and single("לא לא אני מתכוון", 2.0) == "לא לא אני מתכוון"
    assert single("חמש חמש", 1.4) == "חמש חמש" and single("חמש חמש חמש חמש חמש חמש", 1.0) == "חמש חמש"


def test_a_misheard_answer_of_one_word_is_one_of_the_usual_answers(businesses):
    m = mender(businesses["studio-liba"])
    assert [m.choose(x) for x in ("מטעים", "מוקיי.", "מונה")] == ["מתאים", "אוקיי.", "שמונה"]
    assert [m.choose(x) for x in ("דנה", "איילה", "מזרן", "כן", "עשרים")] == ["דנה", "איילה", "מזרן", "כן", "עשרים"]


def test_a_faint_no_on_the_phone_is_still_speech():
    from sochen.voice.ear import TICK, Ear
    level = iter([0.1, 0.3, 0.45, 0.38, 0.34, 0.3, *[0.05] * 12])
    ear, opened = Ear(lambda _: next(level)), 0
    for _ in range(18):
        opened += ear.push(np.zeros(512, np.float32))
    assert opened == 1 and ear.quiet > 8 * TICK


# ------------------------------------------------------------ בחירת שעה, ושם של שירות לבד


def test_a_service_named_alone_is_a_request(businesses, light):
    c = light()
    said = c.say("שיעור ניסיון")
    assert "60 ₪" in said and c.s.waiting == "slot"


def test_these_hours_do_not_fit_is_not_a_refusal(light):
    c = light()
    c.say("אני רוצה לקבוע שיעור ניסיון")
    first = {x.key for x in c.s.slots}
    c.say("לא מתאים לי")
    assert c.s.waiting == "slot" and not c.s.refusals
    c.say("מתי עוד יש?")
    second = {x.key for x in c.s.slots}
    assert second and not second & first
    said = c.say("יש לכם שעות אחרות?")
    assert "אברר" not in said and c.s.slots and not {x.key for x in c.s.slots} & (first | second)


def test_back_pain_is_answered_before_the_hours(light):
    c = light()
    c.say("ראיתי את הפרסום, כמה זה עולה?")
    said = c.say("אני רוצה להתחיל אבל יש לי כאבים בגב")
    assert "מחזקים את השרירים שמחזיקים את הגב" in said and c.s.waiting == "slot"
    c.say("זה קצת יקר לי")
    assert not says(c.say("טוב, מתי אפשר לבוא לניסיון?"), "slot_again")           # הוא לא סירב לכלום


@pytest.mark.parametrize("text", ["ומה אם אני לא אוכל להגיע בסוף?", "ומה אם היא לא תוכל להגיע?", "מה אם לא אצליח לבוא?"])
def test_what_if_i_cannot_come_is_about_the_cancellation_rules(light, text):
    c = light()
    c.say("כמה עולה שיעור?")
    assert "12 שעות" in c.say(text)


# ------------------------------------------------------------ מחיר של מילה אחת


@pytest.mark.parametrize(("kind", "text", "both"), [("hair", "כמה עולה תספורת?", ("80", "180")), ("events", "כמה עולה אירוע?", ("190", "320"))])
def test_a_word_that_names_several_things_gets_the_prices_of_all_of_them(kind, text, both):
    import calls_kit

    c = calls_kit.Call(calls_kit.business(kind), "x")
    c.c.llm = None
    said = c.say(text)
    assert all(f"{x} ₪" in said for x in both) and "60 ₪" not in said              # 60 ₪ זה לילד, ואיש לא דיבר על ילד


def test_when_can_i_bring_it_is_answered_by_the_hours_alone():
    import calls_kit

    c = calls_kit.Call(calls_kit.business("garage"), "x")
    c.c.llm = None
    c.say("שלום, אני צריך טיפול לרכב")
    c.say("מאזדה 3, שנת 2019")
    assert "490 ₪" in c.say("כמה זה עולה?")                                        # המחיר של הטיפולים, ולא של אבחון תקלה
    said = c.say("מתי אפשר להביא אותו?")
    assert c.s.slots and "אברר" not in said and "אבדוק" not in said


# ------------------------------------------------------------ מה שהתגלה בשיחות בקול


def test_anything_sooner_is_really_sooner(light):
    c = light()
    c.say("אני רוצה לקבוע שיעור ניסיון")
    first = c.s.slots[0].start
    said = c.say("מה הכי מוקדם שיש?")
    assert c.s.slots[0].start < first and "אבדוק" not in said and "לברר" not in said
    while c.s.slots[0].start < first:
        first = c.s.slots[0].start
        said = c.say("יש משהו מוקדם יותר?")
    assert "הכי מוקדם" in said and c.s.waiting == "slot"
    c.say("כן")
    assert c.s.booked.start == first


def test_anything_later_is_the_same_day_and_later(light):
    c = light()
    c.say("אני רוצה לקבוע שיעור ניסיון")
    first = c.s.slots[0].start
    c.say("אפשר יותר מאוחר?")
    assert c.s.slots[0].start > first and c.s.slots[0].start.date() == first.date()


def test_a_bare_word_of_understanding_is_never_the_whole_reply():
    import calls_kit

    c = calls_kit.Call(calls_kit.business("home"), "x")
    c.c.llm = None
    c.say("היי")
    c.say("המזגן שלי מטפטף")
    assert len(c.say("חולון").split()) > 3


@pytest.mark.parametrize(("text", "card"), [("052 3345 45 6789 789", False), ("0523 3454 5678 9789", False), ("4580 1234 5678 9012", True), ("המספר הוא 4580123456789012", True)])
def test_a_phone_number_said_slowly_is_not_a_credit_card(light, text, card):
    c = light()
    c.say("אני רוצה לקבוע שיעור ניסיון")
    assert ("אשראי" in c.say(text)) is card


@pytest.mark.parametrize(("kind", "text"), [("bakery", "יש לי אירוע בחודש הבא ואני צריכה עוגה"), ("moving", "אנחנו עוברים דירה בחודש הבא ומחפשים מוביל"),
                                            ("events", "אנחנו מתחתנים בקיץ הבא ומחפשים מקום"), ("studio", "אני חוזרת לכושר בחודש הבא ורוצה להתחיל")])
def test_the_date_of_the_event_is_not_a_date_to_call_back(kind, text):
    import calls_kit

    c = calls_kit.Call(calls_kit.business(kind), "x")
    c.c.llm = None
    c.say("שלום")
    said = c.say(text)
    assert c.s.waiting != "callback" and "נחזור אליך" not in said and "טלפון" not in said and "מתי" not in said


@pytest.mark.parametrize("text", ["אולי בחודש הבא", "תתקשרו בחודש הבא", "לא עכשיו, יש לי חתונה בחודש הבא"])
def test_not_now_is_still_not_now(light, text):
    c = light()
    c.say("היי, כמה עולה שיעור?")
    c.say(text)
    assert "later" in c.s.objections or c.s.waiting == "phone"


def test_an_answer_to_when_is_not_a_put_off():
    import calls_kit

    c = calls_kit.Call(calls_kit.business("moving"), "x")
    c.c.llm = None
    assert "מתי" in c.say("אנחנו עוברים דירה")
    said = c.say("בחודש הבא")
    assert "later" not in c.s.objections and "טלפון" not in said


def test_how_long_am_i_bound_in_the_middle_of_leaving(businesses):
    c = Call(businesses["galnet"], "x")
    c.c.llm = None
    c.say("אני רוצה לבטל את המנוי")
    c.say("זה יקר לי")
    assert "אין התחייבות" in c.say("כמה זמן אני מחויב")
