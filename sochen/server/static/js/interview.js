// השאלון לבעל העסק: שאלה אחת בכל פעם, במילים של לקוח. כל תשובה נשמרת מיד, והסוכן עונה לפיה כבר בשיחה הבאה.
import { act, api, button, fill, h, hear, icon } from "./ui.js";
import { one } from "./form.js";

const MUST = ["agent", "pitch", "place", "services", "hours"];      // בלי אלה אין סוכן, ולכן אי אפשר לומר עליהם "לא רלוונטי"
const isOpen = (c) => !c.done && !c.skipped;

export const unanswered = (cards) => cards.filter(isOpen).length;

export default function interview(root, id, cards, { name, voices, form }) {
  const nav = h("nav", { class: "toc asks", "aria-label": "כל השאלות" }), box = h("div", { class: "stack" });
  const typed = {}, later = new Set();                       // מה שנכתב ועוד לא נשמר, ומה שדילגו עליו
  let at = -1;

  const voice = () => cards.find((c) => c.id === "agent")?.value["agent.voice"] ?? "noa";
  const best = () => {                                       // השאלה הפתוחה הבאה, ואם אין אחריה אז מהתחלה
    const order = [...cards.keys()].map((i) => (at + 1 + i) % cards.length);
    return order.find((i) => isOpen(cards[i]) && !later.has(cards[i].id)) ?? -1;
  };

  function list() {
    fill(nav, cards.map((c, i) => h("button", { type: "button", "aria-current": i === at ? "step" : null, onclick: () => show(i) },
      icon(c.skipped ? "circle-minus" : c.done ? "circle-check" : "circle-help", c.done && !c.skipped ? "ok" : ""), h("span", {}, c.name, h("span", { class: "sr" }, c.skipped ? ", לא רלוונטי" : c.done ? ", יש תשובה" : ", עוד אין תשובה")))));
    nav.querySelector("[aria-current]")?.scrollIntoView({ block: "nearest" });
  }

  function progress() {
    const all = cards.filter((c) => !c.skipped), known = all.filter((c) => c.done).length;
    return h("div", {}, h("p", { class: "small soft" }, `הסוכן יודע לענות על ${known} מתוך ${all.length}`), h("div", { class: "progress", style: { maxWidth: "none" } }, h("i", { style: { width: `${(100 * known) / Math.max(1, all.length)}%` } })));
  }

  async function send(card, value) {
    cards = (await api(`/api/businesses/${id}/interview`, { body: { card, value } })).cards;
    delete typed[card];
    at = cards.findIndex((c) => c.id === card);
    show(best());
  }

  function show(i) {
    if (i < 0) return end();
    at = i;
    const c = cards[i], value = typed[c.id] ?? structuredClone(c.value), views = {};
    if (value.suggested) { value.products = [...(value.products ?? []), ...value.suggested]; delete value.suggested; }
    for (const f of c.fields) {
      if (f.type === "voice") value[f.key] ??= "noa";
      if (f.type === "problems" && isOpen(c) && !value[f.key]?.length) value[f.key] = f.options.map(([x]) => x);      // קוראים ומורידים מה שלא מתאים
    }
    const changed = () => { typed[c.id] = value; for (const f of c.fields) if (f.when) views[f.key].hidden = !value[f.when]; };
    const text = c.fields.find((f) => f.type === "long"), said = () => String(value[text.key] || c.eg || "").trim();
    const draw = (f) => (views[f.key] = one({ ...f, voices, sample: (v) => `היי, אני ${value["agent.name"] || "נועה"} מ${name}. ${v ? "איך אפשר לעזור?" : ""}` }, { get: () => value[f.key], set: (v) => { value[f.key] = v; changed(); } }));
    const inputs = h("div", { class: "formgrid" }, c.fields.map(draw));
    for (const f of c.fields) if (f.when) views[f.key].hidden = !value[f.when];
    const use = c.eg && text && button("זה נכון גם אצלי", { class: "slim", onclick: () => { value[text.key] = c.eg; changed(); const el = draw(text); inputs.replaceChildren(...c.fields.map((f) => (f === text ? el : views[f.key]))); el.querySelector("textarea").focus(); } }, "check");
    fill(box, progress(), h("form", {
      class: "card quest", onsubmit: act(async () => {
        for (const f of c.fields) if (f.type === "bool") value[f.key] ??= f.value ?? false;      // לא סימן, אז לא
        await send(c.id, value);
      }),
    },
    c.quote && h("div", { class: "bubble customer" }, h("span", { class: "meta" }, "הלקוח"), c.quote),
    c.says && h("div", { class: "bubble agent" }, h("span", { class: "meta" }, "הסוכן עונה היום"), c.says),
    h("div", {}, h("h2", {}, c.title), c.hint && h("p", { class: "soft" }, c.hint)),
    inputs,
    c.eg && h("div", { class: "eg" }, h("p", {}, h("span", { class: "soft" }, "למשל: "), c.eg), use),
    h("div", { class: "row wrap" }, h("button", { class: "btn primary", type: "submit" }, "לשמור ולהמשיך"),
      button("לדלג", { onclick: () => { later.add(c.id); show(best()); } }),
      !MUST.includes(c.id) && !c.skipped && button("לא רלוונטי אצלנו", { class: "plain", onclick: act(() => send(c.id, null)) }),
      text && h("span", { style: { marginInlineStart: "auto" } }, button("לשמוע", { class: "plain", onclick: act(async () => { if (said()) await hear(said(), voice()); }) }, "volume-2"))),
    ));
    list();
    if (matchMedia("(min-width: 861px)").matches) box.querySelector(".formgrid :is(input, textarea, select)")?.focus({ preventScroll: true });      // בטלפון המקלדת מסתירה את השאלה
    box.scrollIntoView({ block: "nearest" });
  }

  function end() {
    at = -1;
    const left = cards.filter(isOpen), known = cards.filter((c) => c.done && !c.skipped).length;
    fill(box, progress(), h("section", { class: "card quest" },
      h("h2", {}, left.length ? "אפשר כבר לדבר איתו" : "זהו, הסוכן מוכן לעבודה"),
      h("p", {}, left.length ? `${left.length === 1 ? "נשארה שאלה אחת" : `נשארו ${left.length} שאלות`} בלי תשובה. כשלקוח ישאל על זה, הסוכן יגיד ביושר שהוא מברר, והשאלה תחכה לך במסך "לטיפול".` : `הוא יודע לענות על כל ${known} הדברים שלקוחות של עסק כזה שואלים. כדאי לדבר איתו רגע, ולשמוע איך זה נשמע.`),
      h("div", { class: "row wrap" }, h("a", { class: "btn primary", href: "#/talk" }, icon("phone-call"), "לדבר עם הסוכן"),
        left.length > 0 && button("לענות על מה שנשאר", { onclick: () => { later.clear(); show(best()); } }),
        button("לטופס המלא", { class: "plain", onclick: form }))));
    list();
  }

  fill(root, h("div", { class: "edit" }, nav, box));
  show(best());
}
