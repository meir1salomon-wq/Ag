// לקוחות שהשאירו פרטים, ומועדים שנקבעו
import { act, api, ask, button, empty, fill, fmt, h, icon, phone, toast } from "../ui.js";
import { app, heading } from "../main.js";

export default async function customers(root) {
  const body = h("div", { class: "stack" });
  fill(root, heading("לקוחות ויומן"), body);
  const file = (what) => h("a", { class: "btn slim", href: `/api/export/${what}.csv?business=${app.business}`, download: true }, icon("download"), "לאקסל");

  async function draw() {
    const w = await api(`/api/work?business=${app.business}`), many = !app.business && app.businesses.length > 1;
    const today = new Date(); today.setHours(0, 0, 0, 0);
    const next = w.bookings.filter((b) => b.status === "scheduled" && new Date(b.slot) >= today), days = Map.groupBy ? Map.groupBy(next, (b) => b.slot.slice(0, 10)) : group(next);
    const cancel = (b) => ask({ title: `לבטל את ${b.what || "הפגישה"} של ${b.name || "הלקוח"}?`, confirm: "לבטל את המועד", danger: true, build: () => h("p", {}, "המועד יתפנה ללקוחות אחרים. הסוכן לא מודיע על זה ללקוח."),
      async submit() { await api(`/api/bookings/${b.id}/cancel`, { method: "POST" }); toast("המועד התפנה."); draw(); } });
    fill(body,
      h("section", { class: "card" }, h("header", {}, h("h2", {}, "מועדים קרובים"), next.length > 0 && file("bookings")),
        !next.length ? empty("אין מועדים קרובים", "מועד שהסוכן קובע עם לקוח נכנס לכאן, והשעה נתפסת.")
          : [...days].map(([d, list]) => h("div", { class: "day" }, h("h3", {}, fmt.day(`${d}T12:00`)), list.map((b) => h("div", { class: "slot" }, h("time", { class: "num" }, fmt.time(b.slot)),
            h("div", { class: "grow" }, b.name || "ללא שם", " ", h("span", { class: "soft" }, b.what, b.people > 1 && ` · ${b.people} אנשים`, many && ` · ${app.name(b.business)}`), b.note && h("div", { class: "small soft" }, b.note)), b.phone && h("a", { href: `tel:${b.phone}` }, phone(b.phone)), button("ביטול", { class: "plain slim", onclick: () => cancel(b) }))), h("div", { style: { height: "10px" } })))),
      h("section", { class: "card" }, h("header", {}, h("h2", {}, "לקוחות"), w.leads.length > 0 && file("leads")),
        !w.leads.length ? empty("עוד אין לקוחות", "מי שמשאיר שם או טלפון בשיחה נשמר כאן, עם מה שעניין אותו.")
          : h("div", { class: "scroll" }, h("table", {}, h("thead", {}, h("tr", {}, ["שם", "טלפון", "מצב", "במה מתעניינים", "עדכון אחרון", ""].map((x, i) => h("th", { class: i === 2 || i === 4 ? "hide-narrow" : "" }, x)))),
            h("tbody", {}, w.leads.map((l) => h("tr", {}, h("td", {}, l.name || h("span", { class: "soft" }, "ללא שם"), many && h("div", { class: "small soft" }, app.name(l.business))), h("td", {}, phone(l.phone), l.email && h("div", { class: "small ltr" }, l.email)), h("td", { class: "hide-narrow" }, l.status), h("td", { class: "clip" }, l.interest, l.notes && h("div", { class: "small soft" }, l.notes)),
              h("td", { class: "num hide-narrow" }, h("a", { href: `#/calls/${l.call_id}` }, fmt.when(l.updated))), h("td", {}, l.phone && h("a", { class: "btn slim", href: `#/dial/${l.phone}/${encodeURIComponent(l.name ?? "")}`, "aria-label": `להתקשר אל ${l.name || l.phone}` }, icon("phone"))))))))));
  }
  await draw();
}

function group(list) {
  const m = new Map();
  for (const b of list) m.set(b.slot.slice(0, 10), [...(m.get(b.slot.slice(0, 10)) ?? []), b]);
  return m;
}
