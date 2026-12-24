"""שיחות קוליות שלמות בזמן מדומה: תזמון, קטיעות, שתיקות וניתוק."""

import pytest

from sochen.brain.plan import Plan
from sochen.brain.playbook import LINES
from conftest import says
from voice_kit import VoiceCall


@pytest.fixture
def studio(businesses):
    return lambda *a, **k: VoiceCall(businesses["studio-liba"], *a, **k)


@pytest.fixture
def isp(businesses):
    return lambda *a, **k: VoiceCall(businesses["galnet"], *a, **k)


def test_simple_call(studio):
    async def customer(c):
        await c.agent_done()
        await c.say("כמה זה עולה?")
        await c.agent_done()
        await c.wait(0.5)
        await c.say("תודה, ביי")
    c = studio().play(customer)
    assert c.customer == ["כמה זה עולה?", "תודה, ביי"] and "₪" in c.said[1]
    assert c.session.waits[0] < 0.6                       # תשובה מוכנה נשמעת בתוך חצי שנייה
    assert c.line.closed and c.result["outcome"] == "info"
    assert c.store.calls()[0]["wait"] is not None


def test_customer_barges_in(studio):
    long = "יש לנו קבוצות קטנות של עד שמונה מתאמנים, מדריכות מוסמכות, ומכשירים חדשים שמתאימים לכל רמה."
    async def customer(c):
        await c.agent_done()
        await c.say("אני שוקלת להתחיל להתאמן באופן קבוע אחרי הרבה זמן")
        await c.agent_talking()
        await c.wait(1.5)
        c.t = c.session._clock()
        await c.say("רגע, אבל יש לכם חניה שם?")
        await c.agent_done()
        c.session.hangup()
    c = studio(long).play(customer)
    assert len(c.line.of("cut")) == 1
    cut = c.said[1]
    assert cut.endswith("...") and 2 <= len(cut.split()) < len(long.split()) / 2
    assert "חניון" in c.said[2]


def test_barge_in_reacts_fast(studio):
    async def customer(c):
        await c.agent_done()
        await c.say("ספרי לי על הסטודיו")
        await c.agent_talking()
        await c.wait(1.0)
        start = c.session._clock()
        await c.say("רגע רגע רגע אני רוצה לשאול משהו אחר")
        before = [t for t, _ in c.line.audio if t < start + 3]
        c.gap = max(t for t in before if t < start + 1.0) - start
        c.session.hangup()
    c = studio().play(customer)
    assert c.gap < 0.6


def test_listening_sounds_do_not_stop_the_agent(studio):
    async def customer(c):
        await c.agent_done()
        await c.say("ספרי לי על הסטודיו")
        await c.agent_talking()
        await c.wait(1.0)
        await c.say("אהה", 0.3)
        await c.agent_done()
        c.session.hangup()
    c = studio().play(customer)
    assert not c.line.of("cut") and len(c.customer) == 1 and not c.said[1].endswith("...")


def test_thinking_pause_is_one_sentence(studio):
    async def customer(c):
        await c.agent_done()
        await c.say("אני רוצה לדעת אם")
        await c.wait(0.9)
        await c.say("יש לכם חניה?")
        await c.agent_done()
        c.session.hangup()
    c = studio().play(customer)
    assert c.customer == ["אני רוצה לדעת אם יש לכם חניה?"]


def test_customer_continues_before_hearing_an_answer(studio):
    async def customer(c):
        await c.agent_done()
        await c.say("אני שוקלת להתחיל להתאמן באופן קבוע")
        await c.wait(0.9)                                  # הסוכן כבר חושב על תשובה
        await c.say("אחרי הרבה שנים שלא עשיתי כלום")
        await c.agent_done()
        c.session.hangup()
    c = studio("יופי של החלטה.", "אז הגיע הזמן לחזור לעצמך.", llm_delay=1.5).play(customer)
    assert c.customer == ["אני שוקלת להתחיל להתאמן באופן קבוע אחרי הרבה שנים שלא עשיתי כלום"]
    assert len([t for t in c.store.call(c.conv.id)["turns"] if t["role"] == "customer"]) == 1


