"""מהלכי שיחה שלמים, עם מודל שפה מדומה: מה הסוכן אומר, ומה באמת קרה במערכת."""

import asyncio
import copy

import pytest
from conftest import Call, says

from sochen.store import Store


def test_greeting_discloses_bot_and_recording(studio):
    assert "הנציגה הדיגיטלית" in studio().greeting and "השיחה מוקלטת" in studio().greeting
    out = studio(direction="outbound").greeting
    assert "ואפשר לקבל ממנה עותק" in out and "השארת אצלנו פרטים" in out


def test_full_sale_books_a_lesson(studio):
    c = studio("סוף היום זה הכי מעצבן.")
    asked = c.say("היי, הגב שלי הרוס מהישיבה מול המחשב")
    assert says(asked, "lead_pain") and asked.endswith("?") and not c.llm.calls          # סיפור מוכר נענה מיד, בלי לחכות למודל
    pitch = c.say("בעיקר בסוף היום")
    assert "שיעור ניסיון" in pitch and "60 ₪" in pitch and "מחזקים את השרירים" in pitch
    slots = c.say("נשמע טוב")
    assert says(slots, "slot_two") and c.s.waiting == "slot"
    assert says(c.say("מחר בבוקר"), "slot_saved")
    assert "דנה" in c.say("דנה כהן")
    assert "אפס חמש ארבע, שבע שמונה תשע" in c.say("אפס חמש ארבע שבע שמונה תשע אחת שתיים שלוש ארבע")
    done = c.say("כן נכון")
    assert says(done, "done_booking") and "תזכורת" not in done          # אין תזכורות מוגדרות, אז לא מבטיחים
    assert says(c.say("לא תודה, ביי"), "goodbye_booked_with") and c.c.ended
    c.finish()
    booking = c.store.bookings("studio-liba")[0]
    assert (booking["name"], booking["phone"], booking["slot"]) == ("דנה כהן", "0547891234", "2026-12-24T08:00")
    assert c.store.leads()[0]["status"] == "נקבעה פגישה"
    assert c.store.calls()[0]["outcome"] == "booked"


def test_price_is_always_answered(studio):
    c = studio("זה תלוי כמה פעמים בשבוע תרצי להגיע?")
    reply = c.say("אוקיי תשמעי, הבת שלי והאחות שלי מאוד רוצות גם, ואני רציתי לדעת כמה בערך זה עולה בחודש")
    assert "420 ₪" in reply and reply.index("420") < reply.index("?")
    assert "60 ₪" in studio().say("כמה זה עולה?")


def test_invented_discount_never_leaves_the_mouth(studio):
    c = studio("יש לנו עכשיו הנחה של 30 אחוז. בואי נקבע.", "מעולה, אפשר להתחיל בשיעור ניסיון.")
    reply = c.say("אני מחפשת משהו שיעשה לי טוב לגוף ולנפש אחרי תקופה לא קלה")
    assert "הנחה" not in reply and "30" not in reply
    assert c.c.violations[0]["kind"] in ("deal", "number")
    assert "תיקון חשוב" in c.llm.calls[1][-1]["content"]


def test_refund_is_not_promised_or_denied(studio):
    c = studio("בטח, מקבלים את הכסף חזרה.", "לא מקבלים כסף חזרה.")
    reply = c.say("ואם אני לא אוהבת את זה אני מקבלת את הכסף חזרה או שזה הלך?")
    assert "כסף" not in reply and says(reply, "fallback_unknown")
    assert says(c.say("טוב הבנתי"), "ask_phone_answer")              # הסכימה לחכות, אז שואלים לאן לחזור אליה
    c.talk("0521112233", "כן")
    c.finish()
    assert [t for t in c.store.tickets() if t["kind"] == "question" and t["phone"] == "0521112233"]
    assert c.store.gaps("studio-liba")


