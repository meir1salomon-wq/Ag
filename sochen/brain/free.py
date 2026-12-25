"""שיחה חופשית: המודל מדבר, והקוד רק שומר עליו.

כאן אין משפטים מוכנים. המודל שומע את האדם ועונה במילים שלו, על כל נושא. הקוד עושה רק מה שאסור לטעות בו:
רושם שם וטלפון וחוזר עליהם, חוסם מחיר שהומצא, מסתיר מספר כרטיס, ויודע מתי נפרדים.

המודל רץ בלי כרטיס מסך, ולכן ההנחיות והשיחה רק מתארכות ואף פעם לא משתנות: את מה שכבר קרא הוא לא קורא שוב.
"""

from __future__ import annotations

import contextlib
import logging
import re
import sqlite3
from collections.abc import AsyncIterator
from functools import lru_cache
from pathlib import Path

from ..hebrew import gender as gender_mod
from ..hebrew.numbers import MASC, spell_digits
from ..hebrew.parse import find_phone, partial_digits
from ..hebrew.patterns import rx
from ..hebrew.register import colloquial
from ..hebrew.sentences import SentenceStream
from ..hebrew.speech import clean, resolve_gender_slashes
from . import signals
from .business import Business, fill
from .conversation import _CARD, _LABEL, _SUMMARY, Conversation, Say, _asks
from .ideas import _THERE, Ideas
from .llm import LLMError
from .plan import Plan
from .wiki import Wiki, everyday, question_words, stem, stems

log = logging.getLogger("sochen.free")

_ACT = rx(r"(?:נגיד |בוא נגיד |תחשוב )?(?:ש)?אני (?:ה)?לקוחה?(?: שלך| שמתקשרת?| עכשיו)?(?! של(?:כם|ך) כבר)|ת(?:היה|היי|הי) (?:עכשיו )?(?:ה)?(?:נציגה?|מזכירה?|פקידה?|מוכרת?)|"
          r"(?:בוא|בואי|אפשר|רוצה|יאללה) (?:נעשה |לעשות |עכשיו )*(?:ניסיון|נ?נסה|לנסות|סימולציה|נבדוק|לבדוק|הדגמה|דוגמה)(?: אותך)?|תעשה כאילו|תדגים|משחק תפקידים|אני מתקשרת? (?:אליך|לעסק|להזמין)")
_STOP = rx(r"(?:טוב |אוקיי |סבבה )*(?:הבנתי|קיבלתי) (?:את )?(?:ה)?(?:רעיון|פואנטה|עיקרון)|(?:סוף|נגמר|מספיק|די|נעצור|עצור|תעצור|תפסיק)(?: עם)? (?:ה)?(?:משחק|סימולציה|ניסיון|הדגמה)|תחזור לעצמך|"
           r"(?:אתה|זה) (?:לא רע|טוב|מעולה|אדיר|מדהים|יפה)|זרמת|לא רע|כל הכבוד|מה (?:עושים )?(?:עכשיו|הלאה)|איך (?:מתקדמים|ממשיכים|מתחילים)|(?:כמה|מה) (?:אתה|השירות) (?:עולה|עושה)|(?:נחזור|חזרה) ל(?:עניין|נושא)|יצאתי מהתפקיד")