def test_action_already_taken_is_not_undone(studio):
    async def customer(c):
        await c.agent_done()
        await c.say("בואי נקבע שיעור ניסיון")
        await c.agent_done()
        c.mouth.took = 2.0                                 # ההקראה מתעכבת, והלקוח מוסיף משהו
        await c.say("מחר בשמונה בבוקר")
        await c.wait(0.8)
        await c.say("אם זה אפשרי מבחינתכם")
        await c.agent_done()
        c.session.hangup()
    c = studio().play(customer)
    assert len(c.store.bookings("studio-liba")) == 1 and len(c.customer) == 3


def test_silent_line_ends_politely(studio):
    async def customer(c):
        await c.wait(999)
    c = studio().play(customer)
    assert "הקו נותק" in c.said[-1] and c.result["outcome"] == "no_answer" and c.result["reason"] == "השיחה הסתיימה"


def test_troubleshooting_gives_the_customer_time(isp):
    async def customer(c):
        await c.agent_done()
        await c.say("אין לי אינטרנט")
        await c.agent_done()
        await c.wait(20)                                   # הולך לבדוק את הנתב
        await c.say("הנורה אדומה")
        await c.agent_done()
        c.session.hangup()
    c = isp("זה באמת מתסכל.").play(customer)
    assert not any("שומעים אותי" in x or "הלו?" in x for x in c.said)


def test_one_more_question_after_goodbye(studio):
    async def customer(c):
        await c.agent_done()
        await c.say("תודה ביי")
        await c.agent_done()
        await c.wait(0.4)
        await c.say("רגע, עוד שאלה, יש לכם חניה?")
        await c.agent_done()
        await c.say("תודה ביי")
    c = studio().play(customer)
    assert any("חניון" in x for x in c.said) and c.conv.ended


def test_last_thanks_does_not_restart_the_call(studio):
    async def customer(c):
        await c.agent_done()
        await c.say("תודה ביי")
        await c.agent_done()
        await c.wait(0.3)
        await c.say("תודה רבה, גם לך")
    c = studio().play(customer)
    assert len(c.said) == 2 and c.result["reason"] == "השיחה הסתיימה"


def test_short_hello_does_not_cut_the_disclosure(studio):
    async def customer(c):
        await c.agent_talking()
        await c.wait(0.5)
        await c.say("הלו?", 0.5)
        await c.agent_done()
        c.session.hangup()
    c = studio().play(customer)
    assert "השיחה מוקלטת" in c.said[0]


def test_disclosure_is_repeated_when_the_opening_was_cut(studio):
    async def customer(c):
        await c.agent_talking()
        await c.wait(0.3)
        await c.say("היי, תגידי כמה עולה מנוי חודשי אצלכם?")
        await c.agent_done()
        c.session.hangup()
    c = studio().play(customer)
    assert "השיחה מוקלטת" in c.said[1] and "₪" in c.said[1]


def test_own_echo_is_not_an_interruption(studio):
    async def customer(c):
        c.line.echo = 5.0                                  # רמקול חזק: גם אחרי שהסוכן מנמיך את עצמו ההד נשמע כדיבור
        await c.agent_done()
        await c.wait(0.5)
        c.session.hangup()
    c = studio().play(customer)
    assert not c.line.of("cut") and c.session._echoes >= 1 and c.customer == []


def test_filler_covers_a_slow_model(studio):
    async def customer(c):
        await c.agent_done()
        await c.say("אני שוקלת להתחיל להתאמן באופן קבוע אחרי הרבה זמן")
        await c.agent_done()
        c.session.hangup()
    slow = studio("איזה יופי של החלטה.", llm_delay=3.0).play(customer)
    fast = studio("איזה יופי של החלטה.", llm_delay=0.2).play(customer)
    fillers = ("הבנתי,", "אוקיי,", "כן,")
    assert any(t in fillers for t, *_ in slow.mouth.said) and not any(t in fillers for t, *_ in fast.mouth.said)
    assert slow.session.waits[0] < 1.6 and fast.session.waits[0] < 1.0
    timing = slow.line.of("timing")[0]
    assert timing["wait"] < timing["text"] < timing["answer"]
    assert slow.store.calls()[0]["answer_wait"] == timing["answer"]
    assert fast.line.of("timing")[0]["answer"] == fast.line.of("timing")[0]["wait"]