@pytest.mark.parametrize("q,starts", [("רגע, את רובוט?", "כן, אני נציגה דיגיטלית"), ("זו בינה מלאכותית?", "כן, אני נציגה דיגיטלית"),
                                      ("אני מדבר עם בן אדם אמיתי?", "לא, אני נציגה דיגיטלית"),      # "כן" כאן היה אומר בדיוק את ההפך
                                      ("את בן אדם או רובוט?", "אני נציגה דיגיטלית"), ("אז את לא בן אדם?", "אני נציגה דיגיטלית")])
def test_never_denies_being_a_bot(studio, q, starts):
    c = studio("לא, אני נועה, נציגת הסטודיו.")
    reply = c.say(q)
    assert reply.startswith(starts) and not c.llm.calls
    assert c.say(q).split()[0] == ("ממש" if starts.startswith("כן") and "ממש" in c.c.director.last_reply else starts.split()[0] if starts[:2] in ("כן", "לא") else "לגמרי")


def test_bot_question_returns_to_the_open_question(studio):
    c = studio()
    c.say("יאללה בואי נקבע")
    open_question = c.s.slots and c.c.director.last_reply.split(". ")[-1]
    assert c.say("רגע את רובוט?").endswith(open_question)


def test_opt_out_is_immediate_and_permanent(studio):
    c = studio(direction="outbound", phone="0501234567")
    assert "מורידה אותך מהרשימה" in c.say("תורידו אותי מהרשימה") and c.c.ended
    assert c.store.is_blocked("0501234567")


def test_where_did_you_get_my_number(studio):
    c = studio(direction="outbound", phone="0501234567")
    assert says(c.say("מאיפה יש לכם את המספר שלי?"), "where_number")
    assert c.say("תסירו") and c.store.is_blocked("0501234567")
    c = studio(direction="outbound")
    c.say("מאיפה השגתם את המספר שלי?")
    assert "פילאטיס" in c.say("טוב תמשיכי")


def test_second_refusal_ends_the_call(studio):
    c = studio(direction="outbound")
    assert "?" in c.say("לא מעניין אותי")
    assert "תודה על הזמן" in c.say("אמרתי לא") and c.c.ended and c.s.outcome == "not_interested"


def test_unknown_discount_is_declined_honestly(studio):
    c = studio()
    said = c.say("יש לכם הנחה לסטודנטים?")
    assert says(said, "discount_group") and "לסטודנטים" in said and "10%" not in said and said.endswith("?")
    assert c.s.owed and not c.llm.calls
    assert c.store.gaps("studio-liba")[0]["question"] == "יש לכם הנחה לסטודנטים?"


def test_cancel_is_registered_with_contact_details(studio):
    c = studio()
    assert says(c.say("אני רוצה לבטל את המנוי"), "retention_reason")
    assert "להקפיא" in c.say("אני פשוט לא מגיעה, אין לי זמן")
    assert says(c.say("לא, תבטלי בבקשה"), "cancel_done")
    c.talk("מיכל לוי", "052-3334455", "כן")
    c.finish()
    t = c.store.tickets("studio-liba")[0]
    assert (t["kind"], t["name"], t["phone"]) == ("cancel", "מיכל לוי", "0523334455")
    assert c.s.outcome == "cancelled"


def test_insisting_customer_is_never_blocked_from_leaving(isp):
    c = isp()
    assert says(c.say("אני רוצה להתנתק, החלטתי, בלי הצעות"), "cancel_done")
    assert c.s.did("cancel") and not c.s.offers_used


def test_retention_offer_accepted(isp):
    c = isp()
    c.say("אני רוצה להתנתק")
    assert "79 ₪" in c.say("זה יקר לי")
    c.say("אוקיי, מתאים לי")
    assert c.s.outcome == "retained" and c.store.tickets("galnet")[0]["kind"] == "retention"


def test_hesitation_is_not_a_cancellation(isp):
    c = isp()
    c.talk("אני רוצה להתנתק", "קיבלתי הצעה מחברה אחרת ב-70 שקל")
    probe = c.say("לא יודע...")
    assert says(probe, "probe_competitor") and "לבטל" not in probe              # הסוכן לא מזכיר ביטול ראשון
    choice = c.say("קשה לי להחליט")
    assert says(choice, "retention_decide") and "המחיר קבוע לשנה" in choice and not c.s.did("cancel")
    assert says(c.say("תבטל"), "cancel_done") and c.s.did("cancel")


