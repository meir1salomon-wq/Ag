// חיוג יוצא: שיחה אחת עכשיו, רשימה שלמה בתור, ורשימת "לא להתקשר"
import { act, api, button, empty, field, fill, fmt, h, icon, iconButton, phone, toast } from "../ui.js";
import { outcomeName, QUEUE } from "../labels.js";
import { app, heading } from "../main.js";
import { live } from "../live.js";

export default async function dial(root, [number = "", name = ""]) {
  const ready = app.status.lines.some((x) => x.connected), b = app.current, queue = h("div", { class: "stack" });
  const reason = () => h("input", { name: "reason", placeholder: "למשל: השארת אצלנו פרטים לגבי שיעור ניסיון." });
  const once = h("form", { class: "pad formgrid", onsubmit: act(async (e) => { await api("/api/dial", { body: { business: b.id, ...Object.fromEntries(new FormData(e.target)), force: true } }); toast("מתקשרים."); }) },
    field("טלפון", h("input", { name: "phone", type: "tel", dir: "ltr", required: true, value: number, inputmode: "tel", style: { textAlign: "right" } })), field("שם הלקוח", h("input", { name: "name", value: name })),
    field("למה מתקשרים", reason(), "הסוכן יאמר את זה מיד אחרי שהוא מציג את עצמו. אם ריק, נאמרת הסיבה הקבועה של העסק.", "full"), h("div", { class: "full" }, h("button", { class: "btn call", type: "submit", disabled: !ready || !b }, icon("phone"), "להתקשר עכשיו")));
  const many = h("form", { class: "pad formgrid", onsubmit: act(async (e) => {
    const r = await api("/api/outbox", { body: { business: b.id, ...Object.fromEntries(new FormData(e.target)) } });
    toast(r.skipped.length ? `נוספו ${r.added}. לא נוספו ${r.skipped.length}: ${r.skipped.slice(0, 3).join(", ")}` : `נוספו ${r.added} לקוחות לתור.`, !r.skipped.length);
    if (r.added) e.target.reset();
    draw();
  }) },
  field("רשימת לקוחות", h("textarea", { name: "list", rows: 5, required: true, placeholder: "050-1234567 דנה כהן\n052-7654321 יוסי לוי" }), "שורה לכל לקוח: טלפון ושם. אפשר להדביק עמודות מאקסל.", "full"),
  field("למה מתקשרים", reason()), field("מתי להתחיל", h("input", { name: "due", type: "datetime-local" }), "אם ריק, מתחילים מיד. מחייגים רק בשעות המותרות."),
  h("div", { class: "full" }, h("button", { class: "btn primary", type: "submit", disabled: !b }, icon("plus"), "להוסיף לתור")));

  async function draw() {
    const w = await api(`/api/work?business=${app.business}`), active = w.outbox.filter((x) => x.status !== "cancelled");
    const block = h("form", { class: "row", onsubmit: act(async (e) => { await api("/api/blocked", { body: { phone: new FormData(e.target).get("phone") } }); toast("המספר נחסם לשיחות יוצאות."); draw(); }) },
      h("input", { name: "phone", type: "tel", dir: "ltr", required: true, "aria-label": "מספר לחסימה", placeholder: "050-0000000", style: { maxWidth: "180px", textAlign: "right" } }), h("button", { class: "btn", type: "submit" }, "להוסיף"));
    fill(queue,
      h("section", { class: "card" }, h("header", {}, h("h2", {}, "תור החיוגים")), !active.length ? empty("התור ריק", "לקוחות שתוסיפו לרשימה יחכו כאן לתורם.")
        : h("div", { class: "scroll" }, h("table", {}, h("thead", {}, h("tr", {}, ["לקוח", "מתי", "מצב", "ניסיונות", ""].map((x) => h("th", {}, x)))), h("tbody", {}, active.map((x) => h("tr", {}, h("td", {}, x.name && h("div", {}, x.name), phone(x.phone)), h("td", { class: "num" }, fmt.when(x.due)),
          h("td", {}, QUEUE[x.status] ?? x.status, x.note && h("div", { class: "small soft" }, outcomeName(x.note) === "אחר" ? x.note : outcomeName(x.note))), h("td", { class: "num" }, x.tries), h("td", {}, x.status === "waiting" && iconButton("להסיר מהתור", "x", { class: "slim", onclick: act(async () => { await api(`/api/outbox/${x.id}`, { method: "DELETE" }); draw(); }) })))))))),
      h("section", { class: "card" }, h("header", {}, h("h2", {}, "לא להתקשר אליהם"), block), !w.blocked.length ? h("p", { class: "pad soft" }, "מי שמבקש בשיחה שלא יתקשרו אליו נכנס לכאן לבד, והסוכן לא יחייג אליו יותר.")
        : w.blocked.map((x) => h("div", { class: "slot" }, h("span", { class: "grow" }, phone(x.phone), h("span", { class: "small soft" }, ` ${x.reason ?? ""}, ${fmt.when(x.at)}`)), button("להסיר", { class: "plain slim", onclick: act(async () => { await api("/api/blocked", { body: { phone: x.phone, remove: true } }); draw(); }) })))));
  }

  fill(root, heading("חיוג ללקוחות"), live({ quiet: true }),
    !ready && h("div", { class: "note warn", style: { marginBottom: "20px" } }, icon("triangle-alert"), h("div", {}, app.status.lines.length ? `הקו לא מחובר: ${app.status.lines.map((x) => x.problem).filter(Boolean).join(" ") || "מנסה להתחבר."}`
      : "כדי להתקשר ללקוחות צריך קו טלפון. ממלאים בקובץ sochen.yaml את השרת, המשתמש והסיסמה שקיבלתם מספק הטלפוניה, ומפעילים מחדש. ההסבר המלא במדריך, בפרק על הטלפון.")),
    h("div", { class: "two" }, h("section", { class: "card" }, h("header", {}, h("h2", {}, "שיחה אחת"), b && h("span", { class: "small soft" }, `בשם ${b.name}`)), once), h("section", { class: "card" }, h("header", {}, h("h2", {}, "רשימה של לקוחות"), b && h("span", { class: "small soft" }, `בשם ${b.name}`)), many)),
    h("div", { style: { height: "20px" } }), queue);
  const again = (e) => { if (e.detail.kind === "ended" && !queue.contains(document.activeElement)) draw(); };
  app.addEventListener("live", again);
  await draw();
  return () => app.removeEventListener("live", again);
}
