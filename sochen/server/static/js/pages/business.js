// הגדרת העסק: טופס לכל מה שהסוכן יודע, ולמי שרוצה גם הקובץ עצמו
import { act, api, ask, button, empty, field, fill, h, icon, segmented, toast } from "../ui.js";
import { objection } from "../labels.js";
import { clean, fields } from "../form.js";
import interview, { unanswered } from "../interview.js";
import { app, heading, reload } from "../main.js";

const drafts = {};                 // שינויים שעוד לא נשמרו נשארים גם כשעוברים למסך אחר
let view = "form";

const GOALS = [["lead", "להשאיר פרטים"], ["book", "לקבוע פגישה או תור"], ["order", "לקבל הזמנה"]];
const REASONS = [["price", "מחיר"], ["not_using", "לא משתמשים"], ["moving", "מעבר דירה"], ["unhappy", "לא מרוצים"], ["competitor", "הצעה אחרת"], ["pause", "הפסקה זמנית"]];

const free = (list, prefix) => { let i = list.length + 1; while (list.some((x) => x.id === `${prefix}${i}`)) i++; return `${prefix}${i}`; };

function step(item, steps, redraw) {
  const kind = "do" in item || item._kind === "do" ? "do" : "ask";
  const targets = () => [["", "לצעד הבא ברשימה"], ...steps.filter((x) => x !== item).map((x) => { x.id ||= free(steps, "s"); return [x.id, `לצעד: ${String(x.ask || x.do || "").slice(0, 46)}`]; }), ["solved", "נפתר, מסיימים"], ["escalate", "להעביר לטיפול של אדם"], ["order", "הלקוח קונה, לסגור הזמנה"]];
  return [
    { key: "_kind", type: "choice", label: "סוג הצעד", value: kind, options: [["ask", "שאלה ללקוח"], ["do", "פעולה שהלקוח עושה"]], control: (r) => h("select", { onchange: (e) => {
      const text = item.ask ?? item.do ?? "", to = e.target.value;
      delete item.ask; delete item.do;
      item[to] = text || " ";
      if (to === "ask") delete item.check;
      r.set(to); delete item._kind; redraw();
    } }, [["ask", "שאלה ללקוח"], ["do", "פעולה שהלקוח עושה"]].map(([v, t]) => h("option", { value: v, selected: v === kind }, t))) },
    { key: "next", type: "choice", label: "אם זה לא עזר, ממשיכים", options: targets },
    { key: kind, type: "long", rows: kind === "ask" ? 2 : 3, label: kind === "ask" ? "השאלה, מילה במילה" : "מה לעשות, מילה במילה", hint: kind === "do" && "כל שורה נאמרת לבד, והסוכן מחכה שהלקוח יסיים אותה." },
    kind === "do" && { key: "check", label: "איך בודקים שזה עזר", placeholder: "זה עזר?", wide: true },
    { key: "help", type: "long", rows: kind === "ask" ? 2 : 3, label: "ההסבר למי שלא מוצא או לא מבין", hint: kind === "do" ? "איך זה נראה ואיפה זה נמצא. אם הפעולה כתובה בכמה שורות, שורת הסבר לכל אחת." : "איך זה נראה ואיפה זה נמצא, במילים של מי שלא מכיר.", placeholder: kind === "ask" ? "זו הקופסה הקטנה עם שורת הנורות מקדימה." : "" },
    { key: "answers", type: "list", one: "תשובה", title: (x) => (x.match ?? []).join(", "), label: "לאן ממשיכים לפי התשובה", make: () => ({ match: [], next: "solved" }), fields: [
      { key: "match", type: "tags", label: "הלקוח אומר אחת מהמילים", placeholder: "אדום, כבוי, לא דולק" }, { key: "next", type: "choice", label: "ואז", options: () => targets().slice(1) }] },
  ];
}

