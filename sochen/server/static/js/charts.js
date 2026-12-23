// תרשימים קטנים: עמודות לפי יום, ורשימות מדורגות. לכל אחד יש פירוט במעבר עכבר או מקלדת, וגם תצוגת טבלה.
import { fill, fmt, h, s } from "./ui.js";

let tip = null;
const hide = () => { tip?.remove(); tip = null; };
function show(target, ...lines) {
  hide();
  tip = h("div", { class: "tip", role: "tooltip" }, lines);
  document.body.append(tip);
  const r = target.getBoundingClientRect(), t = tip.getBoundingClientRect();
  tip.style.left = `${Math.max(8, Math.min(innerWidth - t.width - 8, r.left + r.width / 2 - t.width / 2))}px`;
  tip.style.top = `${r.top - t.height - 8 > 8 ? r.top - t.height - 8 : r.bottom + 8}px`;
}
const hover = (...lines) => ({ onmouseenter: (e) => show(e.currentTarget, ...lines()), onfocus: (e) => show(e.currentTarget, ...lines()), onmouseleave: hide, onblur: hide });
const listen = (el, events) => { for (const [k, f] of Object.entries(events)) el.addEventListener(k.slice(2), f); return el; };

/** כרטיס תרשים עם מעבר לטבלה. ``head`` ו-``rows`` הם תוכן הטבלה. */
export function chart(title, body, head, rows, note) {
  let table = false;
  const view = h("div", {}), toggle = h("button", { type: "button", class: "btn plain slim", onclick: () => { table = !table; draw(); } });
  function draw() {
    toggle.textContent = table ? "תרשים" : "טבלה";
    fill(view, table ? h("div", { class: "scroll" }, h("table", {}, h("thead", {}, h("tr", {}, head.map((x) => h("th", {}, x)))), h("tbody", {}, rows.map((r) => h("tr", {}, r.map((x) => h("td", { class: "num" }, x))))))) : h("div", { class: "chart" }, body()));
  }
  draw();
  return h("section", { class: "card" }, h("header", {}, h("h2", {}, title), toggle), view, note && h("p", { class: "pad small soft", style: { paddingTop: 0 } }, note));
}

function ticks(max) {
  const step = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000].find((x) => max / x <= 4) ?? 10000;
  return Array.from({ length: Math.ceil(max / step) + 1 }, (_, i) => i * step);
}

/** עמודה לכל יום: למטה השיחות שהגיעו למטרה, ומעליהן השאר. */
export function daily(days) {
  const box = h("div", {});
  const draw = () => {
    const W = Math.max(280, box.clientWidth), H = 196, left = 34, bottom = 24, top = 8;
    const marks = ticks(Math.max(4, ...days.map((d) => d[1]))), max = marks.at(-1), y = (v) => top + (H - top - bottom) * (1 - v / max);
    const slot = (W - left) / days.length, wide = Math.min(24, Math.max(2, slot * 0.64)), every = Math.ceil(days.length / Math.max(2, Math.floor((W - left) / 62)));
    const cap = (x, a, b, color) => {                      // קצה מעוגל למעלה, ישר בבסיס
      const r = Math.min(4, wide / 2, b - a);
      return s("path", { fill: color, d: `M${x} ${b}V${a + r}Q${x} ${a} ${x + r} ${a}H${x + wide - r}Q${x + wide} ${a} ${x + wide} ${a + r}V${b}Z` });
    };
    fill(box, s("svg", { class: "cols", viewBox: `0 0 ${W} ${H}`, role: "group", "aria-label": "שיחות לפי יום" },
      marks.map((v) => [s("line", { x1: left, x2: W, y1: y(v), y2: y(v), stroke: "var(--grid)" }), s("text", { x: left - 8, y: y(v) + 4, "text-anchor": "end" }, fmt.num(v))]),
      days.map(([d, calls, won], i) => {
        const x = left + slot * i + (slot - wide) / 2, rest = calls - won, split = y(won), gap = won && rest ? 2 : 0;
        return listen(s("g", { class: "day", tabindex: calls ? 0 : -1, "aria-label": `${fmt.day(d)}: ${calls} שיחות, ${won} הגיעו למטרה` },
          s("rect", { class: "hit", x: left + slot * i, y: top, width: slot, height: H - top - bottom }),
          rest > 0 && cap(x, y(calls), split - gap, "var(--quiet)"),
          won > 0 && (rest ? s("rect", { x, y: split, width: wide, height: y(0) - split, fill: "var(--series)" }) : cap(x, split, y(0), "var(--series)")),
          i % every === 0 && s("text", { x: left + slot * (i + 0.5), y: H - 6, "text-anchor": "middle" }, fmt.short(d))),
        hover(() => [h("strong", {}, fmt.day(d)), h("div", {}, `${calls} שיחות`), h("div", {}, `${won} הגיעו למטרה`)]));
      })));
  };
  new ResizeObserver(() => box.isConnected && draw()).observe(box);
  return [h("div", { class: "legend" }, h("span", {}, h("i", { style: { background: "var(--series)" } }), "הגיעו למטרה"), h("span", {}, h("i", { style: { background: "var(--quiet)" } }), "שאר השיחות")), box];
}

/** רשימה מדורגת: שם, פס, מספר. ``detail`` מחזירה את שורות הפירוט. */
export function ranked(items, detail) {
  const max = Math.max(1, ...items.map((x) => x.value));
  return h("ul", { class: "bars" }, items.map((x) => h("li", { tabindex: 0, ...hover(() => [h("strong", {}, x.name), ...detail(x).map((t) => h("div", {}, t))]) },
    h("span", {}, x.name), h("span", { class: "track" }, h("span", { class: "bar", style: { width: `${(82 * x.value) / max}%` } }), h("span", { class: "num" }, fmt.num(x.value))))));
}