_NEEDS = re.compile(r"לקוחה?[^:.!?]*[:.,!?] *(?:(?:שלום|היי|הלו)[,. ]*)?([א-ת]+ [א-ת]+.*)")      # "אני לקוח: יש לי קצר בבית"
_CHOOSE = rx(r"עדיף|יותר (?:טוב|יפה|כיף|טעים)|מה דעתך|מה (?:אתה|את) (?:חושבת?|אומרת?|מעדיפה?|אוהבת?)|לדעתך|בעיניך")
_ASKS = re.compile(r"(?<![א-ת])ו?(?:[בש]?מה|מי|למה|מדוע|איך|מתי|איפה|היכן|[במ]?כמה|מאיפה|איזה|איזו|אילו|האם|תסבירי?|ספרי? לי על|תספרי? לי על|שמעת על|מכירה? את)(?![א-ת])")
_TO_ME = re.compile(r"(?<![א-ת])(?:אתה|את(?= [א-ת]+ת(?![א-ת]))|אתם|אצלך|אצלכם|שלך|שלכם|דעתך|בעיניך|אותך|אותי|לדעתך|אני|שלי|שלנו|אצלי|לי(?! (?:מה|מי|על|איך|למה)))(?![א-ת])")
_KNOW = re.compile(r"(?:אתה|את) (?:יודעת?|מכירה?)|שמעת על|(?:תגידי?|תסבירי?|ספרי?|תספרי?) לי")
_PRONOUN = re.compile(r"(?<![א-ת])ו?(?:הוא|היא|הם|הן|שם|זה|שלו|שלה|אותו|אותה)(?![א-ת])")
_MORE = rx(r"עוד (?:אחד|אחת|משהו|פעם)|תמשיך|יש לך עוד|(?:אחד|אחת) אחרת?")
_LEAVE_ME = rx(r"אל ת(?:תקשרו?|חזרו?|חייגו?)(?: אליי| אלי| יותר| שוב)?")
_PLACE = r"(?:עסק|חבר[הת]|משרד|חנות|מפעל|סטודיו|מכון|קליניק[הת]|רשת|מעבד[הת]|גן|סוכנות|שירות|סוכנת?|בית|מרכז|אתר|דוכן|משק|חווה|חוות|יקב|מאפיי[הת]|מסעד[הת])"
_BUSINESS = re.compile(rf"(?:(?:יש לי|יש לנו|אנחנו) (?={_PLACE}(?![א-ת]))|אני (?:מנהלת?|הבעלים של|בעלים של|בעלת?|פותחת?|מפעילה?|עוסקת? ב|מתעסקת? ב|מגדלת?|מייצרת?|מוכרת?) ?|העסק שלי(?: הוא| זה)? )"
                       r"((?!כבר|לך|זמן|שאלה|בעיה|עוד|רק|לא|היום|אותך|אותו)[א-ת\"' ]{3,40}?)(?:[,.!?]|$| ש(?!ל )| ו| ב(?=[א-ת]{3}))")
_MINE = re.compile(r"(?<![א-ת])(?:יש לי|יש לנו|אני|אנחנו|שלי|שלנו|(?:ה|ב|ל)?עסק|עובדת?|מתעסקת?)(?![א-ת])")
_OTHERS = rx(r"(?:חבר|חברה|אח|אחות|דוד|דודה|שכן|שכנה|אבא|אמא|בן דוד|מכר|לקוח)(?: שלי| טוב)? (?:עם|שיש|שעובד|יש)|הייתי|הלכתי|אכלתי|הזמנתי")
_OWNER = re.compile(r"(?<![א-ת])(?:אני|יש לי|יש לנו|העסק שלי)(?![א-ת])")
# המשפט חוזר על הרגש של האדם במקום לענות לו. בלי הפתיחה הזאת התשובה עצמה מתחילה מיד
_HOLLOW = re.compile(r"^(?:אוקיי, |אז |כן, )?(?:(?:אני )?(?:מבינ?ה?|מבין)(?: (?:ש|את|לגמרי|אותך|למה)[^,.!?]*)?|הבנתי(?: אותך)?|בהחלט|מצוין|אני (?:שומעת?|רואה) ש[^,.!?]*|(?:אני )?מצטערת? לשמוע[^,.!?]*|תודה (?:על|ש)[^,.!?]*)[,.!]+\s*")
_READY = re.compile(r"^(?:אוקיי, |סבבה, |בסדר, )?(?:אני מוכן|אני מתחיל|תתחיל|בוא נתחיל|יאללה|מתחילים)[^א-ת]*(?:תתחיל)?[^א-ת]*$")       # "אוקיי, אני מוכן. תתחיל." במקום פשוט להתחיל
_NOTHING = re.compile(r"^(?:(?:אוקיי|הבנתי|(?:אני )?מבין|אני מבינה|בסדר|ברור)[,. ]*)+$")
_LINK_WORD = re.compile(r"^(?:אבל|אז|ו(?=אני|זה))\s*")
_ASIDE = re.compile(r"[\[(*][^\])*]*[\])*]?|[\])*_#]")
_PRICE = re.compile(r"₪|ש\"ח|שקל|אחוז|%|דולר|יורו")
_BYE = {"bye", "leaving"}
SLOW = 8.0                # חלקי מילה בשנייה. מתחת לזה הדיבור משיג את הכתיבה, ונשמעים חורים באמצע התשובה
_DIGITS = re.compile(r"\d[\d\- ]{6,}\d")