function sections(data, voices, knowledge) {
  const products = () => data.products ?? [];
  const sample = () => `היי, מדבר${data.agent?.gender === "זכר" ? "" : "ת"} ${data.agent?.name ?? ""} מ${data.name}. איך אפשר לעזור?`;
  return [
    ["העסק", "", [{ key: "name", label: "שם העסק, כמו שאומרים אותו" }, { key: "category", label: "במה העסק עוסק", placeholder: "סטודיו פילאטיס" }, { key: "area", label: "אזור" }, { key: "goal", type: "choice", label: "מטרת שיחת מכירה", options: GOALS, value: "lead" },
      { key: "about", type: "long", label: "על העסק", hint: "שניים או שלושה משפטים: מה עושים, למי, ומה מיוחד." }, { key: "pitch", type: "long", label: "ההצעה במשפט או שניים", hint: "נאמר מילה במילה כשהלקוח שואל מה אתם מציעים. כדאי לכתוב כמו שמדברים." },
      { key: "outbound_reason", type: "long", rows: 2, label: "למה מתקשרים ללקוחות", hint: "הדבר הראשון שהלקוח שומע בשיחה יוצאת, אחרי השם. בלי זה מנתקים.", placeholder: "השארת אצלנו פרטים לגבי שיעור ניסיון." },
      { key: "modes", type: "many", label: "מה הסוכן עושה", options: [["sales", "מכירה"], ["support", "פתרון תקלות"], ["retention", "שימור לקוחות"]], value: ["sales", "support", "retention"] }]],
    ["הסוכן", "", [{ key: "agent.name", label: "שם" }, { key: "agent.gender", type: "choice", label: "לשון", options: [["נקבה", "נקבה"], ["זכר", "זכר"]], value: "נקבה" }, { key: "agent.voice", type: "voice", label: "קול", voices, sample, speed: () => data.agent?.speed }, { key: "agent.speed", type: "number", step: 0.05, label: "קצב דיבור", placeholder: "1", hint: "1 הוא הקצב הטבעי. 1.1 מהיר יותר, 0.9 איטי יותר." },
      { key: "agent.style", type: "long", rows: 2, label: "אופי", placeholder: "חמה, קלילה ומקצועית" }, { key: "agent.guess_gender", type: "bool", value: true, text: "להיעזר בגובה הקול כדי לפנות ללקוח בלשון המתאימה", wide: true }]],
    ["מוצרים ומחירים", "הסוכן אומר רק מחירים שכתובים כאן.", [{ key: "products", type: "list", one: "מוצר", title: (x) => [x.name, x.price !== undefined && `${x.price} ₪ ${x.per ?? ""}`].filter(Boolean).join(", "), make: (l) => ({ id: free(l, "p"), name: "" }), fields: [
      { key: "name", label: "שם" }, { key: "price", type: "number", step: 0.01, label: "מחיר בשקלים", hint: "אפשר להשאיר ריק אם המחיר נקבע בשיחה." }, { key: "per", label: "עבור", placeholder: "לחודש, חד פעמי" }, { key: "fits", label: "מתאים ל", placeholder: "מי שרוצה פעמיים בשבוע", hint: "הסוכן אומר את זה כששואלים מה ההבדל." }, { key: "match", type: "tags", label: "מה לקוח כזה אומר על עצמו", placeholder: "פעמיים בשבוע, שגרה", hint: "לפי המילים האלה הסוכן בוחר על מה להמליץ." },
      { key: "units", type: "number", step: 1, label: "כמה יחידות כלולות", hint: "כדי לומר כמה יוצא כל שיעור או טיפול." }, { key: "unit", label: "שם היחידה", placeholder: "שיעור" }, { key: "minutes", type: "number", step: 5, label: "כמה דקות זה לוקח", hint: "רק למה שקובעים ביומן ונמשך אחרת מהמועד הרגיל." }, { key: "say", label: "איך אומרים את המחיר בעל פה", placeholder: "פעמיים בשבוע זה 420 ₪ לחודש", wide: true }, { key: "benefit", label: "מה הלקוח מרוויח מזה", placeholder: "שומעים רק את מי שמדבר איתך, גם ברכבת", hint: "משפט אחד שהסוכן אומר כשהוא ממליץ. רק מה שנכון תמיד.", wide: true }, { key: "details", type: "long", rows: 2, label: "מה כלול", hint: "נאמר מילה במילה כששואלים מה זה כולל." }, { key: "addon", type: "bool", text: "תוספת למוצר אחר", wide: true }] },
    { key: "delivery_fee", type: "number", step: 0.01, label: "מחיר משלוח", hint: "רק לחנות שאפשר גם לאסוף ממנה בחינם. הסוכן ישאל את הלקוח מה הוא מעדיף. בלי איסוף עצמי משאירים ריק." },
    { key: "first_step", type: "choice", label: "ממה ממליצים להתחיל", options: () => [["", "בלי המלצה קבועה"], ...products().map((p) => [p.id, p.name])] }]],
    ["שאלות בירור", "מה הסוכן שואל כדי להבין את הלקוח, לפי סדר חשיבות.", [{ key: "discovery", type: "lines", item: "שאלה", add: "להוסיף שאלה" }]],
    ["מה חשוב ללקוחות", "כשלקוח מזכיר אחת מהמילים, הסוכן יודע מה חשוב לו לשמוע.", [{ key: "needs", type: "list", one: "צורך", title: (x) => (x.match ?? []).join(", "), fields: [{ key: "match", type: "tags", label: "הלקוח מזכיר", placeholder: "גב, צוואר, ישיבה" }, { key: "say", type: "long", rows: 2, label: "מה לומר לו" }] }]],
    ["שאלות ותשובות", "אפשר לכתוב כמה ניסוחים של אותה שאלה, עם סימן שאלה אחרי כל אחד. וכדאי תמיד לענות גם על השאלה אם יש תשלומים נוספים.", [{ key: "faq", type: "list", one: "שאלה", title: (x) => x.q, fields: [{ key: "q", label: "השאלה", wide: true }, { key: "a", type: "long", rows: 2, label: "התשובה" }] }]],
    ["תשובות להסתייגויות", "עובדה אחת אמיתית שעונה על ההסתייגות. מה שנשאר ריק, הסוכן מטפל בו בלי טיעון של העסק.", ["price", "discount", "trust", "commitment", "competitor", "distance", "busy_life", "not_for_me", "tried_before", "bad_reviews"].map((k) => ({ key: `arguments.${k}`, type: "long", rows: 2, label: k === "discount" ? "מבקשים הנחה" : objection(k) }))],
    ["כללים ומדיניות", "ביטולים, תשלום, אחריות. הסוכן לא מבטיח שום דבר שלא כתוב.", [{ key: "policies", type: "lines", item: "כלל", add: "להוסיף כלל" }]],
    ["יומן ושעות פתיחה", "בחגים סגור, ובערב חג כמו ביום שישי.", [{ key: "calendar.what", label: "מה קובעים", placeholder: "פגישת ייעוץ" }, { key: "calendar.minutes", type: "number", step: 5, label: "אורך בדקות", placeholder: "60" }, { key: "calendar.every", type: "number", step: 5, label: "כל כמה דקות אפשר להתחיל", placeholder: "כמו האורך" }, { key: "calendar.capacity", type: "number", step: 1, label: "כמה לקוחות באותה שעה", placeholder: "1" }, { key: "calendar.max_people", type: "number", step: 1, label: "כמה אנשים אפשר לקבוע ביחד", placeholder: "כמו מספר המקומות" }, { key: "calendar.lead_hours", type: "number", label: "כמה שעות מראש לפחות", placeholder: "3" }, { key: "calendar.cancel_hours", type: "number", label: "עד כמה שעות לפני מבטלים בלי חיוב", placeholder: "24" },
      { key: "calendar.days_ahead", type: "number", step: 1, label: "כמה ימים קדימה", placeholder: "10" }, { key: "calendar.closed_dates", type: "tags", label: "תאריכים סגורים", placeholder: "2027-01-01" }, { key: "calendar.people", type: "bool", text: "לשאול \"לכמה אנשים?\" לפני שמציעים שעות. מתאים למסעדה או לסיור", wide: true }, { key: "calendar.reminder", type: "bool", text: "אנחנו שולחים תזכורת ללקוח לפני המועד, והסוכן יכול להבטיח את זה", wide: true }, { key: "calendar.hours", type: "hours", label: "שעות" }]],
    ["שימור לקוחות", "הטבה נחשפת רק ללקוח שביקש לעזוב, ורק אם היא מתאימה לסיבה שלו.", [{ key: "retention.offers", type: "list", one: "הטבה", title: (x) => x.say, make: (l) => ({ id: free(l, "o"), say: "" }), fields: [{ key: "say", type: "long", rows: 2, label: "ההצעה, מילה במילה" }, { key: "more", type: "long", rows: 2, label: "התשובה כששואלים איך זה עובד", placeholder: "בחודש הזה לא משלמים כלום, וכשחוזרים ממשיכים כרגיל." }, { key: "reasons", type: "many", label: "למי שעוזב בגלל", options: REASONS }] }, { key: "retention.cancel_policy", type: "long", rows: 2, label: "מה קורה כשמבטלים" }]],
    ["פתרון תקלות", "כל צעד נאמר מילה במילה, ובסוף אפשר להעביר לטיפול של אדם.", [{ key: "support.problems", type: "list", one: "תקלה", title: (x) => x.name, make: (l) => ({ id: free(l, "t"), name: "", steps: [] }), fields: [{ key: "name", label: "שם התקלה", wide: true }, { key: "match", type: "tags", label: "איך לקוחות מתארים אותה", placeholder: "אין אינטרנט, לא מתחבר" }, { key: "steps", type: "list", one: "צעד", title: (x) => x.ask || x.do, label: "הצעדים", make: (l) => ({ id: free(l, "s"), ask: " " }), fields: step },
      { key: "solved", type: "long", rows: 2, label: "מה אומרים כשנפתר" }, { key: "escalate", type: "long", rows: 2, label: "מה אומרים כשצריך אדם" }] }, { key: "emergencies", type: "long", rows: 2, label: "מקרי חירום", hint: "למשל: בדליפת גז לסגור את הברז, לצאת מהבית ולהתקשר לכבאות, 102. סכנת חיים, גז ואש הסוכן מזהה גם לבד." }]],
    ["נציג אנושי", "לאן מעבירים לקוח שמבקש לדבר עם אדם.", [{ key: "handoff.phone", label: "טלפון להעברה", dir: "ltr" }, { key: "handoff.hours_text", label: "מה לומר כשאין נציג זמין", placeholder: "הנציגים זמינים בימים ראשון עד חמישי מתשע עד חמש" }, { key: "handoff.hours", type: "hours", label: "מתי יש נציג" }]],
    ["הגייה", "מילה שהסוכן מבטא לא נכון, ואיך לומר אותה. עוזר גם לתמלול לזהות אותה.", [{ key: "pronounce", type: "pairs", from: "איך כותבים", to: "איך אומרים", wide: true }]],
    ["הקלטה וחיבורים", "", [{ key: "compliance.recording", type: "bool", value: true, text: "להקליט, ולהודיע על כך בתחילת השיחה", wide: true }, { key: "compliance.keep_days", type: "number", step: 1, label: "כמה ימים לשמור שיחות", placeholder: "730" }, { key: "webhook", label: "כתובת לעדכון אחרי כל שיחה", dir: "ltr", hint: "לחיבור ל-CRM או לאוטומציה. לא חובה." }]],
    ["מידע נוסף", "כל מה שכדאי שהסוכן ידע ולא נכנס למקום אחר. כל עובדה בשורה נפרדת.", [{ key: "text", type: "long", rows: 8, label: "", root: knowledge }]],
  ];
}

