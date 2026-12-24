"""הקו עצמו: "לא שומעים אותך", "תדברי לאט", "מה אמרת?". בטלפון זה קורה כל הזמן, ואדם מסתדר עם זה בלי לחשוב."""

from __future__ import annotations

import re

from ...hebrew.patterns import rx
from ..business import fill
from ..plan import Plan

_VERY = r"(?:פה |ממש |קצת |מאוד |נורא |די |כל כך |כל הזמן |עדיין )*"
_CANT_HEAR = rx(
    rf"לא {_VERY}(?:שומעת?|שומעים|נשמעת?|נשמעים)(?! (?:מ|על |ל|טוב על|טוב ב))(?! את ה(?!קול))(?![א-ת])|"
    rf"(?:ה?קו|ה?שיחה|ה?קול(?: שלך| שלכם)?|ה?שמע|ה?סאונד) {_VERY}(?:מקוטעת?|נקטעת?|נקטע|קטועה?|משובשת?|חתוכה?|על הפנים|זוועה|קופצת?|נעלמת?|נמוכה?|מהדהדת?)(?![א-ת])|"
    rf"(?<![א-ת])זה {_VERY}(?:מקוטע|נקטע|קטוע|משובש)(?![א-ת])|"
    rf"(?:ה?קו|ה?קול(?: שלך| שלכם)?|ה?שמע|ה?סאונד) {_VERY}(?:גרועה?|חלשה?|לא טובה?|לא ברורה?|לא משהו|מרעישה?)(?![א-ת])|"
    rf"(?:את|אתה|אתם) {_VERY}(?:מקוטעת?|מקוטעים|נקטעת?|נקטע|קטועה?|קופצת?|נעלמת?|נעלם|חתוכה?|מהדהדת?)(?![א-ת])|"
    r"^(?:רגע|הלו|אוי|סליחה)?[, ]*(?:נעלמת|נקטעת|נקטעתם|נעלמתם)(?: לי| לנו| שם| רגע)*[\s.!?]*$|(?:הפרעות|רעשים|רעש|הד|בעיות?) (?:על ה|ב)קו")
_LOUDER = rx(r"(?:תדברי?|דברי?|לדבר|להגביר|תגבירי?|תרימי?)(?: [א-ת]+){0,2} (?:חזק|בקול|את הקול)(?: יותר)?(?![א-ת])|^(?:סליחה|אפשר|רגע|אה+)?[, ]*(?:קצת )?(?:יותר חזק|חזק יותר)[\s.!?]*$")
_SLOWER = rx(r"(?:תדברי?|דברי?|לדבר|תגידי?|תסבירי?)(?: [א-ת]+){0,3} (?:לאט|בנחת|פחות מהר)(?: יותר| לאט)?(?![א-ת])|(?:את|אתה) מדברת? (?:לי )?(?:ממש |נורא |קצת |כל כך |מאוד |יותר מדי )*מהר(?![א-ת])|"
             r"^(?:סליחה|אפשר|רגע|אה+|אוי|וואו)?[, ]*(?:קצת )?(?:יותר לאט|לאט יותר|לאט לאט|מהר מדי)[\s,.!?]*(?:בבקשה)?[\s.!?]*$")
_HEAR_ME = rx(r"(?<!לא )(?:שומעת?|שומעים) אותי(?: עכשיו| טוב| בכלל| בסדר)?\s*(?:\?|[.!]*$)|^(?:הלו[\s,?!.]*)+(?:(?:את|אתה|אתם) (?:פה|כאן|שם|איתי|על הקו)[\s?.!]*)?$|"
              r"(?:את|אתה|אתם) (?:עדיין |עוד )?(?:פה|כאן|שם|איתי|על הקו)(?: עדיין)?\s*\?|^(?:יש )?(?:כאן|פה|שם) מישהו\s*\?")
