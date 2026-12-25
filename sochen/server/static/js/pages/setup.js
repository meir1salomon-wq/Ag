// התקנה: מה יש במחשב, מה יורד, התקדמות, ומדידה של מהירות התגובה בסוף
import { act, api, button, fill, fmt, h, icon } from "../ui.js";
import { app } from "../main.js";

const WHAT = {
  ears: ["mic", "השמיעה", "מתמלל עברית מדוברת, גם מטלפון"],
  voice: ["volume-2", "הקול", "מדבר עברית טבעית, בקול של גבר או אישה"],
  brain: ["message-square", "הראש", "מנסח את התשובות שלא נכתבו מראש"],
  check: ["circle-check", "בדיקה", "שיחה קצרה של הסוכן עם עצמו, למדידת המהירות"],
};
const STATE = { waiting: ["", "עוד לא התחיל"], working: ["warn", "בעבודה"], done: ["ok", "מוכן"], failed: ["bad", "נעצר"] };

export default async function setup(root) {
  const body = h("div", { class: "stack" }), model = h("input", { name: "model", class: "ltr", placeholder: "gemma4:12b", autocomplete: "off", spellcheck: "false", "aria-label": "שם המודל" });
  fill(root, h("div", { class: "head" }, h("h1", {}, "התקנה")), body);
  let now = await api("/api/setup");
  const start = act(async () => { now = { ...now, ...(await api("/api/setup", { body: { model: model.value.trim() } })) }; draw(); });

  function row(s) {
    const [ico, name, text] = WHAT[s.id], [cls, state] = STATE[s.state], share = s.total ? s.done / s.total : 0;
    return h("li", { class: "item" }, icon(ico, "big"), h("div", { class: "grow" },
      h("h3", {}, name), h("p", { class: "small soft" }, (s.state === "working" && s.note) || text),
      s.state === "working" && s.total > 0 && s.done < s.total && h("div", { class: "progress", role: "progressbar", "aria-label": name, "aria-valuenow": Math.round(share * 100), "aria-valuemin": 0, "aria-valuemax": 100 }, h("i", { style: { width: `${share * 100}%` } })),
      s.state === "working" && s.total > 0 && s.done < s.total && h("p", { class: "small soft num" }, `${fmt.num(s.done / 1e9)} מתוך ${fmt.num(s.total / 1e9)} ג׳יגה`)),
    (now.running || s.state !== "waiting") && h("span", { class: `tag ${cls}` }, state));
  }

  if (!now.model) WHAT.brain[2] = "עונה מהידע שכתבתם, בלי מודל שפה ובלי המתנה";

  function draw() {
    const over = now.speed && !now.running && !now.error, all = (now.ready || over) && !now.running;
    fill(body,
      now.problem ? h("div", { class: "note bad" }, icon("circle-alert"), h("span", {}, now.problem)) : null,
      now.error ? h("div", { class: "note bad", role: "alert" }, icon("circle-alert"), h("span", {}, now.error)) : null,
      over && h("section", { class: "card pad stack tight" }, h("h2", {}, "הסוכן מוכן"),
        h("p", {}, `לפי הבדיקה, תשובה חדשה מוכנה תוך ${now.speed.wait}. ${now.speed.verdict}`),
        h("p", { class: "small soft" }, `הקשבה ${fmt.num(now.speed.hear)} שנ׳, ${now.speed.light ? "" : `חשיבה ${fmt.num(now.speed.think)} שנ׳, `}דיבור ${fmt.num(now.speed.speak)} שנ׳. משפטים קבועים מוקלטים מראש ונשמעים מיד.`),
        !now.speed.clear && h("div", { class: "note warn" }, icon("triangle-alert"), h("span", {}, `כשהסוכן הקשיב לעצמו הוא שמע "${now.speed.heard}". ייתכן שיש בעיה בקול או בתמלול.`)),
        h("p", {}, h("a", { class: "btn primary", href: "#/talk" }, icon("phone"), "לשיחה ראשונה"))),
      h("section", { class: "card" },
        h("header", {}, h("h2", {}, all ? "הכול מותקן" : "מה מתקינים")),
        h("ul", {}, now.steps.map((s) => row(now.ready && !now.running && s.id !== "check" ? { ...s, state: "done" } : s))),
        !now.running && h("div", { class: "pad stack tight", style: { borderTop: "1px solid var(--line)" } },
          h("p", {}, `המחשב הזה: ${now.machine}. ${now.why}`),
          !all && h("p", { class: "soft" }, `יורדים עד ${fmt.num(now.size)} ג׳יגה, פעם אחת בלבד, ויש ${fmt.num(now.free)} ג׳יגה פנויים. ${now.model ? "אם צריך, מותקנת גם Ollama, התוכנה החינמית שמריצה את המודל. " : ""}אחרי ההתקנה הכול רץ במחשב הזה, בלי תשלום לפי שימוש.`),
          h("details", {}, h("summary", { class: "small" }, now.model ? "לבחור מודל אחר" : "להוסיף מודל שפה"), h("p", { class: "small soft", style: { margin: "8px 0" } }, now.model ? `המומלץ למחשב הזה הוא ${now.model}. אפשר לכתוב כל מודל מהספרייה של Ollama.` : "מודל שפה עונה גם על שאלות שלא כתבתם עליהן כלום, אבל בלי כרטיס מסך הוא מתעכב כמה שניות וצריך 16 ג׳יגה זיכרון. אפשר לנסות את gemma4:e4b."), model),
          h("p", {}, button(now.error ? "לנסות שוב" : all ? "לבדוק ולמדוד שוב" : "להתקין", { class: all ? "" : "primary", onclick: start, disabled: Boolean(now.problem) }, all ? "rotate-ccw" : "download")))));
  }

  const news = (e) => { if (e.detail.kind === "setup") { const wrote = model.value; now = { ...now, ...e.detail }; draw(); model.value = wrote; } };
  const status = async (e) => { if (e.detail.kind === "status" && !now.running) { now = await api("/api/setup"); draw(); } };
  app.addEventListener("live", news);
  app.addEventListener("live", status);
  draw();
  return () => { app.removeEventListener("live", news); app.removeEventListener("live", status); };
}