def test_troubleshooting_follows_the_tree_and_opens_a_ticket(isp):
    c = isp()
    first = c.say("אין לי אינטרנט מהבוקר, פעם שלישית השבוע!")
    assert says(first, "support_since") and first.endswith("הנורה הראשית דולקת?") and not c.llm.calls
    assert "מנתקים את הנתב מהחשמל" in c.say("אדום מהבהב")
    assert says(c.say("רגע"), "hold") and c.c.patience > 30
    assert "עד שלושים" in c.say("כיביתי") and "יש אינטרנט?" in c.say("חיברתי")
    assert "כבל דק" in c.say("עלה, אבל עדיין לא עובד")
    assert "בצד של הנתב" in c.say("לחצתי")
    assert "פתחתי קריאה דחופה" in c.say("אין שום שינוי")
    c.talk("יוסי", "0501234567", "כן")
    c.finish()
    t = c.store.tickets("galnet")[0]
    assert t["kind"] == "support" and t["phone"] == "0501234567" and "כבר ניסינו" in t["details"]


def test_troubleshooting_branches_by_answer(isp):
    c = isp("אוקיי.")
    c.say("אין לי אינטרנט")
    assert "בשקע אחר" in c.say("היא כבויה לגמרי")
    assert "שתי דקות" in c.say("כן, נדלקה!")
    solved = c.say("יש, חזר")
    assert c.s.outcome == "solved" and says(solved, "anything_else")


def test_support_turns_into_a_sale(isp):
    c = isp("זה מעצבן.")
    c.talk("האינטרנט איטי בטירוף", "רק בחדר של הילדים")
    assert "מגדיל טווח" in c.say("כן שם זה טס")
    assert "15 ₪" in c.say("כמה זה עולה?")
    assert says(c.say("כן תוסיפו לי"), "ask_name")
    c.talk("רוני", "0541112233", "נכון")
    c.finish()
    assert "מגדיל טווח" in c.store.leads("galnet")[0]["interest"]


def test_angry_customer_is_heard_first(isp):
    c = isp()
    waited = c.say("תגיד מה זה השירות הזה, שעה אני מחכה על הקו!")
    assert says(waited, "lead_wait") and says(waited, "calm_wait") and not c.llm.calls
    assert says(isp().say("נמאס לי מכם, איזה שירות גרוע"), "calm")


def test_slot_negotiation_accumulates_preferences(studio):
    c = studio()
    c.say("בואי נקבע שיעור ניסיון")
    assert "בערב" in c.say("רק בערב")
    reply = c.say("ראשון")
    assert reply.count("ראשון") == 1 and "בשש" in reply and "בשבע בערב" in reply
    assert says(saved := c.say("שבע"), "slot_saved") and "ביום ראשון בשבע בערב" in saved


def test_customer_changes_the_slot_after_booking(studio):
    c = studio()
    c.talk("אני רוצה לקבוע שיעור", "מחר בשמונה בבוקר")
    assert c.s.booked and "ביום שני" in c.say("רגע, בעצם עדיף ביום שני בבוקר")
    c.say("הראשון")
    rows = c.store.bookings("studio-liba")
    assert [b["slot"][:10] for b in rows] == ["2026-12-28"] and rows[0]["status"] == "scheduled"       # אותו מועד זז, ולא נפתח עוד אחד


def test_busy_slot_is_not_offered(studio, businesses):
    store = Store()
    for _ in range(8):
        store.book("studio-liba", "2026-12-24T08:00", "שיעור ניסיון", "x", __import__("datetime").datetime(2026, 12, 23))
    c = studio(store=store)
    c.say("בואי נקבע")
    assert says(c.say("מחר בשמונה בבוקר"), "slot_missed") and not c.s.booked