class FreeConversation(Conversation):
    def __init__(self, business: Business, *args, knowledge: Wiki | None = None, **kw):
        super().__init__(business, *args, **kw)
        self.knowledge, self._about, self._facts = knowledge, "", ""     # הספר, הערך האחרון שדיברנו עליו, וכל העובדות שניתנו בשיחה
        folder = Path(business.path or ".")
        self.ideas = _ideas(folder / "hints.yaml")
        self.state.mode = "sales"
        self._raw = self._asked_for = ""     # מה המודל כתב עכשיו, ועל מה היה הרעיון האחרון ("עוד אחד!")

    def _misplaced(self, sentence: str, text: str) -> bool:
        """מודל קטן מעתיק לפעמים דוגמה מההנחיות גם כשהיא לא קשורה. אם שאלו משהו דומה לשאלה שבדוגמה, זה בסדר."""
        said, asked = set(stems(sentence)), set(stems(text))
        return len(said) >= 4 and any(len(said & answer) >= 0.75 * len(said) and not asked & ask for ask, answer in _examples(Path(self.b.path or ".") / "examples.txt"))

    # ---- מה המודל קורא

    @property
    def system(self) -> dict:
        if self._system is None:
            self._system = {"role": "system", "content": talk_prompt(self.b)}
        return self._system

    def _messages(self, note: str = "") -> list[dict]:
        old = -(-max(0, len(self.history) - 40) // 20) * 20
        out = [{"role": m["role"], "content": m.get("raw") or m["content"] + (f"\n[{m['hint']}]" if m.get("hint") else "")} for m in self.history[old:]]
        if note and out and out[-1]["role"] == "user":
            out[-1]["content"] += f"\n[{note}]"
        if out and out[0]["role"] == "assistant":
            out.insert(0, {"role": "user", "content": "הלו?"})
        return [self.system, *out]

    def _hint(self, text: str, sig: set[str]) -> str:
        """התזכורת לתור הזה: מי הוא, האם אנחנו באמצע הדגמה, ורעיון אחד לתשובה."""
        s, bits = self.state, []
        trade = self.ideas.trade(text) if _MINE.search(text) or len(text.split()) <= 4 and not _ASKS.search(text) else None
        new = None
        if trade and trade.name != s.trade and (not s.trade or not s.acting and (_BUSINESS.search(text) or _OWNER.search(text))):
            new, s.trade = trade, trade.name
        elif not s.trade and (m := _BUSINESS.search(text)):
            s.trade = m[1].strip()
            bits.append(f"העסק שלו: {s.trade}. לתת דוגמה של שיחה אחת שמגיעה דווקא לעסק כזה")
        if new:
            bits.append(f"יש לו {new.name}. לומר לו משהו כמו: \"{new.life}. {_THERE[s.turn % len(_THERE)]}\"")
        shop = next((t for t in self.ideas.trades if t.name == s.trade), None)
        if not s.acting and _ACT.search(text):
            s.acting = True
            place = s.trade or "העסק"
            rest = f"ואז לשאול רק דבר אחד מתוך: {shop.asks}" if shop else "ואז לשאול מה הוא צריך"
            greet = f"\"שלום, {place}, {self.b.agent.name} מדבר.\""
            need = _NEEDS.search(text)
            begin = f"הלקוח אמר: \"{need[1].strip()}\". לענות לו על זה, {rest}" if need else f"לענות עכשיו לטלפון כמו שעונים שם: {greet} {rest}"
            bits.append(f"מעכשיו אתה הנציג של {place}, והוא לקוח שמתקשר. {begin}")
        elif s.acting and _STOP.search(text):
            s.acting = False
            bits.append(f"ההדגמה נגמרה, ואתה שוב {self.b.agent.name} שמדבר עם בעל העסק. " + ("לומר במשפט מה הלקוחות שלו ירוויחו מזה" if s.phone else "\"מפה זה פשוט: תן לי שם וטלפון, והצוות חוזר אליך לסגור פרטים.\""))
        elif s.acting:
            bits.append(f"אתה עדיין הנציג של {s.trade or 'העסק שלו'}, והוא הלקוח. לענות על מה שאמר ולהתקדם: {shop.asks if shop else 'מה הוא צריך, מתי, ואיך חוזרים אליו'}. מה שלא ידוע, בעל העסק ישלים")
        if not bits and not s.acting and (fact := self._fact(text)):
            bits.append(fact)
        elif not bits or new:
            if idea := self.ideas.find(self._asked_for if _MORE.search(text) and self._asked_for else text, s.acting, s.tries):
                if not _MORE.search(text):
                    self._asked_for = text
                bits.append(idea)
            elif not bits and not s.acting and _CHOOSE.search(text):
                bits.append("לבחור צד ולומר אותו מיד, ואז סיבה אחת טובה ומוחשית. בלי \"תלוי\" ובלי \"אני לא יודע\"")
            elif not bits and not s.acting and _ASKS.search(text) and not _TO_ME.search(text):
                bits.append("לענות על השאלה עצמה, ישר. אם אתה לא בטוח בתשובה, לומר בחיוך שאת זה אתה לא יודע, ולא לנחש")
        hint = ". ".join(bits)
        return re.sub("שם וטלפון", "מספר טלפון", hint) if s.name else hint       # את השם כבר אמר

    def _fact(self, text: str) -> str:
        """שאלת ידע: מה שכתוב עליה, כדי שהמודל לא ינחש. שאלה עליו או על השירות היא לא שאלת ידע."""
        if not _ASKS.search(text) or _TO_ME.search(text) and not _KNOW.search(text):
            return ""
        found = everyday(text)
        if not found and not self.ideas.about_me(text) and self.knowledge:
            try:
                more = self._about and _PRONOUN.search(text) and len(text.split()) <= 7      # "ומתי היא נולדה?"
                fact = (self.knowledge.find(f"{self._about} {text}", 0.9) if more else None) or self.knowledge.find(text)
            except sqlite3.Error as e:
                log.warning("החיפוש בספר הידע נכשל: %s", e)
                fact = None
            if fact:
                self._about, found = re.sub(r" ?\(.*", "", fact.title), fact.text
        if not found:
            return ""
        self._facts += f" {found}"
        return f"הנה התשובה: \"{found}\" לענות ממנה, קצר ובמילים פשוטות, בלי דימויים. לא להוסיף עובדות שלא כתובות כאן"

    def polish(self, text: str) -> str:
        """עד שיודעים אם מדברים עם גבר או עם אישה פונים בלשון זכר. ניסוח שמתחמק מזה נשמע עקום כשהמודל מדבר חופשי."""
        text = colloquial(resolve_gender_slashes(_LABEL.sub("", clean(text)).strip().strip('"').strip(), self.state.address or MASC))
        return gender_mod.adapt_self(gender_mod.adapt(text, self.state.address or MASC), self.b.agent.gender)

    def _summary_request(self) -> list[dict]:
        """הסיכום נכתב כהמשך של השיחה עצמה, שהמודל כבר קרא. כך הוא לא קורא אותה שוב, ולא שוכח את ההנחיות לשיחה הבאה."""
        return [*self._messages(), {"role": "user", "content": f"[השיחה נגמרה. {_SUMMARY}]"}]

    # ---- תור

    async def _reply(self, text: str) -> AsyncIterator[Say]:
        if self.ended:
            return
        self._undo = (self.director.mark(), len(self.history), self.store.last_turn(self.id))
        text = _CARD.sub("[מספר כרטיס הוסתר]", " ".join(text.split()))
        masked = "[מספר כרטיס הוסתר]" in text
        entry = {"role": "user", "content": text}
        self.history.append(entry)
        fixed, raw = self._heard
        self._heard = "", ""
        self.store.add_turn(self.id, self._at(), "customer", text, {"heard": raw} if fixed and fixed in text else None)
        s, self._pending, self._quiet = self.state, [], 0
        s.turn += 1
        self.director.said.append(text)
        sig = signals.detect(text)
        self.last_plan = plan = self._must(text, sig, masked) or Plan()
        plan.filler = plan.filler or self.director.line("filler_question" if "question" in sig else "filler_free")
        if plan.scripted:
            self.ended, self.transfer = plan.end, plan.transfer
            self._pending.append(plan.scripted)
            self._record(plan.scripted, "scripted")
            yield self.say(plan.scripted, "scripted")
            return
        entry["hint"] = ". ".join(x for x in (plan.note, self._hint(text, sig)) if x)
        parting = bool(sig & _BYE) and len(text.split()) <= 9 and not s.acting
        if parting:
            entry["hint"] = "הוא נפרד. להיפרד במשפט אחד קצר, כמו: \"היה כיף לדבר, יום טוב.\""
        said: list[str] = []
        async with contextlib.aclosing(self._talk(text)) as sentences:
            async for sentence in sentences:
                self._pending.append(sentence)
                said.append(sentence)
                yield self.say(sentence, "llm")
        full = " ".join(self._pending)
        self._record(full, "llm", timing=self.llm.last)
        if self._raw:
            self.history[-1]["raw"] = self._raw
        self._after(full)
        self.ended = parting and "?" not in full

    async def _talk(self, customer: str) -> AsyncIterator[str]:
        """המשפטים של המודל, אחרי ניקוי. משפט שאסור לומר נופל, והשאר נאמר."""
        recent = [m["content"] for m in self.history if m["role"] == "assistant"][-6:]
        note, said, words, whole = "", 0, 0, 0
        enough = self.state.asks_in_row >= 2                 # כבר שאלנו פעמיים ברצף. עכשיו תורנו לספר משהו
        hinted = bool(self.history[-1].get("hint"))
        for _ in range(2):
            self._raw, dropped, bare = "", "", False
            # מודל שכותב לאט מהדיבור: משפט שנחתך בפסיק נתקע באמצע ומחכה להמשך. עדיף לחכות רגע ולומר אותו שלם
            slow = 0 < getattr(self.llm, "rate", 0) < SLOW
            stream = SentenceStream(fast_first=not slow, hurry=(lambda: False) if slow else self.hurry)
            self.requests["reply"] += 1
            raw = self.llm.stream(self._ask(note), max_tokens=60 if slow else 110, stop=["\n", "[", "(", "אדם:"])
            sentences = self._sentences(self._keep(raw), stream)
            try:
                async for piece in sentences:
                    sentence = self.polish(_ASIDE.sub("", piece))
                    if not said:
                        cut = _HOLLOW.sub("", sentence)
                        bare = bare or cut != sentence
                        sentence = _LINK_WORD.sub("", cut) if bare else cut
                    asks = _asks(sentence, customer) and sentence.count('"') % 2 == 0
                    if not re.search(r"[א-ת]", sentence) or _NOTHING.match(sentence) or self.state.acting and _READY.match(sentence) or self._repeats(sentence, recent) or not hinted and self._misplaced(sentence, customer) or asks and enough and said and not self.state.acting and not _WANTS.search(sentence):
                        continue
                    if problem := self.guard.free(sentence, self._customer_said() + self._facts):
                        self.violations.append({"kind": problem.kind, "text": sentence, "turn": self.state.turn})
                        log.info("נחסם משפט (%s): %s", problem.kind, sentence)
                        dropped = dropped or problem.fix
                        continue
                    said += 1
                    words += len(sentence.split())
                    whole += sentence[-1] in ".!?"
                    yield sentence
                    # שני משפטים, ודי. שאלה קצרצרה בהתחלה ("תמנון?") היא רק פתיחה
                    if asks and words >= 4 or whole >= (1 if slow else 2) and words >= 9 or words >= 36 and sentence[-1] in ".!?":
                        return
            except LLMError as e:
                log.error("מודל השפה נכשל: %s", e)
                if not said:
                    yield self.director.line("fallback_trouble")
                return
            finally:
                await sentences.aclose()
                await raw.aclose()
            if said:
                return
            note = dropped or "לענות אחרת ממה שכבר אמרת, במשפט אחד חדש"
            self._raw = ""
        self._raw = ""
        yield self.director.line("free_lost")

    async def _keep(self, pieces: AsyncIterator[str]) -> AsyncIterator[str]:
        """זוכרים בדיוק מה המודל כתב: אם בהמשך יקבל את זה בדיוק ככה, הוא לא יצטרך לקרוא את זה שוב."""
        async for piece in pieces:
            self._raw += piece
            yield piece

    # ---- מה שאסור לטעות בו

    def _must(self, text: str, sig: set[str], masked: bool) -> Plan | None:
        s, d = self.state, self.director
        if masked:
            return Plan(scripted=d.line("card_details"))
        if not s.acting and len(text.split()) <= 14 and (danger := d._danger(text, sig)):
            return danger
        if "voicemail" in sig and s.turn <= 2 or "opt_out" in sig and not s.acting or "wrong_number" in sig and s.turn <= 3 and not s.acting:
            return d._must(text, sig & {"voicemail", "opt_out", "wrong_number"})
        if not s.acting and _LEAVE_ME.search(text):
            return d._opt_out()
        if "hold" in sig:
            return Plan(scripted=d.line("hold"), wait=45.0)
        if not s.acting:
            ask = self._asked_for if _MORE.search(text) and len(text.split()) <= 6 else text
            shop = next((t for t in self.ideas.trades if t.name == s.trade), None) or (self.ideas.trade(text) if _MINE.search(text) else None)
            if told := self.ideas.aloud(ask, s.tries, shop.life if shop and not s.tries.get("life") else "", bool(s.trade or shop)):
                if shop and shop.life in told:
                    s.trade, s.tries["life"] = shop.name, 1
                self._asked_for = ask
                self._after(told)                            # "מה השם?": התשובה הבאה היא השם
                return Plan(scripted=self.polish(told))
            if _ASKS.search(text) and (not _TO_ME.search(text) or _KNOW.search(text)) and (known := everyday(text)):      # תשובה שכתובה מראש נאמרת כמו שהיא. מודל קטן רק יקלקל אותה
                return Plan(scripted=self.polish(f"{known.rstrip('.')}."))
        if (plan := self._write_down(text, sig)) or s.acting or s.waiting or s.trade or "?" in text or _ASKS.search(text) or _ACT.search(text):
            return plan
        if (trade := self.ideas.trade(text)) and (len(text.split()) <= 2 or _BUSINESS.search(text) or _OWNER.search(text)) and len(text.split()) <= 16 and not _OTHERS.search(text):
            s.trade, s.tries["life"] = trade.name, 1
            return Plan(scripted=self.polish(self.ideas.meet(trade, s.turn)))
        return None

    def _write_down(self, text: str, sig: set[str]) -> Plan | None:
        """שם וטלפון. את המספר חוזרים ואומרים ספרה ספרה, כי מודל קטן עלול להחליף בו ספרה."""
        s, d = self.state, self.director
        waiting, before, named = s.waiting, s.phone, s.name
        if s.acting:                                         # לקוח בכאילו, עם שם וטלפון בכאילו: חוזרים עליהם, ולא רושמים
            if phone := find_phone(text):
                s.waiting = None
                return Plan(scripted=d.line("confirm_phone", digits=_aloud(phone)))
            return None
        if waiting == "phone_ok":
            if yes := signals.yes_no(text):
                s.phone_confirmed, s.callback_ok, s.waiting = True, True, None if s.name else "name"
            elif yes is False and not find_phone(text):
                s.phone, s.waiting = None, "phone"
                return Plan(scripted=f"{d.line('fix_phone')} {d.line('ask_phone_again')}")
            if yes and len(text.split()) <= 4:
                if not s.name:                               # על "ואיך קוראים לך" המודל נוטה לענות את השם של עצמו
                    return Plan(scripted="מעולה, רשום. ואיך קוראים לך?")
                return Plan(scripted=self._booked())
        s.waiting = "phone" if waiting == "phone_ok" and s.waiting == "phone_ok" else s.waiting
        d._details(text, sig)
        if s.phone and s.phone != before:
            s.waiting = "phone_ok"
            return Plan(scripted=d.line("confirm_phone", digits=_aloud(s.phone)))
        if waiting in ("phone", "name") and 3 <= partial_digits(text) or _DIGITS.search(text):
            s.tries["phone"] = s.tries.get("phone", 0) + 1
            if s.tries["phone"] <= 3:
                s.waiting = "phone"
                return Plan(scripted=d.line("ask_phone_missing"))
        if s.name and (waiting == "name" or waiting == "phone" and not named):
            s.waiting = None if s.phone else "phone"
            if len(text.split()) > 6:                        # אמר עוד משהו חוץ מהשם, ומגיעה לו תשובה גם על זה
                return Plan(note=f"קוראים לו {s.name}. " + ("להודות לו בשמו, ולומר שמישהו מהצוות יחזור אליו" if s.phone else "לבקש ממנו את מספר הטלפון"))
            return Plan(scripted=self._booked() if s.phone else f"נעים מאוד, {s.name.split()[0]}. ולאיזה מספר לחזור אליך?")
        return None

    def _booked(self) -> str:
        return f"תודה, {self.state.name.split()[0]}, הכול רשום. מישהו מהצוות יחזור אליך, ואתם סוגרים את הפרטים. יש עוד משהו שמעניין אותך בינתיים?"

    def _after(self, reply: str) -> None:
        """אם המודל ביקש שם או טלפון, התשובה הבאה היא כנראה זה."""
        s = self.state
        last = " ".join(re.split(r"(?<=[.!?])\s+", reply.strip())[-2:])
        name, phone = not s.name and _WANTS_NAME.search(last), not s.phone and _WANTS_PHONE.search(last)
        if s.acting:
            s.waiting = None
        elif s.waiting not in ("phone_ok",):
            s.waiting = "name" if name else "phone" if phone else None


_WANTS_PHONE = re.compile(r"טלפון|מספר (?:שלך|לחזרה|נייד)|לאיזה מספר|באיזה מספר|מה המספר")
_WANTS_NAME = re.compile(r"איך קוראים|מה (?:ה)?שם|מה שמך|(?:את )?השם שלך|על איזה שם|עם מי אני|(?<![א-ת])שם ו(?:מספר|טלפון)")


_WANTS = re.compile(f"{_WANTS_PHONE.pattern}|{_WANTS_NAME.pattern}")


def _aloud(phone: str) -> str:
    groups = (phone[:3], phone[3:6], phone[6:]) if len(phone) == 10 else (phone[:2], phone[2:5], phone[5:])
    return ", ".join(spell_digits(g) for g in groups)


def talk_prompt(b: Business) -> str:
    """ההנחיות הקבועות, מתוך talk.txt של העסק."""
    folder = Path(b.path or ".")
    shown = folder / "examples.txt"
    text = (folder / "talk.txt").read_text(encoding="utf-8").strip()
    if shown.exists():
        text += f"\n\nככה אתה נשמע, משיחות עם אנשים אחרים. לוקחים את הרוח, ולא את המילים:\n{shown.read_text(encoding='utf-8').strip()}\n\nעכשיו מתחילה שיחה עם אדם חדש, ועוד לא יודעים עליו כלום."
    return fill(text, b.agent.gender, None, agent=b.agent.name)


@lru_cache(8)
def _examples(file: Path) -> list[tuple[set[str], set[str]]]:
    if not file.exists():
        return []
    pairs = re.findall(r"^אדם: (.+)\nאתה: (.+)$", file.read_text(encoding="utf-8"), re.M)
    return [({stem(w) for w in question_words(q)}, set(stems(a))) for q, a in pairs]


_CACHE: dict[Path, tuple[float, Ideas]] = {}


def _ideas(file: Path) -> Ideas:
    stamp = file.stat().st_mtime if file.exists() else 0.0
    if file not in _CACHE or _CACHE[file][0] != stamp:
        _CACHE[file] = stamp, Ideas.load(file)
    return _CACHE[file][1]