_HEAR_OK = rx(r"^(?:כן[, ]+|אה+[, ]+|אוקיי[, ]+)*(?:עכשיו |ככה )?(?:אני )?(?<!לא )(?:שומעת?|שומעים)(?: אותך| אתכם| עכשיו| ממש| הרבה)* (?:טוב|מצוין|מעולה|בסדר|ברור|נהדר|יותר טוב)(?: יותר)?[\s.!]*$|"
              r"^(?:כן[, ]+|אה+[, ]+)*(?:עכשיו|ככה) (?:כן |אני )*(?:שומעת?(?: אותך)?|שומעים(?: אותך)?|יותר טוב|טוב יותר|בסדר|מעולה|מצוין)[\s.!]*$")
# לא שמע או לא קלט: אומרים שוב. לא הבין: אומרים אחרת
_AGAIN = rx(r"^(?:לא )?[, ]*(?:סליחה[, ]+)?(?:רגע[, ]+)?(?:אפשר |תוכלי? )?(?:תחזרי?|תחזור|לחזור|תגידי?|להגיד)(?: על זה| על מה שאמרת| לי)?(?: שוב| עוד פעם)?(?: בבקשה)?[\s.!?]*$|לא (?:קלטתי|תפסתי)(?! את)|פספסתי (?:אותך|מה)")
_CONFUSED = rx(r"^(?:אה+[, ]+|רגע[, ]+|סליחה[, ]+|אוקיי[, ]+|אבל )*(?:אני )?לא (?:כל כך |ממש |בדיוק )?(?:הבנתי|מבינה?|ברור לי)(?: אותך| כלום| מה אמרת| מה (?:זה|את|אתה) (?:אומרת?|מתכוונת?)| מה הכוונה| מה זה אומר)?[\s,.!]*"
               r"(?:(?:ת|ל)?(?:חזרי?|חזור|סבירי?|הסביר)(?: שוב| לי)*|מה הכוונה)?[\s.!?]*$|^(?:אה+[, ]+|רגע[, ]+)*(?:מה (?:הכוונה|זאת אומרת|זה אומר)|תסבירי?(?: לי)?(?: שוב)?)[\s.!?]*$")
_NICE = re.compile(r"\d|\?")
_OPENER = rx(r"^(?:(?:מעולה|מצוין|יופי|סגור|אוקיי|בסדר|טוב|אז|נהדר)[,.]? (?=[א-ת\"])|ו(?=(?:אני|מה|על|יש|זה|איך|כמה) ))")
# "רק שאדע לכוון אותך, מה מביא אותך?": בפעם השנייה שואלים ישר
_ASK_PART = re.compile(r"^[^,?]+, (?=(?:מה|כמה|איך|מתי|איפה|איזה|איזו|באיזה|באיזו|על|של|יש|זה|מי)(?![א-ת])[^,]*\?$)")
_ALL = (_CANT_HEAR, _LOUDER, _SLOWER, _HEAR_ME, _HEAR_OK, _AGAIN, _CONFUSED)
_LEADS = ("line_sorry", "slower_ok", "louder_ok", "hear_you", "say_again", "line_go_on")


def about_line(text: str) -> bool:
    """"הקו מקוטע", "לא שומעים": מדבר על הקו עצמו, ולא עונה על מה ששאלנו."""
    return any(p.search(text) for p in _ALL)