def test_name_and_phone_in_one_breath(studio):
    c = studio()
    c.talk("בואי נקבע", "מחר בעשר")
    reply = c.say("אבי ביטון 0509998877")
    assert "אפס חמש אפס, תשע תשע תשע" in reply and says(reply, "confirm_phone") and c.s.name == "אבי ביטון"


def test_question_in_the_middle_of_details(studio):
    c = studio()
    c.talk("בואי נקבע", "מחר בעשר")
    reply = c.say("רגע, יש לכם חניה?")
    assert "חניון" in reply and says(reply, "ask_name")
    assert says(met := c.say("אז אני טל"), "got_name") and says(met, "ask_phone")


def test_callback_gets_a_due_time(studio):
    c = studio(direction="outbound", phone="0501234567")
    assert "נחזור אליך מחר בערב" in c.say("לא נוח לי, תתקשרו מחר בערב") and c.c.ended
    t = c.store.tickets("studio-liba")[0]
    assert t["kind"] == "callback" and t["due"] == "2026-12-24T18:00"


def test_objection_ladder(studio):
    c = studio()
    c.say("אני מתעניינת בפילאטיס")
    first, second = c.say("זה יקר לי"), c.say("עדיין יקר לי")
    assert first.endswith("?") and "52.5" in second
    third = c.say("לא, זה יקר מדי")
    assert "60" not in third and c.s.waiting == "callback"           # בפעם השלישית כבר לא משכנעים, רק שואלים מתי לדבר


@pytest.mark.parametrize("line,kind", [
    ("אין לי עכשיו כסף", "no_money"), ("זה קצת רחוק לי", "distance"), ("אני עושה סקר מחירים", "shopping_around"),
    ("ראיתי עליכם ביקורות רעות", "bad_reviews"), ("כבר ניסיתי פעם ולא התחברתי", "tried_before"), ("אני לא בכושר לזה", "not_for_me"),
    ("אין לי זמן לזה, שני ילדים ועבודה", "busy_life"), ("הייתי אצלכם פעם והיה גרוע", "bad_experience")])
def test_each_objection_gets_its_own_answer(studio, line, kind):
    c = studio()
    c.say("אני מתעניינת בפילאטיס")
    said = c.say(line)
    assert c.s.objections == {kind: 1} and said and not c.c.ended


def test_partner_is_named_back(studio):
    c = studio()
    c.say("אני מתעניין בפילאטיס")
    assert "אשתך" in c.say("אני צריך להתייעץ עם אשתי")


def test_pressure_is_answered_by_stepping_back(studio):
    c = studio(direction="outbound")
    c.say("כן, דברי")
    first = c.say("את קצת לוחצת")
    assert first and not c.c.ended and "₪" not in first and "מועד" not in first
    c.say("אל תלחצי עליי")
    assert c.c.ended


def test_best_value_is_an_answer_and_not_a_price_list(studio):
    c = studio()
    said = c.say("מה הכי משתלם אצלכם?")
    assert "45 ₪ לשיעור" in said and "540" in said and "420" not in said


def test_advice_is_one_clear_recommendation(studio):
    c = studio()
    c.say("אני רוצה להתאמן פעמיים בשבוע")
    said = c.say("אז איזה מנוי את ממליצה לי לקחת?")
    assert "מנוי 8 שיעורים" in said and "650" not in said and "540" not in said, said


def test_price_is_spoken_like_people_speak(studio):
    c = studio()
    said = c.say("כמה עולה פעמיים בשבוע?")
    assert "פעמיים בשבוע זה 420 ₪ לחודש" in said, said


@pytest.mark.parametrize("line,outcome", [
    ("טעות במספר", "wrong_number"), ("אני בת 12 ורוצה להירשם", "minor"),
    ("הגעתם לתא הקולי של אבי, השאירו הודעה אחרי הצליל", "voicemail")])
def test_calls_that_must_end(studio, line, outcome):
    c = studio(direction="outbound")
    c.say(line)
    assert c.c.ended and c.s.outcome == outcome


