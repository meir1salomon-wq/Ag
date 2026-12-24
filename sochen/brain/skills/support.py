"""פתרון תקלות לפי עץ הצעדים של העסק. הצעדים נאמרים מילה במילה, והמודל רק מראה הבנה ועונה לשאלות."""

from __future__ import annotations

import re

from ...hebrew.patterns import rx
from .. import signals
from ..business import Problem
from ..knowledge import tokens
from ..plan import Plan

_LOST = rx(r"לא (?:יודעת?|רוא(?:ה|ים)|מוצאת?|מבינה?|בטוחה?|הבנתי|מצליחה?|הצלחתי)|איפה|איזה|איך")
_NOT_YET = rx(r"עוד לא|עדיין לא (?:סיימתי|הגעתי|עשיתי|מצאתי)|אני (?:הולכת?|בדרך|מגיעה?|עושה|מחפשת?|קמה?)|עוד (?:רגע|שנייה|דקה)")
_DID = rx(r"(?<![א-ת])(?:זהו|מוכן|בוצע|סיימתי|הנה|עשיתי|ניתקתי|חיברתי|כיביתי|הדלקתי|בדקתי|סגרתי|פתחתי|לחצתי|הוצאתי|הכנסתי|החלפתי|ספרתי|מנותק|מחובר|כבוי|דולק|נדלק|עלה|למעלה|גם (?:פה|שם|את זה|זה|השני|בצד הזה))(?![א-ת])")
# עשה את כל הצעד, ולא רק את החלק הראשון שלו
_DID_ALL = rx(r"(?:כבר |אתמול |קודם |הרגע )(?:עשיתי|ניסיתי)|עשיתי (?:כבר |את )*(?:הכול|הכל|את זה כבר|ריסט|איפוס)|(?:כיביתי|ניתקתי|הוצאתי|סגרתי)[א-ת ,]{0,24} ו(?:הדלקתי|חיברתי|החזרתי|פתחתי|הכנסתי)|"
              r"(?:חיברתי|הדלקתי|החזרתי) (?:אותו |את הנתב )?(?:חזרה|בחזרה|שוב|מחדש)|(?:אתחלתי|איפסתי|ריסטתי)(?![א-ת])")
_SINCE = rx(r"פעם (?:שנייה|שלישית|רביעית|חמישית|עשירית)|כל (?:יום|הזמן|שבוע|ערב)|מהבוקר|מאתמול|(?:כבר )?(?:שלושה ימים|יומיים|שבוע(?:יים)?|חודש(?:יים)?)(?! ה)")


