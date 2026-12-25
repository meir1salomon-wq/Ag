"""ההדגמה: "בוא נעשה ניסיון, אני לקוח".

זה הרגע שבו בעל עסק מחליט. במקום שמודל השפה ישחק נציג וימציא, עולה כאן סוכן אמיתי של עסק מאותו סוג, עם מחירים ושעות לדוגמה:
אותו מנוע מכירה שיעבוד אצלו, שמברר, ממליץ, קובע תור ומתמודד עם "יקר לי". דבר ממה שקורה בהדגמה לא נרשם בעסק האמיתי.
"""

from __future__ import annotations

import logging
import tempfile
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from typing import Any

from ..kinds import Kind, kinds
from ..hebrew.patterns import rx
from .business import Agent, Business, Product, load

log = logging.getLogger("sochen.stage")

HOURS = {d: "09:00-19:00" for d in ("ראשון", "שני", "שלישי", "רביעי", "חמישי")} | {"שישי": "09:00-13:00"}

# מה שדניאל אומר לפני ההדגמה ואחריה
CURTAIN_UP = "יאללה, מתחילים. המחירים והשעות כאן הם רק לדוגמה."
WHICH_SHOP = "בשמחה. איזה עסק יש לך? אני אענה כאילו התקשרת אליו."
CURTAIN = "וזהו, יצאתי מהתפקיד. אצלך זה יהיה עם המחירים והיומן שלך, ולא עם דוגמאות. אם זה נשמע לך טוב, איך קוראים לך?"
CURTAIN_KNOWN = "וזהו, יצאתי מהתפקיד. אצלך זה יהיה עם המחירים והיומן שלך, ולא עם דוגמאות. איך זה נשמע לך?"
STAGE_LINES = CURTAIN_UP, WHICH_SHOP, CURTAIN, CURTAIN_KNOWN

# מה לקוח כזה אומר, כדי ש"אני לקוח שרוצה לשפץ" יגיע לשיפוצניק גם כשעוד לא יודעים איזה עסק יש לו
_WANTS = {"שיפוצניק": rx(r"לשפץ|שיפוץ"), "מספרה": rx(r"להסתפר|תספורת|פן"), "אינסטלטור": rx(r"נזילה|סתימה|ביוב|דוד(?: ה)?(?:חם|שמש)"), "חשמלאי": rx(r"קצר|חשמל"),
          "מוסך": rx(r"אוטו|רכב|טיפול לרכב"), "פיצרייה": rx(r"פיצה|פיצות"), "חברת הובלות": rx(r"לעבור דירה|מעביר(?:ה|ים)? דירה|מעבר דירה|להוביל"), "מסעדה": rx(r"שולחן"),
          "מאפייה": rx(r"עוגה|עוגת"), "חנות פרחים": rx(r"זר|זרים"), "מרפאת שיניים": rx(r"(?:כואבת לי )?(?:ה)?שן|שיניים"), "טכנאי מזגנים": rx(r"מזגן")}


def wanted(text: str) -> str:
    return next((name for name, m in _WANTS.items() if m.search(text)), "")


# איזה סוג עסק מוכן מתאים לכל עסק שדניאל מכיר (השמות מתוך hints.yaml)
KINDS = {"פיצרייה": "shop", "מסעדה": "restaurant", "מאפייה": "bakery", "מספרה": "hair", "מכון יופי": "beauty", "מוסך": "garage", "חשמלאי": "home",
         "אינסטלטור": "home", "טכנאי מזגנים": "home", "שיפוצניק": "home", "מרפאה": "clinic", "מרפאת שיניים": "dental", "וטרינר": "vet", "חנות": "shop",
         "חנות פרחים": "bakery", "משרד עורכי דין": "office", "משרד רואי חשבון": "office", "סוכנות ביטוח": "insurance", "משרד תיווך": "realestate",
         "סטודיו": "studio", "חוגים ושיעורים": "courses", "אולם אירועים": "events", "צימר": "lodging", "חברת ניקיון": "cleaning", "חברת הובלות": "moving",
         "חברת תוכנה": "software", "משרד שיווק": "office", "אדריכלות ועיצוב פנים": "home"}