def test_card_number_is_hidden_everywhere(studio):
    c = studio()
    assert "לא למסור לי פרטי אשראי" in c.say("הכרטיס שלי הוא 4580 1234 5678 9012")
    assert "4580" not in str(c.c.history) + str(c.store.call(c.c.id))


def test_interruption_keeps_only_what_was_heard(studio):
    c = studio("יש לנו קבוצות קטנות, מדריכות מוסמכות והמון סבלנות.")
    c.say("אני שוקלת להתחיל להתאמן באופן קבוע אחרי הרבה זמן")
    c.c.interrupted("יש לנו קבוצות קטנות,")
    assert c.c.history[-1]["content"] == "יש לנו קבוצות קטנות,..."


def test_silence_ends_politely(studio):
    c = studio()
    assert not c.c.ended and c.c.silence() and c.c.silence()
    assert "הקו נותק" in c.c.silence().text and c.c.ended


def test_returning_customer_is_recognized(studio):
    store = Store()
    c = studio(store=store, phone="0501234567")
    c.talk("קוראים לי דנה", "כמה זה עולה?")
    c.finish()
    assert says(studio(store=store, phone="0501234567").greeting, "greeting_returning")


def test_customer_gender_is_learned_and_used(studio):
    c = studio("אתה יכול להגיע מתי שנוח לך, גם מוקדם.")
    assert "את יכולה להגיע" in c.say("אני מחפשת משהו שיתאים לי לשעות הבוקר המוקדמות")


def test_unknown_gender_gets_neutral_address(studio):
    c = studio("אתה מחפש משהו רגוע, זה נשמע נכון.")
    assert "אתם מחפשים" in c.say("רוצים להתחיל עם משהו רגוע כזה ולא מסובך")


def test_questions_become_an_opening_for_sales(studio):
    c = studio()
    reply = c.say("איפה אתם נמצאים?")
    assert "גבעתיים" in reply and says(reply, "discovery_lead") and reply.endswith("?") and c.s.mode == "sales"


def test_hours(studio):
    assert "בשבת אנחנו סגורים" in studio().say("אתם פתוחים בשבת?")
    assert "עד אחת בצהריים" in studio().say("עד מתי אתם פתוחים בשישי?")


def test_human_request(studio):
    c = studio()
    assert "לאיזה מספר?" in c.say("אפשר לדבר עם בן אדם?")
    c.talk("0521234567", "כן")
    assert c.store.tickets("studio-liba")[0]["kind"] == "callback"


def test_the_model_reads_ahead_only_when_there_is_something_new(studio):
    """בלי קריאה מראש התשובה החופשית הראשונה לוקחת חצי דקה במחשב בלי כרטיס מסך. קריאה אחרי כל תור מיותרת."""
    c, read = studio(), []

    async def warm(messages):
        read.append(messages)
    c.llm.warm, c.llm.knows, c.c.economy = warm, lambda system: bool(read), True
    asyncio.run(c.c.warm())
    assert len(read) == 1 and "סטודיו ליבה" in read[0][0]["content"]
    c.say("כמה עולה שיעור ניסיון?")
    asyncio.run(c.c.warm())
    assert len(read) == 1 and not c.c.stale
    c.c.history += [{"role": "user", "content": "סיפור ארוך מאוד " * 40}, {"role": "assistant", "content": "תשובה " * 60}]
    assert c.c.stale
    asyncio.run(c.c.warm())
    assert len(read) == 2 and not c.c.stale and read[1][-1]["content"] in c.c.history[-1]["content"]


def test_a_long_call_is_forgotten_in_chunks_and_not_every_turn(studio):
    """כל שינוי בתחילת ההודעות מכריח את המודל לקרוא את כל השיחה מחדש."""
    c = studio()
    c.c.history = [{"role": "assistant" if i % 2 == 0 else "user", "content": f"משפט {i}"} for i in range(80)]
    starts = []
    for n in range(20, 81):
        kept, c.c.history = c.c.history, c.c.history[:n]
        m = [x["content"] for x in c.c._messages()[1:] if x["content"] != "[השיחה התחילה]"]
        c.c.history = kept
        assert m[-1] == f"משפט {n - 1}" and min(n, 17) <= len(m) <= 28
        starts.append(m[0])
    assert len(set(starts)) == 6