/** עסק חדש: שם וסוג, ומיד לשאלון. מה ששואלים בכל מספרה כבר מחכה שם. */
async function create() {
  const { kinds } = await api("/api/kinds");
  const what = field("במה העסק עוסק?", h("input", { name: "category", placeholder: "תיקון כלי נגינה" }));
  what.hidden = true;
  const from = h("select", { name: "from", required: true, onchange: () => { what.hidden = from.value !== "kind:other"; } }, h("option", { value: "" }, "לבחור מהרשימה"),
    kinds.map((k) => h("option", { value: `kind:${k.id}` }, k.label)),
    app.businesses.length && h("optgroup", { label: "להעתיק עסק קיים" }, app.businesses.map((x) => h("option", { value: `copy:${x.id}` }, x.name))));
  ask({
    title: "עסק חדש", confirm: "להתחיל", build: () => [field("שם העסק, כמו שאומרים אותו", h("input", { name: "name", required: true, placeholder: "מספרת דנה" })), field("איזה עסק זה?", from), what],
    async submit({ name, from, category }) {
      const [way, key] = from.split(":"), r = await api("/api/businesses", { body: { name, [way]: key, ...(key === "other" ? { category } : {}) } });
      await app.refresh();
      app.choose(r.id);
      view = way === "kind" ? "ask" : "form";
      reload();
    },
  });
}