def test_outbound_waits_for_hello(studio):
    async def customer(c):
        await c.wait(1.0)
        assert not c.line.audio
        await c.say("הלו?", 0.4)
        await c.agent_done()
        c.session.hangup()
    c = studio(direction="outbound", phone="0501234567").play(customer)
    first = next(t for t, k, _ in c.line.events if k == "agent")
    assert 1.4 < first < 2.2 and c.customer == []


def test_outbound_speaks_if_nobody_says_hello(studio):
    async def customer(c):
        await c.agent_done()
        c.session.hangup()
    c = studio(direction="outbound").play(customer)
    assert 1.8 < next(t for t, k, _ in c.line.events if k == "agent") < 2.4


def test_voicemail_gets_a_short_message(studio):
    async def customer(c):
        await c.wait(0.4)
        await c.say("הגעתם לתא הקולי של אבי, השאירו הודעה אחרי הצליל")
    c = studio(direction="outbound", phone="0501234567").play(customer)
    assert c.result["outcome"] == "voicemail" and "ננסה שוב" in c.said[-1] and len(c.said) == 1


def test_typed_digits(studio):
    async def customer(c):
        await c.agent_done()
        await c.say("בואי נקבע מחר בשמונה בבוקר")
        await c.agent_done()
        await c.say("דנה")
        await c.agent_done()
        for d in "0541234567":
            c.session.digit(d)
            await c.wait(0.3)
        await c.agent_done()
        c.session.hangup()
    c = studio().play(customer)
    assert c.conv.state.phone == "0541234567" and "נכון?" in c.said[-1]


def test_failed_transcription_asks_again(studio):
    async def customer(c):
        await c.agent_done()
        c.stt.broken = True
        await c.say("כמה זה עולה?")
        await c.agent_done()
        c.stt.broken = False
        await c.say("כמה זה עולה?")
        await c.agent_done()
        c.session.hangup()
    c = studio().play(customer)
    assert "₪" in c.said[-1]


def test_long_story_is_transcribed_in_parts(studio):
    async def customer(c):
        await c.agent_done()
        for part in ("אז ככה, לפני כמה שנים התחלתי להתאמן ואז", "נולדו הילדים והכול נעצר כי", "לא היה לי זמן לשום דבר ועכשיו אני רוצה לחזור"):
            await c.say(part, 7.0)
            await c.wait(0.5)
        await c.agent_done()
        c.session.hangup()
    c = studio("כל הכבוד על ההחלטה.").play(customer)
    assert len(c.customer) == 1 and c.customer[0].startswith("אז ככה") and c.customer[0].endswith("לחזור")


def test_recording_and_private_phrases(studio, tmp_path):
    async def customer(c):
        await c.agent_done()
        await c.say("בואי נקבע מחר בשמונה בבוקר")
        await c.agent_done()
        await c.say("דנה כהן, אפס חמש ארבע שבע שמונה תשע אחת שתיים שלוש ארבע")
        await c.agent_done()
        c.session.hangup()
    c = studio(recording=tmp_path / "call").play(customer)
    saved = c.store.calls()[0]["recording"]
    assert saved and (tmp_path / "call.webm").exists() or (tmp_path / "call.wav").exists()
    kept = [t for t, _, keep, _ in c.mouth.said if keep]
    assert kept and not any("ארבע, שבע שמונה" in t or "דנה" in t for t in kept)


def test_a_customer_who_does_not_want_to_be_recorded_is_not(studio, tmp_path):
    async def customer(c):
        await c.agent_done()
        await c.say("אני לא רוצה שתקליטו אותי")
        await c.agent_done()
        c.session.hangup()
    c = studio(recording=tmp_path / "call").play(customer)
    assert not c.store.calls()[0]["recording"] and not list(tmp_path.glob("call*"))