def test_model_failure_does_not_leave_dead_air(studio):
    from sochen.brain.llm import LLMError
    c = studio()

    async def broken(*a, **k):
        raise LLMError("נפל")
        yield ""
    c.llm.stream = broken
    assert says(c.say("תגידי, יש אצלכם גם ריקוד לילדים בשעות אחר הצהריים?"), "fallback_trouble")
    assert c.say("אני עובדת מהבית ורוצה קצת לזוז")                   # תגובה היא תוספת. בלעדיה פשוט ממשיכים


def test_stopping_mid_reply_records_what_was_ready(studio):
    c = studio("משפט ראשון ארוך מספיק. משפט שני שלא ייאמר.")

    async def go():
        gen = c.c.reply("אני שוקלת להתחיל להתאמן באופן קבוע אחרי הרבה זמן")
        await anext(gen)
        await gen.aclose()
        c.c.abandon()
    asyncio.run(go())
    assert c.c.history[-1] == {"role": "assistant", "content": "משפט ראשון ארוך מספיק."}


def test_failed_transfer_asks_for_a_number_only_when_it_is_missing(isp):
    c = isp()
    c.c.b.handoff, before = {"phone": "0312345678"}, c.c.b.handoff
    try:
        assert "מעביר" in c.say("אני רוצה לדבר עם נציג") and c.c.transfer
        assert "לאיזה מספר" in c.c.transfer_failed().text and not c.c.ended and not c.c.transfer
        assert "נכון?" in c.say("0501234567")
        c.say("כן")
        assert "אין נציג" in c.say("תעביר אותי לנציג עכשיו") and not c.c.transfer            # לא מנסים שוב, וגם לא מבטיחים
    finally:
        c.c.b.handoff = before
    c.finish()
    tickets = c.store.tickets("galnet")
    assert tickets[-1]["phone"] == "0501234567" and c.s.outcome == "callback"


def test_voicemail_says_why_we_called(studio):
    c = studio(direction="outbound", phone="0501234567")
    c.c.director.reason = "השארת אצלנו פרטים באתר"
    said = c.say("הגעתם לתא הקולי של דנה, נא להשאיר הודעה אחרי הצליל")
    assert "השארת אצלנו פרטים באתר. ננסה שוב" in said and c.c.ended


@pytest.mark.parametrize("lines,outcome", [
    (("לא מעוניין, תודה", "לא, ביי"), "not_interested"), (("איפה אתם נמצאים?", "תודה, ביי"), "info"), ((), "no_answer")])
def test_how_a_call_without_a_result_is_filed(studio, lines, outcome):
    c = studio()
    for x in lines:
        c.say(x)
    assert c.finish()["outcome"] == outcome


# ---- הבנה של ניסוחים שהכללים לא מכירים

def recommended(studio, *replies):
    """שיחה שהגיעה להמלצה, ועכשיו תור הלקוח להגיב."""
    c = studio("סוף היום זה הכי מעצבן.", *replies)
    c.talk("היי, הגב שלי הרוס מהישיבה מול המחשב", "בעיקר בסוף היום")
    assert "שיעור ניסיון" in c.c.director.last_reply
    return c


@pytest.mark.parametrize("text,word,expect", [
    ("תכניסי אותי לזה", "קדימה", "slot_two"),
    ("אני אריץ את זה עם השותף שלי", "להתייעץ", ""),
    ("חברה שלי הולכת למקום ברמת גן והיא מתה עליהם", "ספק", ""),
    ("תני לי מישהו שמבין", "נציג", "transfer_callback"),
])
def test_the_model_understands_what_the_rules_miss(studio, text, word, expect):
    c = recommended(studio, f"[{word}] תשובה שלא תיאמר.")
    reply = c.say(text)
    assert (says(reply, expect) if expect else reply.endswith("?")) and "תשובה שלא תיאמר" not in reply and "[" not in reply