export default async function business(root) {
  const b = app.current, broken = Object.entries(app.status.broken), id = app.status.broken[app.business] ? app.business : b?.id;
  const add = button("עסק חדש", { onclick: act(create) }, "plus");
  if (!id) {
    fill(root, heading("הגדרת העסק", { extra: add }), h("div", { class: "card" }, empty("עוד אין עסקים", "כל עסק מקבל סוכן משלו: שם, קול, מוצרים ותשובות.")));
    return;
  }
  const saved = await api(`/api/businesses/${id}`);
  if (!Object.keys(saved.data).length) view = "file";        // הקובץ שבור, ואפשר רק לתקן אותו
  const cards = !app.status.broken[id] && api(`/api/businesses/${id}/interview`).then((r) => r.cards, () => []);
  const draft = drafts[id] ??= { data: structuredClone(saved.data), knowledge: { text: saved.knowledge }, text: saved.text, dirty: false };
  const body = h("div", {}), status = h("span", { class: "grow", role: "status" }), save = h("button", { class: "btn primary", type: "button", onclick: act(store) }, "לשמור");
  const undo = button("לבטל שינויים", { class: "plain", onclick: () => { delete drafts[id]; reload(); } }), bar = h("div", { class: "savebar" }, status, undo, save);
  const mark = () => { save.disabled = !draft.dirty; undo.hidden = !draft.dirty; status.className = "grow soft"; status.textContent = draft.dirty ? "יש שינויים שלא נשמרו" : "הכול שמור"; };
  const changed = () => { draft.dirty = true; mark(); };

  async function store() {
    try {
      await api(`/api/businesses/${id}`, { method: "PUT", body: view === "file" ? { text: draft.text } : { data: clean(draft.data), knowledge: draft.knowledge.text ?? "" } });
    } catch (e) { status.className = "grow bad"; status.textContent = e.message; return; }
    delete drafts[id];
    await app.refresh();
    toast("נשמר. הסוכן כבר עובד לפי זה.");
    reload();
  }

  async function draw() {
    if (view === "ask" && cards) {
      const list = await cards;
      if (view === "ask") interview(body, id, list, { name: saved.data.name, voices: app.status.voices, form: () => { view = "form"; leave(); } });
      return;
    }
    if (view === "file") {
      fill(body, h("p", { class: "soft", style: { marginBottom: "12px" } }, "קובץ אחד עם כל ההגדרות. קובץ לא תקין לא יישמר, והגרסה הקודמת תמיד נשמרת לידו."), h("textarea", { class: "code", value: draft.text, "aria-label": "קובץ העסק", spellcheck: "false", oninput: (e) => { draft.text = e.target.value; changed(); } }), bar);
    } else {
      const list = sections(draft.data, app.status.voices, draft.knowledge);
      const missing = h("div", { class: "note", hidden: true });
      cards && cards.then((all) => {
        const n = unanswered(all);
        if (!n) return;
        fill(missing, icon("circle-help"), h("div", { class: "grow" }, n === 1 ? "יש שאלה אחת שלקוחות שואלים, והסוכן עוד לא יודע לענות עליה." : `יש ${n} שאלות שלקוחות שואלים, והסוכן עוד לא יודע לענות עליהן.`), button("להשלים", { class: "slim", onclick: () => {
          if (draft.dirty) return toast("כדאי לשמור או לבטל את השינויים לפני שעוברים.", false);
          view = "ask"; leave();
        } }));
        missing.hidden = false;
      });
      fill(body, h("div", { class: "edit" }, h("nav", { class: "toc", "aria-label": "חלקי הטופס" }, list.map(([t], i) => h("a", { href: `#s${i}`, onclick: (e) => { e.preventDefault(); body.querySelector(`#s${i}`).scrollIntoView({ behavior: "smooth" }); } }, t))),
        h("div", { class: "stack" }, missing, list.map(([t, hint, list], i) => h("section", { class: "card section", id: `s${i}` }, h("header", {}, h("h2", {}, t), hint && h("p", { class: "small soft" }, hint)), h("div", { class: "pad formgrid" }, list.map((f) => fields([f], f.root ?? draft.data, changed))))), bar)));
    }
    mark();
  }

  /** אחרי השאלון הטופס כבר לא מעודכן: טוענים הכול מחדש. */
  function leave() { delete drafts[id]; reload(); }

  fill(root, heading("הגדרת העסק", { all: false, extra: [segmented([...(cards ? [["ask", "שאלון"]] : []), ["form", "טופס מלא"], ["file", "קובץ"]], view, (v) => {
    if (draft.dirty) { toast("כדאי לשמור או לבטל את השינויים לפני שעוברים.", false); reload(); return; }
    view = v; leave();
  }, "תצוגה"), add] }),
  broken.map(([k, why]) => h("div", { class: "note bad", style: { marginBottom: "14px" } }, icon("circle-alert"), h("div", { class: "grow" }, h("strong", {}, `העסק ${k} לא פעיל. `), why), k !== id && button("לתקן", { class: "slim", onclick: () => { app.choose(k); view = "file"; reload(); } }))), body);
  await draw();
  const warn = (e) => { if (draft.dirty) e.preventDefault(); };
  addEventListener("beforeunload", warn);
  return () => removeEventListener("beforeunload", warn);
}