def test_gender_from_words_beats_voice(studio):
    async def customer(c):
        await c.agent_done()
        c.conv.state.voice_gender = "m"
        await c.say("אני מתעניינת בשיעור ניסיון")
        await c.agent_done()
        c.session.hangup()
    c = studio().play(customer)
    assert c.conv.state.address == "f"


@pytest.mark.parametrize("answers", [True, False])
def test_transfer_to_a_person(isp, answers):
    async def customer(c):
        c.line.agent_answers = answers
        await c.agent_done()
        await c.say("אני רוצה לדבר עם נציג אנושי")
    call = isp(phone="0501234567")
    business = call.args[0]
    before, business.handoff = business.handoff, {"phone": "0312345678"}
    try:
        c = call.play(customer)
    finally:
        business.handoff = before
    assert c.line.of("transfer") == [{"to": "0312345678"}]
    tickets = c.store.tickets("galnet")
    if answers:
        assert c.result["outcome"] == "transferred" and "מעביר" in c.said[-1] and not tickets
    else:
        apology = next(x for x in c.said if "לא זמין" in x)
        assert "אפשר לעזור בינתיים" in apology and tickets[0]["phone"] == "0501234567" and c.result["outcome"] == "callback"


# ---- הקשבה כמו בן אדם

LONG = "יש לנו קבוצות קטנות של עד שמונה מתאמנים, מדריכות מוסמכות, ומכשירים חדשים שמתאימים לכל רמה."


def over(c, words, seconds, after=1.2):
    """הלקוח אומר משהו תוך כדי תשובה ארוכה של הסוכן."""
    async def customer(c):
        await c.agent_done()
        await c.say("אני שוקלת להתחיל להתאמן באופן קבוע אחרי הרבה זמן")
        await c.agent_talking()
        await c.wait(after)
        c.at = c.now
        await (c.say(words, seconds) if words else c.noise(seconds))
        await c.agent_done()
        c.end = c.now
        c.session.hangup()
    return c.play(customer)


@pytest.mark.parametrize("seconds", [0.3, 0.6, 0.8, 1.0])
@pytest.mark.parametrize("words", ["אהה", "כן כן", "אוקיי הבנתי", "בסדר"])
def test_the_agent_finishes_the_sentence_when_the_customer_only_listens(studio, words, seconds):
    c = over(studio(LONG), words, seconds)
    assert not c.line.of("cut") and len(c.customer) == 1 and c.said[1].startswith("יש לנו קבוצות קטנות")
    assert max(c.line.silences(c.at, c.end)) < seconds + 0.6           # עצר, הקשיב, והמשיך


@pytest.mark.parametrize("seconds", [0.4, 0.8, 2.0])
def test_noise_never_leaves_dead_air(studio, seconds):
    c = over(studio(LONG), "", seconds)
    assert not c.line.of("cut") and len(c.customer) == 1
    assert max(c.line.silences(c.at, c.end)) < seconds + 0.6


def test_a_real_interruption_still_stops_the_agent_fast(studio):
    c = over(studio(LONG), "רגע, אבל יש לכם חניה שם?", 1.6)
    first_silence = c.line.silences(c.at + 0.2, c.end, 0.3)[0]
    assert len(c.line.of("cut")) == 1 and c.said[1].endswith("...") and "חניון" in c.said[2]
    stopped = next(k * 0.02 for k in range(round((c.at + 0.1) / 0.02), round(c.end / 0.02)) if k not in c.line.heard)
    assert stopped - c.at < 0.75 and first_silence > 0.3


def test_a_short_word_can_also_stop_the_agent(studio):
    c = over(studio(LONG), "כמה?", 0.3)
    assert len(c.line.of("cut")) == 1 and len(c.customer) == 2


def test_murmur_over_a_retention_offer_is_not_consent(studio):
    async def customer(c):
        await c.agent_done()
        await c.say("אני רוצה לבטל את המנוי")
        await c.agent_done()
        await c.say("זה נהיה לי יקר מדי")
        await c.agent_talking()
        await c.wait(3.0)
        await c.say("כן, כן", 0.6)
        await c.agent_done()
        c.stage = c.conv.state.stage
        await c.say("כן", 0.3)
        await c.agent_done()
        c.session.hangup()
    c = studio("הבנתי.").play(customer)
    assert c.stage == "offer" and c.conv.state.outcome == "retained"      # ההסכמה נספרת רק אחרי שהשאלה נשמעה