def test_the_tag_is_never_spoken_and_changes_nothing_when_there_is_nothing_new(studio):
    c = recommended(studio, "[סיפור] וואו, עשר שעות ביום זה המון.")
    assert c.say("אני יושבת עשר שעות ביום מול מחשב").startswith("וואו, עשר שעות")
    c = recommended(studio, "[משהו מוזר] וואו, עשר שעות ביום זה המון.")
    assert c.say("אני יושבת עשר שעות ביום מול מחשב").startswith("וואו, עשר שעות")


def test_an_unclear_answer_is_understood_before_the_question_is_repeated(studio):
    c = recommended(studio, "[להתייעץ]")
    assert says(c.say("יאללה בואי נקבע"), "slot_two")
    reply = c.say("אני אבדוק מול הבית קודם")
    assert not says(reply, "slot_two", "slot_which") and c.s.objections == {"consult": 1}


def test_details_given_without_being_asked_are_used(studio):
    c = studio()
    c.say("יאללה בואי נקבע")
    reply = c.say("נועם אברמוב, 0523344556")
    assert "נועם" in reply and "או" in reply and c.s.waiting == "slot"
    c.say("הראשון")
    assert (c.s.name, c.s.phone) == ("נועם אברמוב", "0523344556") and c.s.booked


def test_a_time_is_an_offer_to_book(studio):
    c = recommended(studio)
    assert says(c.say("מחר בשמונה בבוקר אם יש"), "slot_saved") and not c.c.ended
    c = recommended(studio)
    slots = c.say("רק לא מחר, אולי ביום ראשון בערב")
    assert "ביום ראשון" in slots and c.s.waiting == "slot"


def test_availability_mentioned_early_is_remembered(studio):
    c = studio("הבנתי אותך.", "אז רוצה להתחזק.")
    c.say("היי, רציתי לשמוע על פילאטיס, אבל אני יכולה רק בערבים")
    assert "בערב" in c.say("יאללה בואי נקבע")


def test_yes_but_is_not_yes():
    from sochen.brain.signals import detect
    assert "yes" not in detect("כן, אבל זה רחוק לי") and "yes" in detect("כן, מתאים לי מאוד")
    assert "obj:price" not in detect("בעיקר בשביל הנפש האמת")
    assert "bye" in detect("טוב נדבר כבר") and "yes" not in detect("אוקיי, אבל כמה זה עולה בסוף")


def test_a_promised_answer_gets_a_number_to_call(isp):
    c = isp("האמת, על זה אני לא יודע, אז אברר ונחזור אליך.")
    c.say("כמה זה עולה?")
    c.say("אתם מגיעים גם לקיבוצים בערבה?")
    assert says(c.say("אוקיי, תבדקו לי"), "ask_phone_answer") and c.s.waiting == "phone"
    c.talk("0541234567", "כן")
    c.finish()
    assert [t for t in c.store.tickets() if t["kind"] == "question" and "ערבה" in t["details"]]


def test_a_promised_answer_is_not_forgotten_at_the_end(isp):
    c = isp("האמת, על זה אני לא יודע, אז אברר ונחזור אליך.")
    c.say("כמה זה עולה?")
    c.say("אתם מגיעים גם לקיבוצים בערבה?")
    assert says(c.say("ביי"), "ask_phone_owed")


@pytest.mark.parametrize("q", ["וזה הכול? בלי דמי ניהול או משהו?", "המחיר כולל הכל?", "יש עלויות נסתרות?", "ואין אותיות קטנות?", "אצטרך לשלם עוד משהו?"])
def test_hidden_costs_are_answered_from_what_the_business_wrote(isp, q):
    c = isp()
    c.say("כמה זה עולה?")
    assert "אין דמי חיבור" in c.say(q) and not c.llm.calls