class Support:
    def _find_problem(self, text: str) -> Problem | None:
        words, best, score = set(tokens(text)), None, 0
        for p in self.b.problems:
            sc = sum(len(t) for m in p.match if (t := set(tokens(m))) and t <= words)
            if sc > score:
                best, score = p, sc
        return best

    def _problem(self) -> Problem | None:
        return next((p for p in self.b.problems if p.id == self.s.problem), None)

    def _support(self, text: str, sig: set[str]) -> Plan:
        s = self.s
        if s.stage in ("solved", "wrap", "escalate"):
            if s.stage == "solved" and signals.fixed(text) is False and self._problem():
                s.stage = "steps"
                return self._go(self._problem(), "")
            fresh = self._find_problem(text) if "problem" in sig else None
            if not fresh or fresh.id == s.problem:
                return self._chat(text, sig)
            s.problem, s.step, s.part, s.visited = None, -1, 0, []
        problem = self._problem()
        if not problem:
            return self._identify(text, sig)

        step = problem.steps[s.step]
        part = step.parts[min(s.part, len(step.parts) - 1)]
        last = s.part >= len(step.parts) - 1
        if "what_now" in sig:                                  # "אז מה עושים?": אומרים שוב את מה שמבקשים ממנו, בלי ההסבר
            return Plan(scripted=" ".join(re.split(r"(?<=[.!?])\s+", self.fill(part))[-2:]))
        verdict = False if "not_fixed" in sig else True if "fixed" in sig else signals.fixed(text)
        works, still = verdict is True, verdict is False       # "עדיין לא עובד" הוא לא סתם "לא"
        if verdict is None:
            verdict = signals.yes_no(text)
        lost = bool(sig & {"question", "lost"}) or bool(_LOST.search(text))
        if not last and not works:
            if _NOT_YET.search(text):
                return Plan(scripted=self.line("hold"), wait=45.0)
            if _DID_ALL.search(text) and step.do:
                if still or not step.check:
                    return self._go(problem, step.next)
                s.part = len(step.parts) - 1
                return Plan(scripted=f"{self.line('support_part')} {self.fill(step.check)}")
            if still and s.tries.get("early"):                 # אומר פעם שנייה שזה לא עוזר. לא מתווכחים, ממשיכים לצעד אחר
                return self._go(problem, step.next)
            if not lost and (still or verdict is not False):   # עשה את מה שביקשנו, אז ממשיכים לחלק הבא
                s.part += 1
                s.tries["early"] = int(still)
                return Plan(scripted=f"{self.line('support_more' if still else 'support_part')} {self.fill(step.parts[s.part])}",
                            sense=verdict is None and not _DID.search(text) and self._unclear(sig))
            if verdict is False and len(text.split()) <= 3 and not s.tries.get("stuck"):       # "לא", "לא מצליח"
                s.tries["stuck"] = 1
                return Plan(scripted=self.line("support_stuck"))
        elif not lost or works:
            for match, target in step.answers:
                if any(self._means(text, m, verdict) for m in match):
                    return self._go(problem, target)
            if step.do and verdict is not None:
                return self._go(problem, "solved" if verdict else step.next)
            if step.ask:
                return self._go(problem, step.next)
            if step.check and _DID.search(text) and not s.tries.get("step"):       # "לחצתי": עשה, ועוד לא אמר אם זה עזר
                s.tries["step"] = 1
                return Plan(scripted=f"{self.line('support_part')} {self.fill(step.check)}")
        s.tries["step"] = s.tries.get("step", 0) + 1
        if s.tries["step"] > 2:
            return self._go(problem, step.next)
        n = self._stage_note("help", "support")
        n.do.insert(0, f"הצעד הנוכחי: \"{self.fill(part)}\"")
        n.words = 22
        return self._llm(n, text, sig, ask=self.fill(step.check or step.ask) if last else "")

    def _identify(self, text: str, sig: set[str]) -> Plan:
        s = self.s
        problem = self._find_problem(text)
        if problem and problem.steps:
            s.problem, s.stage, s.unclear, s.step, s.part, s.visited = problem.id, "steps", 0, 0, 0, [0]
            first = self.fill(problem.steps[0].parts[0])
            if self._moment(sig):                            # התגובה למה שסיפר תיאמר לפני הצעד, וזה מספיק
                return Plan(scripted=first)
            if len(text.split()) <= 12 and "question" not in sig:
                since = _SINCE.search(text)
                return Plan(lead=self.line("support_since", since=since[0]) if since else self.line("support_start"), scripted=first)
            n = self._stage_note("empathy", "support")
            n.words = 12
            return self._llm(n, text, sig - {"question", "price_question"}, suffix=first)
        if answer := self._known_answer(text, sig):
            return self._more(answer)
        if "billing" in sig and not problem and not signals.IF.search(text):       # חיובים הסוכן לא רואה, אז אין טעם לתחקר
            return self._escalate(None, "billing")
        s.unclear += 1
        if s.unclear > 2 or not self.b.problems:
            return self._escalate(problem)
        n = self._stage_note("identify", "support")
        n.do.append("תקלות מוכרות: " + ", ".join(p.name for p in self.b.problems) + ".")
        return self._llm(n, text, sig, ask=self.line("support_what"))

    def _go(self, problem: Problem, target: str) -> Plan:
        """מעבר לצעד הבא. צעד שכבר ניסינו לא חוזר, אלא מעבירים לטיפול."""
        s = self.s
        s.tries |= {"step": 0, "early": 0, "stuck": 0}
        offered = target == "solved" and any(t == "order" for _, t in problem.steps[s.step].answers)
        if target == "order":                # הפתרון הוא מוצר, והלקוח אמר כן
            s.mode, s.stage, s.outcome = "sales", "close", "lead"
            self.act("solved", problem=problem.id)
            return self._close("", set())
        if offered:                          # הצענו מוצר שפותר את זה, והלקוח ויתר. אין מה לחגוג
            s.stage, s.outcome = "wrap", s.outcome or "info"
            return self._more(self.line("support_declined"))
        if target == "solved":
            s.stage, s.outcome = "solved", "solved"
            self.act("solved", problem=problem.id)
            return Plan(scripted=" ".join(f"{self.line('support_solved')} {self.fill(problem.solved)} {self.line('anything_else')}".split()))
        i = problem.index(target) if target and target != "escalate" else s.step + 1
        if target == "escalate" or i is None or i >= len(problem.steps) or i in s.visited:
            return self._escalate(problem)
        s.step, s.part = i, 0
        s.visited.append(i)
        return Plan(scripted=f"{self.line('support_next')} {self.fill(problem.steps[i].parts[0])}")

    def _escalate(self, problem: Problem | None, about: str = "") -> Plan:
        s = self.s
        s.stage, s.outcome, s.promised = "escalate", "ticket", True
        if not s.did("ticket"):
            self.act("ticket", problem=problem.id if problem else None)
            tried = [problem.steps[i].action for i in s.visited if problem.steps[i].do] if problem else []
            said = f"הלקוח סיפר: \"{s.topic}\". " if s.topic else ""
            self.store.open_ticket(self.b.id, "support", problem.name if problem else "בירור חיוב" if about else "פנייה לתמיכה",
                                   f"{said}{'כבר ניסינו: ' + ' '.join(f'({i}) {t}' for i, t in enumerate(tried, 1)) if tried else ''}".strip(), self.call_id, self.now(), s.name, s.phone)
        text = self.fill(problem.escalate) if problem and problem.escalate else self.line(f"support_{about or 'escalate'}")
        if s.name and s.phone:
            s.stage = "wrap"
            return Plan(scripted=f"{text} {self.line('anything_else')}")
        return Plan(scripted=f"{text} {self._ask('name' if not s.name else 'phone').scripted}")