def test_breathing_in_the_middle_of_a_story_is_not_the_end(studio):
    async def customer(c):
        await c.agent_done()
        await c.say("אני עובדת מהבית כבר שלוש שנים")
        await c.wait(0.65)
        c.spoke = len([1 for t, a in c.line.audio if t > c.now - 0.65 and abs(a).max() > 1e-3])
        await c.say("והגב שלי פשוט הרוס")
        await c.agent_done()
        c.session.hangup()
    c = studio("אז הגב תפוס.").play(customer)
    assert c.spoke == 0 and c.customer == ["אני עובדת מהבית כבר שלוש שנים והגב שלי פשוט הרוס"]


def test_long_story_gets_a_listening_sound(studio):
    async def customer(c):
        await c.agent_done()
        c.at = c.now
        for part in ("אז ככה, לפני כמה שנים התחלתי להתאמן ואז", "נולדו הילדים והכול נעצר כי", "לא היה לי זמן לשום דבר"):
            await c.say(part, 5.5)
            await c.wait(0.7)
        await c.agent_done()
        c.session.hangup()
    c = studio("כל הכבוד על ההחלטה.").play(customer)
    nods = [t for t, *_ in c.mouth.said if t in LINES["nod"]]
    assert 1 <= len(nods) <= 3 and len(c.customer) == 1 and not any("אהה" in x for x in c.said)


def test_uh_huh_is_an_answer_when_the_agent_waits_for_one(studio):
    async def customer(c):
        await c.agent_done()
        await c.say("כמה עולה שיעור ניסיון?")
        await c.agent_done()
        await c.wait(0.4)
        await c.say("אהה", 0.4)
        c.at = c.now
        await c.agent_talking()
        c.took = c.now - c.at
        c.session.hangup()
    c = studio("סבבה.").play(customer)
    assert c.customer[-1] == "אהה" and c.took < 0.95          # בלי ההשהיה של היסוס, 1.4 שניות


@pytest.mark.parametrize("delay", [3.0, 7.0])
def test_a_slow_model_never_means_a_long_silence(studio, delay):
    async def customer(c):
        await c.agent_done()
        await c.say(said)
        c.at = c.now
        await c.agent_done()
        c.end = c.now
        c.session.hangup()
    # שאלה שרק המודל יכול לענות עליה: ממלאים את הזמן ומחכים לו
    said = "תגידי, יש אצלכם גם ריקוד לילדים בשעות אחר הצהריים?"
    c = studio("ריקוד לילדים אין אצלנו.", llm_delay=delay).play(customer)
    assert max(c.line.silences(c.at, c.end)) < 2.9 and any("ריקוד לילדים אין" in x for x in c.said)
    # תגובה למה שהלקוח סיפר: נחמד שיש, אבל לא מחכים לה. ממשיכים בשאלה הבאה
    said = "אני שוקלת להתחיל להתאמן באופן קבוע אחרי הרבה זמן"
    c = studio("איזה יופי של החלטה.", llm_delay=delay).play(customer)
    assert max(c.line.silences(c.at, c.end)) < 2.0 and c.said[-1].endswith("?") and not any("איזה יופי" in x for x in c.said)


def test_silence_after_the_agent_left_room_is_filled_gently(studio):
    async def customer(c):
        await c.agent_done()
        c.conv.last_plan = Plan(scripted="אנחנו עובדים בקבוצות קטנות.", open=True)
        c.conv.state.mode, c.conv.state.stage = "sales", "match"
        await c.wait(0.1)
        c.at = c.now
        await c.agent_talking()
        c.took = c.now - c.at
        c.session.hangup()
    c = studio().play(customer)
    assert 1.5 < c.took < 2.4 and c.said[-1].endswith("?") and "שומעים" not in c.said[-1]