def test_hidden_costs_without_an_answer_are_said_honestly_and_reported(businesses):
    b = copy.deepcopy(businesses["galnet"])
    b.faq = [x for x in b.faq if "תשלומים" not in x[0]]
    c = Call(b)
    c.say("כמה זה עולה?")
    assert says(c.say("ובלי דמי חיבור או משהו?"), "fees_none") and c.store.gaps("galnet")


def test_a_number_instead_of_a_name_is_kept(studio):
    c = studio()
    c.talk("אני רוצה לקבוע שיעור ניסיון", "הראשון")
    assert c.s.waiting == "name"
    assert says(c.say("0541234567"), "got_phone") and c.s.phone == "0541234567" and c.s.waiting == "name"


# ---- "נכון?" מקבל "כן" רק על מה שבאמת כתוב

@pytest.mark.parametrize("claim,right", [("אין התחייבות, נכון?", True), ("ואין דמי התקנה, נכון?", True), ("זה קבוע לשנה, נכון?", True), ("זה כולל נתב, נכון?", True),
                                         ("זה קבוע לשנתיים, נכון?", False), ("יש התחייבות, נכון?", False), ("זה כולל טלוויזיה, נכון?", False), ("יש עוד תשלומים, נכון?", False)])
def test_right_is_said_only_about_what_is_written(isp, claim, right):
    c = isp("אברר ונחזור אליך.")
    c.say("כמה זה עולה?")
    assert says(c.say(claim), "right") is right


def test_a_price_is_confirmed_with_its_name(isp):
    c = isp("אברר ונחזור אליך.")
    c.say("כמה זה עולה?")
    assert "כן, סיב 600 מגה זה 99 ₪ לחודש" in c.say("זה 99 לחודש, נכון?")
    assert says(said := c.say("רגע, זה 89 לחודש, נכון?"), "not_quite") and "99 ₪" in said


def test_a_household_that_was_already_mentioned_is_not_asked_about(isp):
    c = isp()
    said = c.say("היי, אני מחפשת אינטרנט, אנחנו שניים")
    assert "כמה אנשים" not in said and "חדר" in said
    assert "600" in c.say("לא, הכול בסדר עם הקליטה")
    c = isp()
    c.say("היי, אני מחפש אינטרנט, אנחנו חמישה בבית ואני עובד מהבית")
    assert "1000" in c.say("לא, אין בעיות קליטה")


def test_but_beats_sounds_good(isp):
    c = isp()
    c.talk("היי, אני מחפשת אינטרנט, אנחנו שניים", "לא, הקליטה בסדר")
    c.say("זה נשמע טוב, אבל הייתי צריכה לבדוק קודם")
    assert not c.s.actions and c.s.waiting != "name"


def test_one_word_can_be_the_whole_objection(isp):
    c = isp()
    c.talk("היי, אני מחפשת אינטרנט, אנחנו שניים", "לא, הקליטה בסדר", "לא")
    c.say("המחיר")
    assert c.s.objections.get("price")


# ---- הצעת שימור בכתב

def test_the_offer_in_writing_is_a_request_and_not_a_decision(isp):
    c = isp()
    c.talk("אני רוצה לבטל", "פשוט יקר")
    said = c.say("אני צריך לראות את הפרטים המלאים של ההצעה")
    assert says(said, "retention_written") and c.s.waiting == "phone" and not c.s.did("cancel")
    assert [t for t in c.store.tickets() if t["kind"] == "send_info" and "79" in t["details"]]
    assert says(c.say("אני אקרא ואחזור אליכם"), "no_rush") and c.s.name is None
    c.talk("0501234567", "כן")
    assert c.s.phone == "0501234567"


def test_the_offer_is_confirmed_in_one_word(isp):
    c = isp()
    c.talk("אני רוצה לבטל", "פשוט יקר")
    assert says(c.say("וזה קבוע לשנה כולה, נכון?"), "right")
    assert not says(c.say("וזה קבוע לשנתיים, נכון?"), "right")
