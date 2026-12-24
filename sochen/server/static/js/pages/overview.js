// מבט על: מה קורה עכשיו, ואיך הולך לאורך זמן
import { api, button, empty, fill, fmt, h, icon, phone, segmented } from "../ui.js";
import { channel, channelIcon, objection, outcome, outcomeName } from "../labels.js";
import { chart, daily, ranked } from "../charts.js";
import { app, heading } from "../main.js";
import { live } from "../live.js";

let days = 30;

function change(now, before, text = (n) => fmt.num(n)) {
  if (!before) return "אין נתונים מהתקופה הקודמת";
  const d = now - before;
  return d === 0 ? "כמו בתקופה הקודמת" : `${text(Math.abs(d))} ${d > 0 ? "יותר" : "פחות"} מהתקופה הקודמת`;
}

export default async function overview(root) {
  const body = h("div", { class: "stack" }), q = () => `business=${app.business}`;
  fill(root, heading("מבט על", { extra: segmented([[7, "שבוע"], [30, "חודש"], [90, "שלושה חודשים"]], days, (v) => { days = v; draw(); }, "תקופה") }), live({ quiet: true }), body);

  async function draw() {
    const [st, recent] = await Promise.all([api(`/api/stats?${q()}&days=${days}`), api(`/api/calls?${q()}&limit=6`)]);
    if (!st.calls && !recent.length) {
      fill(body, h("div", { class: "card" }, empty("עוד לא היו שיחות", "אחרי השיחה הראשונה יופיעו כאן התוצאות, ההתנגדויות של הלקוחות ומהירות התגובה.", h("a", { class: "btn primary", href: "#/talk" }, "לשיחה ראשונה"))));
      return;
    }
    const answer = st.answer_wait ?? st.wait;                 // בשיחות ישנות נמדד רק הזמן עד הקול הראשון
    const rate = (x) => (x.talks ? Math.round((100 * x.won) / x.talks) : 0), was = st.before;
    const kpi = (label, value, delta) => h("div", { class: "kpi" }, h("div", { class: "label" }, label), h("div", { class: "value" }, value), h("div", { class: "delta" }, delta));
    fill(body,
      h("section", { class: "card kpis", "aria-label": "מספרים עיקריים" },
        kpi("שיחות עם לקוחות", fmt.num(st.talks), change(st.talks, was.talks)),
        kpi("הגיעו למטרה", fmt.percent(st.won, st.talks), was.talks ? change(rate(st), rate(was), (n) => `${n} נקודות`) : `${fmt.num(st.won)} שיחות`),
        kpi("זמן עד תשובה", answer == null ? "אין נתונים" : [fmt.num(answer), h("small", {}, " שניות")],
          st.answer_wait == null || st.wait == null ? "ברוב השיחות, מהרגע שהלקוח סיים" : `ותגובה ראשונה תוך ${fmt.num(st.wait)} שנ׳`),
        kpi("זמן שיחה", [fmt.num(Math.round(st.seconds / 60)), h("small", {}, " דקות")], st.talks ? `${fmt.length(st.seconds / st.talks)} בממוצע` : "")),
      chart("שיחות לפי יום", () => daily(st.daily), ["יום", "שיחות", "הגיעו למטרה"], st.daily.filter((d) => d[1]).reverse().map(([d, c, w]) => [fmt.day(d), c, w])),
      h("div", { class: "two" },
        bars("איך השיחות נגמרו", Object.entries(st.outcomes).map(([k, v]) => ({ name: outcomeName(k), value: v })), (x) => [`${x.value} שיחות`, `${fmt.percent(x.value, st.calls)} מכל השיחות`], ["תוצאה", "שיחות"], (x) => [x.name, x.value]),
        bars("מה מעכב לקוחות", Object.entries(st.objections).map(([k, [n, won]]) => ({ name: objection(k), value: n, won })), (x) => [`עלה ב-${x.value} שיחות`, `${x.won} מהן הגיעו למטרה בכל זאת`], ["סיבה", "שיחות", "הגיעו למטרה בכל זאת"], (x) => [x.name, x.value, x.won], "אף לקוח עוד לא הביע הסתייגות.")),
      recent.length > 0 && h("section", { class: "card" }, h("header", {}, h("h2", {}, "שיחות אחרונות"), h("a", { href: "#/calls" }, "לכל השיחות")),
        recent.map((c) => h("a", { class: "item", href: `#/calls/${c.id}`, style: { textDecoration: "none", color: "inherit" } }, icon(channelIcon(c)),
          h("div", { class: "grow" }, h("div", {}, c.name || (c.phone ? phone(c.phone) : channel(c))), h("p", { class: "small soft" }, c.summary)),
          h("div", { style: { textAlign: "end" } }, outcome(c.outcome), h("div", { class: "small soft num" }, fmt.when(c.started)))))));
  }

  const bars = (title, items, detail, head, row, none) => (items.length ? chart(title, () => ranked(items, detail), head, items.map(row))
    : h("section", { class: "card" }, h("header", {}, h("h2", {}, title)), h("p", { class: "pad soft" }, none ?? "אין נתונים בתקופה הזאת.")));
  const again = (e) => { if (e.detail.kind === "ended") draw(); };
  app.addEventListener("live", again);
  await draw();
  return () => app.removeEventListener("live", again);
}