# איך עונים שם לטלפון, כשזה לא השם של הענף
SHOWN = {"שיפוצניק": "שיפוצי הבית", "חשמלאי": "שירותי חשמל", "אינסטלטור": "שירותי אינסטלציה", "טכנאי מזגנים": "שירות מזגנים", "וטרינר": "המרפאה הווטרינרית",
         "אולם אירועים": "גן האירועים", "חוגים ושיעורים": "מרכז החוגים", "אדריכלות ועיצוב פנים": "משרד האדריכלים", "מוסך": "המוסך", "מספרה": "המספרה", "פיצרייה": "הפיצרייה",
         "מסעדה": "המסעדה", "מאפייה": "המאפייה", "מכון יופי": "מכון היופי", "מרפאה": "המרפאה", "מרפאת שיניים": "מרפאת השיניים", "חנות פרחים": "חנות הפרחים",
         "סוכנות ביטוח": "סוכנות הביטוח", "סטודיו": "הסטודיו", "צימר": "הצימר", "חנות": ""}

# עסק שהסוג המוכן קרוב אליו, אבל מוכר משהו אחר
OWN: dict[str, dict[str, Any]] = {
    "פיצרייה": {
        "pitch": "יש לנו פיצות בתנור אבן, סלטים ושתייה, ומשלוח בעיר תוך ארבעים דקות.",
        "discovery": ["איזה גודל, אישית או משפחתית?", "ואילו תוספות לשים?"],
        "products": [Product("family", "פיצה משפחתית", 65, details="שמונה משולשים, תוספת אחת כלולה.", fits="לשניים או שלושה אנשים", match=["משפחתית", "משפחתיות", "גדולה"]),
                     Product("personal", "פיצה אישית", 38, details="ארבעה משולשים.", match=["אישית", "קטנה"]),
                     Product("salad", "סלט יווני", 42, details="עם פטה וזיתים.", match=["סלט"], addon=True)],
        "faq": [("כמה זמן לוקח המשלוח? תוך כמה זמן זה מגיע?", "ארבעים דקות בערך, ובשישי בערב קצת יותר."), ("עד איזו שעה אתם פתוחים?", "עד אחת עשרה בלילה."),
                ("יש בלי גלוטן? יש טבעוני?", "יש בצק בלי גלוטן וגבינה טבעונית, בתוספת עשרה שקלים.")]},
    # חנות של מה? לא יודעים, אז לא ממציאים לה סחורה
    "חנות": {"goal": "lead", "products": [], "arguments": {},
             "faq": [("כמה זה עולה? מה המחיר? כמה עולה? באיזה מחיר?", "כאן בהדגמה אין לי מחירון. אצלך הייתי אומר עכשיו את המחיר המדויק.")], "pitch": "אפשר לשאול אותי על כל מוצר, ואני רושם מה צריך ובודק עם הצוות.", "discovery": ["מה בדיוק חיפשת?", "ולמתי צריך את זה?"]},
    "שיפוצניק": {
        "category": "שיפוצים",
        "pitch": "אנחנו עושים שיפוצים מלאים, מטבחים וחדרי רחצה, עם מנהל עבודה אחד שאחראי מההתחלה ועד הניקיון.",
        "discovery": ["מה רוצים לשפץ, דירה שלמה או חדר מסוים?", "באיזו עיר זה?", "ומתי היית רוצה להתחיל?"],
        "products": [Product("visit", "ביקור והצעת מחיר", 0, details="מנהל העבודה מגיע, מודד, ומחזיר הצעה כתובה תוך יומיים.", fits="לכל שיפוץ")],
        "problems": [], "modes": ["sales"],
        "faq": [("כמה זה עולה? מה המחיר לשיפוץ?", "זה תלוי במצב הדירה ובחומרים, ולכן באים לראות קודם. הביקור וההצעה בלי תשלום."), ("כמה זמן זה לוקח?", "חדר רחצה בערך שבועיים, ודירה שלמה בין חודשיים לשלושה.")]},
    "אדריכלות ועיצוב פנים": {
        "category": "אדריכלות ועיצוב פנים",
        "pitch": "אנחנו מתכננים דירות ובתים, מהתוכנית הראשונה ועד הפיקוח על הקבלן.",
        "discovery": ["זו דירה או בית, וכמה מטרים בערך?", "באיזו עיר זה?", "ומתי היית רוצה להתחיל?"],
        "products": [Product("meet", "פגישת היכרות", 0, details="שעה עם האדריכל, עם תוכניות אם יש, ובסוף יודעים מה אפשר לעשות ובכמה.", fits="לכל פרויקט")],
        "problems": [], "modes": ["sales"],
        "faq": [("כמה זה עולה? מה המחיר למטר?", "המחיר נקבע לפי הגודל וכמה ליווי צריך, ומקבלים אותו כתוב אחרי פגישת ההיכרות, שהיא בלי תשלום."), ("כמה זמן לוקח התכנון?", "תכנון של דירה לוקח בדרך כלל חודש עד חודשיים.")]},
    "חנות פרחים": {
        "category": "חנות פרחים",
        "pitch": "אנחנו חנות פרחים שכונתית, עם זרים שנשזרים באותו יום ומשלוחים בעיר.",
        "discovery": ["לאיזה אירוע הזר?", "ולאיזה יום צריך אותו?"],
        "products": [Product("season", "זר עונתי", 150, details="פרחים טריים של העונה, עם כרטיס ברכה.", fits="לכל מתנה", match=["יום הולדת", "מתנה", "אישה"]),
                     Product("roses", "זר ורדים", 220, details="עשרים ורדים, עם ברכה כתובה.", match=["ורדים", "יום נישואין", "אהבה", "יום האהבה"])],
        "faq": [("אפשר משלוח היום?", "כן, אם מזמינים עד שתיים בצוהריים.")]},
}


