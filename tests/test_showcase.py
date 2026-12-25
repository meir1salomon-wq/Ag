"""Local voice-agent demo. Exercise the same hearing and rewind path as the microphone."""

from contextlib import closing

import pytest

from sochen.lite import demo
from sochen.store import Store


@pytest.fixture
def call():
    with closing(Store()) as store:
        c = demo("voice", store)
        c.strict = True
        c.opening()
        yield c
        assert not c.state.actions and not c.state.basket and not c.transfer
        assert not any(c.requests.values()) and not store.tickets()


async def say(c, words):
    heard = c.hear(words)
    return " ".join([part.text async for part in c.reply(heard)])


async def test_second_hp_transcript_including_repeats(call):
    turns = [
        ("כן, מדהים, עוד כולל לנסות שיחה", "אוזניות"),
        ("כן, אני אשמח שתדגים לי", "שקט"),
        ("שקט לנסות", "399"),
        ("שקט נסיעות", "רעש הרקע"),
        ("לא זה יקר לי מאוד", "תקציב"),
        ("25 שקל 25 שקל", "249"),
        ("25 שקלים", "אין לנו"),
        ("תכולה להתנהג כמו עסק אחר", "פילאטיס"),
    ]
    for words, expected in turns:
        assert expected in await say(call, words)
    assert call.state.budget is None
    assert "גבעתיים" in await say(call, "איפה אתם נמצאים")
    assert "60" in await say(call, "פעם ראשונה")
    assert "לא קבענו" in await say(call, "עדיף בערב")
    await call.finish()


@pytest.mark.parametrize("reply,price", [
    ("שקט", "399"), ("מה שחשוב לי זה שקט", "399"), ("שקט בבקשה", "399"),
    ("האופציה השנייה", "399"), ("לא שיחות, שקט", "399"),
    ("שיחות ברורות", "249"), ("לא שקט, שיחות", "249"), ("הראשונה", "249"),
])
async def test_answer_with_one_of_the_spoken_options(call, reply, price):
    assert "נסיעות" in await say(call, "כן בטח")
    assert price in await say(call, reply)


@pytest.mark.parametrize("words", ["כן אבל לא עכשיו", "כן אבל בלי הדגמה", "לא תודה", "אל תדגימי"])
async def test_negative_cannot_start_a_sale(call, words):
    assert "אוזניות" not in await say(call, words)
    assert call.state.stage == "open"


@pytest.mark.parametrize("amount", [
    "25 שקל 25 שקל", "25 25", "עשרים וחמישה שקלים עשרים וחמישה שקלים", "25 ₪", "25 ש״ח", "25 שקלים עשרים וחמישה שקלים",
])
async def test_echoes_are_a_single_budget_only_inside_the_shop(call, amount):
    await say(call, "כן")
    await say(call, "שקט")
    await say(call, "יקר לי מדי")
    assert "249" in await say(call, amount)
    assert call.state.budget == 25
    assert "בחרנו" not in await say(call, "כן")


async def test_budget_clarification_respects_preference_and_interruption(call):
    await say(call, "כן")
    assert "399" in await say(call, "שקט")
    assert "150" in await say(call, "לא זה יקר")
    assert "מקסימלי" in await say(call, "250 שקל או 350 שקל")
    assert call.state.budget is None
    assert "לשנה" in await say(call, "יש אחריות?")
    assert "בלי סינון" in await say(call, "שלוש מאות")
    assert "פילאטיס" in await say(call, "עסק אחר")
    assert call.rewind() == "עסק אחר"
    assert call.state.budget == 300 and call.state.stage == "office"
    assert "מעבר לתקציב" in await say(call, "אני רוצה שקט")
    assert "בחרנו" not in await say(call, "כן")
    assert "399" in await say(call, "אפשר עד 400 שקל")
    assert "399" in await say(call, "כן")


async def test_no_guessing_when_both_options_or_a_pause(call):
    await say(call, "כן")
    for words in ["כן", "גם שקט וגם שיחות", "תהיי בשקט", "לא רוצה שקט"]:
        reply = await say(call, words)
        assert "249" not in reply and "399" not in reply
        assert call.state.stage == "needs"
    assert "249" in await say(call, "שיחות")
    assert "אלחוטי" in await say(call, "בלי כבל")
    assert "399" in await say(call, "כן")


async def test_change_business_by_voice_and_return(call):
    assert "399" in await say(call, "כן, אני רוצה שקט בנסיעות")
    assert "פילאטיס" in await say(call, "לא אוזניות, תעברי לסטודיו לפילאטיס")
    assert "420" in await say(call, "פעמיים בשבוע")
    assert "מסעדה" in await say(call, "בואי ננסה עסק אחר")
    assert "89" in await say(call, "כמה עולה ארוחה עסקית")
    assert "178" in await say(call, "לזוג")
    assert "לא הוזמן" in await say(call, "לשלושה")
    assert "אוזניות" in await say(call, "חזרה לאוזניות")
    assert "מסעדה" in await say(call, "תדגימי לי מסעדה")
    assert "לבדוק" in await say(call, "יש מנות בלי גלוטן")
    await say(call, "לא תודה")
    assert call.ended


async def test_recognition_context_follows_switch_and_rewind(call):
    from sochen.lite import DemoListener

    class Probe:
        async def transcribe(self, audio, hint):
            assert audio is marker
            return hint

    marker = object()
    listener = DemoListener(Probe(), call)
    assert "כישורים" in await listener.transcribe(marker)
    await say(call, "כן")
    shop = await listener.transcribe(marker)
    assert "שקט" in shop and "עסק אחר" in shop
    await say(call, "עסק אחר")
    assert "שיעור ניסיון" in await listener.transcribe(marker)
    call.rewind()
    assert await listener.transcribe(marker) == shop
    await say(call, "תדגימי מסעדה")
    assert "טעימות" in await listener.transcribe(marker)


async def test_a_budget_can_arrive_before_the_question_finishes(call):
    await say(call, "כן")
    await say(call, "שקט")
    await say(call, "לא זה יקר לי")
    first = call.rewind()
    assert "249" in await say(call, first + " 25 שקל 25 שקל")
    assert call.state.budget == 25
    assert "פילאטיס" not in await say(call, "לא רוצה עסק אחר")