class Line:
    def _phone_line(self, text: str, sig: set[str]) -> Plan | None:
        s = self.s
        if not self.last_reply or len(text.split()) > 12 or sig & {"cancel", "buy", "opt_out"} or "problem" in sig and self._find_problem(text):
            return None
        if s.waiting == "line" and (plan := self._after_bad_line(text, sig)):
            return plan
        if s.waiting == "line" and about_line(text):            # "חזק יותר", "את שומעת אותי?": ממשיכים ממה שאמרנו לפני ששאלנו על הקו
            s.waiting, self.last_reply = s.tries.pop("line_from", "") or None, str(s.tries.get("line_said", ""))
        if _SLOWER.search(text):
            s.pace = 0.86 if s.pace == 1.0 else 0.78
            return Plan(scripted=f"{self.line('slower_ok')} {self._again()}", again=True)
        if _LOUDER.search(text):
            s.loud = 1.6 if s.loud < 1.6 else 2.0
            return Plan(scripted=f"{self.line('louder_ok')} {self._again()}", again=True)
        if _CANT_HEAR.search(text):
            s.loud, s.tries["line"] = max(s.loud, 1.4), s.tries.get("line", 0) + 1
            if s.waiting == "who":
                return Plan(scripted=self.line("hear_who", name=self.callee.split()[0]))
            if s.tries["line"] == 2 and not s.callback:         # פעם שנייה. לא נלחמים בקו, מציעים להתקשר שוב
                s.tries |= {"line_from": s.waiting or "", "line_said": self._again()}
                s.waiting = "line"
                return Plan(scripted=self.line("line_bad"))
            return Plan(scripted=f"{self.line('line_sorry')} {self._again()}", again=True)
        if s.waiting == "who":
            return None
        if s.turn > 1 and _HEAR_ME.search(text):
            return Plan(scripted=f"{self.line('hear_you')} {self._again(ask=True)}", again=True)
        if _HEAR_OK.search(text):
            return Plan(scripted=f"{self.line('ack')} {self._again(ask=True)}", again=True)
        if "?" not in text and _AGAIN.search(text):
            return Plan(scripted=f"{self.line('say_again')} {self._again()}", again=True)
        if _CONFUSED.search(text) and s.mode != "support":
            return Plan(scripted=f"{self.line('say_again')} {self._again()}", again=True) if s.waiting else self._in_other_words(text, sig)
        return None

    def _again(self, ask: bool = False) -> str:
        """מה שאמרנו, בלי מילות הנימוס שלפניו ובלי נאום שלם. ``ask``: אם נגמר בשאלה, מספיק לשאול אותה."""
        if self.s.waiting == "order_ok":                     # שמע את סיכום ההזמנה שוב, ועכשיו "כן" הוא אישור
            self.s.order_turn = self.s.turn
        parts = [_ASK_PART.sub("", _OPENER.sub("", p)) for p in re.split(r"(?<=[.!?])\s+", self.last_reply.strip()) if p]
        ours = {" ".join(fill(v, self.b.agent.gender, None).split()) for k in _LEADS for v in self._wordings(k)}
        while len(parts) > 1 and any(parts[0] in x for x in ours):      # "סליחה, הקו קפץ לרגע": את זה לא אומרים שוב
            parts.pop(0)
        if ask and parts[-1].endswith("?"):
            return parts[-1]
        while len(parts) > 1 and len(parts[0].split()) <= 3 and not _NICE.search(parts[0]):
            parts.pop(0)
        while len(parts) > 2 and sum(len(p.split()) for p in parts) > 28:
            parts.pop(0)
        return " ".join(parts)

    def _after_bad_line(self, text: str, sig: set[str]) -> Plan | None:
        """"הקו לא עוזר לנו. שנתקשר אליך שוב?". רוצה, לא רוצה, או פשוט ממשיך לדבר."""
        s = self.s
        if "yes" in sig or _CANT_HEAR.search(text):              # עדיין לא שומע: אין טעם לשאול שוב
            s.waiting = "callback"
            return self._collect_callback(text, set())
        if "no" in sig or _HEAR_OK.search(text):
            s.waiting = s.tries.pop("line_from", "") or None
            return Plan(scripted=f"{self.line('line_go_on')} {s.tries.get('line_said', '')}".strip(), again=True)
        if not about_line(text):
            s.waiting = s.tries.pop("line_from", "") or None
        return None

    def _in_other_words(self, text: str, sig: set[str]) -> Plan:
        """לא הבין. לחזור מילה במילה זה הדבר הכי רובוטי שאפשר לעשות."""
        n = self._stage_note("answer", "service")
        n.goal = "הלקוח לא הבין את מה שאמרת. לומר את אותו הדבר במילים פשוטות אחרות."
        n.do = [f'מה שאמרת: "{self._again()}"', "להסביר במשפט אחד קצר, כמו לחבר, בלי לחזור על אותן מילים."]
        n.words = 20
        last = self._again(ask=True)
        return self._llm(n, text, sig - {"question"}, ask=last if last.endswith("?") else "")