def test_slower_and_louder_are_really_heard(studio):
    """"תדברי לאט וחזק יותר" משנה את הקול עצמו, ולא רק את המילים."""
    async def customer(c):
        await c.agent_done()
        await c.say("כמה זה עולה?")
        await c.agent_done()
        await c.say("תדברי יותר לאט")
        await c.agent_done()
        await c.say("אפשר לדבר יותר חזק?")
        await c.agent_done()
    c = studio().play(customer)
    speeds = [speed for text, _, _, speed in c.mouth.said if "שקל" in text]
    assert speeds[0] > speeds[-1] and c.session.conv.state.loud > 1


def test_continuous_speech_starts_stt_before_silence(studio):
    async def customer(c):
        await c.agent_done()
        await c.say("אני רוצה לשאול על המחיר", 35)
        assert c.stt.calls == 2
        assert len(c.session.ear.audio()) < 14 * 16000
        assert not c.customer
        await c.agent_done()
        c.session.hangup()

    c = studio().play(customer)
    assert len(c.customer) == 1


def test_failed_chunk_does_not_leave_a_cancel_command(studio):
    """"אני לא רוצה … לבטל את המנוי, החלטתי": חסר החלק שבאמצע, אז שום דבר לא מתבטל."""
    async def customer(c):
        await c.agent_done()
        c.stt.broken = True
        await c.say("אני לא רוצה", 15)
        c.stt.broken = False
        await c.say("תבטלו לי את המנוי, החלטתי סופית", 2)
        await c.agent_done()
        assert c.customer[0].startswith("…") and not c.conv.state.did("cancel")
        await c.say("תבטלו לי את המנוי, החלטתי סופית")
        await c.agent_done()
        c.session.hangup()

    c = studio().play(customer)
    assert c.conv.state.did("cancel") and says(c.said[1], "not_heard_part")


def test_noise_in_the_middle_of_a_story_does_not_lose_the_story(studio):
    """משאית עברה באמצע הסיפור. בן אדם עונה על מה ששמע, ולא אומר "לא שמעתי, אפשר לחזור?"."""
    async def customer(c):
        await c.agent_done()
        await c.say("כבר שנה שכואב לי הגב מהעבודה מול המחשב", 14)
        c.stt.broken = True
        await c.say("ניסיתי כל מיני דברים", 9)
        await c.wait(0.1)
        c.stt.broken = False
        await c.say("ורציתי לדעת כמה עולה אצלכם", 7)
        await c.agent_done()
        c.session.hangup()

    c = studio().play(customer)
    assert len(c.customer) == 1 and "כואב לי הגב" in c.customer[0] and "כמה עולה" in c.customer[0]
    assert "60" in c.said[-1] and "שמעתי טוב" not in c.said[-1]


def test_a_transcriber_that_lags_only_makes_us_later(studio):
    """מחשב איטי שמתמלל חלק בעשר שניות: שום מילה לא הולכת לאיבוד, והלקוח שומע "אהה" ולא דממה."""
    async def customer(c):
        await c.agent_done()
        c.stt.took = 10
        await c.say("כבר שנה שכואב לי הגב מהעבודה מול המחשב", 28)
        await c.say("ורציתי לדעת כמה עולה אצלכם", 2)
        c.end = c.now
        await c.agent_done()
        c.session.hangup()

    c = studio().play(customer)
    assert len(c.customer) == 1 and "כואב לי הגב" in c.customer[0] and "כמה עולה" in c.customer[0] and "60" in c.said[-1]
    assert any(t in LINES["nod"] for t, *_ in c.mouth.said)


def test_a_momentary_failure_is_not_the_customers_problem(studio):
    async def customer(c):
        await c.agent_done()
        real, c.fails = c.stt.transcribe, 1

        async def once(audio, hint=""):
            if c.fails:
                c.fails -= 1
                raise RuntimeError("רגע")
            return await real(audio, hint)
        c.stt.transcribe = once
        await c.say("כמה זה עולה?")
        await c.agent_done()
        c.session.hangup()

    c = studio().play(customer)
    assert c.customer == ["כמה זה עולה?"]