def _example(card: dict, k: Kind) -> dict:
    """מה שבעל עסק היה עונה בשאלון: הדוגמה שמופיעה מתחת לשאלה."""
    match card["id"]:
        case "agent":
            return {"agent.name": "דניאל", "agent.voice": "daniel"}
        case "place":
            return {"area": k.area, "a": k.address}
        case "delivery":
            return {"ships": True, "fee": 30, "a": k.shipping}
        case "services":
            return {"products": [{**s, "on": True} for s in k.services]}
        case "hours":
            return {"calendar.hours": k.hours or HOURS, "calendar.capacity": k.capacity.get("eg"), "calendar.cancel_hours": 24}
        case "problems":
            return {"ids": [o[0] for o in card["fields"][0]["options"]]}
        case "person":
            return {}
    return {card["fields"][0]["key"]: card["eg"]}


@lru_cache(4)
def _filled(key: str) -> Business:
    from ..server import editing, interview
    with tempfile.TemporaryDirectory(prefix="sochen-demo-") as folder:
        root = Path(folder)
        bid = editing.create(root, "", "העסק", "", key, "שירות" if key == "other" else "")
        data = editing.values(root, bid)
        for card in interview.cards(load(root / bid), data):
            data = interview.answer(data, card["id"], _example(card, kinds()[key]))
        editing.save_values(root, bid, data)
        return load(root / bid)


def stand_in(trade: str, agent: Agent) -> Business:
    """העסק של ההדגמה: מהסוג של ``trade``, ובשם ובקול של מי שמדבר עכשיו."""
    b = _filled(KINDS.get(trade, "other"))
    own = dict(OWN.get(trade, {}))
    name = SHOWN.get(trade, trade)
    return replace(b, id="demo", name=name or "העסק", agent=agent, compliance={**b.compliance, "recording": False}, handoff={}, webhook="", path=None,
                   lines={**b.lines, "greeting_inbound": [f"שלום, {name + ', ' if name else ''}מדבר $agent. איך אפשר לעזור?"]}, **own)
