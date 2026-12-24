// לטיפול: כל מה שהסוכן הבטיח ומחכה לאדם, ושאלות שלא הייתה לו תשובה עליהן
import { act, api, button, empty, fill, fmt, h, icon, phone, toast } from "../ui.js";
import { TICKETS } from "../labels.js";
import { app, heading } from "../main.js";

let closed = false;

export default async function work(root) {
  const body = h("div", { class: "stack" });
  fill(root, heading("לטיפול"), body);

  async function draw() {
    const w = await api(`/api/work?business=${app.business}`), many = !app.business && app.businesses.length > 1;
    const open = w.tickets.filter((t) => t.status === "open").sort((a, b) => (a.due ?? a.created).localeCompare(b.due ?? b.created)), done = w.tickets.filter((t) => t.status !== "open").slice(0, 50);
    fill(body,
      h("section", { class: "card" }, h("header", {}, h("h2", {}, "הובטח ללקוחות"), done.length > 0 && button(closed ? "להסתיר מה שטופל" : `טופלו ${done.length}`, { class: "plain slim", onclick: () => { closed = !closed; draw(); } })),
        !open.length && empty("אין הבטחות פתוחות", "כשהסוכן מבטיח ללקוח שיחזרו אליו, שישלחו לו פרטים או שיטפלו בתקלה, זה מופיע כאן."),
        open.map((t) => ticket(t, many)), closed && done.map((t) => ticket(t, many))),
      h("section", { class: "card" }, h("header", {}, h("div", { style: { marginInlineEnd: "auto" } }, h("h2", {}, "שאלות בלי תשובה"), h("p", { class: "small soft" }, "תשובה שתכתבו כאן נכנסת מיד לידע של הסוכן."))),
        !w.gaps.length && empty("הסוכן ידע לענות על הכול", "שאלה של לקוח שאין לה תשובה בהגדרת העסק תופיע כאן."), w.gaps.map((g) => gap(g, many))));
  }

  function ticket(t, many) {
    const late = t.status === "open" && t.due && new Date(t.due) < new Date(), done = t.status !== "open";
    const set = (value) => act(async () => { await api(`/api/tickets/${t.id}`, { body: { done: value } }); await draw(); app.count(); });
    return h("div", { class: `item ${done ? "done" : ""}` }, icon(done ? "check" : TICKETS[t.kind]?.[1] ?? "clock"),
      h("div", { class: "grow" }, h("strong", {}, t.title), t.details && h("p", {}, t.details),
        h("p", { class: "small soft" }, t.name && `${t.name} `, t.phone && phone(t.phone), !t.name && !t.phone && "בלי פרטי קשר", ` · ${many ? `${app.name(t.business)} · ` : ""}מהשיחה `, h("a", { href: `#/calls/${t.call_id}` }, fmt.when(t.created))),
        t.due && !done && h("p", { class: `small ${late ? "bad" : ""}` }, late ? "היה צריך להיות " : "עד ", fmt.when(t.due))),
      h("div", { class: "actions" }, t.phone && !done && h("a", { class: "btn slim", href: `#/dial/${t.phone}/${encodeURIComponent(t.name ?? "")}` }, icon("phone"), "להתקשר"),
        t.status !== "withdrawn" && button(done ? "לפתוח מחדש" : "טופל", { class: "slim", onclick: set(!done) }, done ? "rotate-ccw" : "check")));
  }

  function gap(g, many) {
    const text = h("textarea", { name: "answer", rows: 2, placeholder: "התשובה שהסוכן ייתן מעכשיו", "aria-label": `תשובה לשאלה: ${g.question}` }), back = h("input", { type: "checkbox" });
    const send = (skip) => act(async () => {
      if (!skip && !text.value.trim()) { text.focus(); return; }
      await api(`/api/gaps/${g.id}`, { body: skip ? {} : { answer: text.value, call_back: back.checked } });
      if (!skip) toast("נלמד. התשובה כבר פעילה.");
      await draw();
      app.count();
    });
    return h("div", { class: "item" }, icon("circle-help"), h("div", { class: "grow" }, h("strong", {}, g.question),
      g.answered && h("p", {}, h("span", { class: "soft" }, "הסוכן ענה: "), g.answered, h("span", { class: "small warn" }, " לא מבוסס על מידע של העסק, כדאי לבדוק.")),
      h("p", { class: "small soft" }, many && `${app.name(g.business)} · `, g.times > 1 && `נשאלה ${g.times} פעמים · `, "מהשיחה ", h("a", { href: `#/calls/${g.call_id}` }, fmt.when(g.at))),
      h("div", { class: "answer" }, text, h("div", { class: "row wrap" }, button("ללמד את הסוכן", { class: "primary slim", onclick: send(false) }, "graduation-cap"), button("לא רלוונטי", { class: "plain slim", onclick: send(true) }),
        app.status.lines.length > 0 && h("label", { class: "check small" }, back, "להתקשר ללקוח עם התשובה")))));
  }

  const again = (e) => { if (e.detail.kind === "ended" && !body.contains(document.activeElement)) draw(); };
  app.addEventListener("live", again);
  await draw();
  return () => app.removeEventListener("live", again);
}
