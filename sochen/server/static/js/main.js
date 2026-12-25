import { api, ApiError, button, fill, h, icon, iconButton, toast } from "./ui.js";
import talk from "./pages/talk.js";
import overview from "./pages/overview.js";
import calls from "./pages/calls.js";
import work from "./pages/work.js";
import customers from "./pages/customers.js";
import dial from "./pages/dial.js";
import business from "./pages/business.js";
import setup from "./pages/setup.js";

const PAGES = {
  talk: { title: "שיחה עם הסוכן", short: "שיחה", icon: "phone-call", render: talk },
  overview: { title: "מבט על", short: "מבט על", icon: "chart-column", render: overview },
  work: { title: "לטיפול", short: "לטיפול", icon: "clipboard-check", render: work },
  calls: { title: "שיחות", short: "שיחות", icon: "audio-lines", render: calls },
  customers: { title: "לקוחות ויומן", short: "לקוחות", icon: "users", render: customers },
  dial: { title: "חיוג ללקוחות", short: "חיוג", icon: "phone-outgoing", render: dial },
  business: { title: "הגדרת העסק", short: "העסק", icon: "store", render: business },
  setup: { title: "התקנה", short: "התקנה", icon: "download", render: setup, when: (st) => st.setup },
};

/** מה שכל המסכים חולקים: מצב המערכת, העסק הנבחר, ואירועים חיים. */
export const app = new (class extends EventTarget {
  status = null;
  business = localStorage.getItem("business") ?? "";      // ריק = כל העסקים
  get businesses() { return this.status?.businesses ?? []; }
  /** העסק הנבחר, או הראשון ברשימה למסכים שחייבים עסק אחד. */
  get current() { return this.businesses.find((b) => b.id === this.business) ?? this.businesses[0]; }
  name(id) { return this.businesses.find((b) => b.id === id)?.name ?? id; }
  choose(id) { this.business = id; localStorage.setItem("business", id); }
  async refresh() {
    this.status = await api("/api/status");
    if (this.business && !this.businesses.some((b) => b.id === this.business) && !this.status.broken[this.business]) this.choose("");
    drawSide();
  }
  async count() {
    try {
      const w = await api(`/api/work?business=${this.business}`);
      this.waiting = w.tickets.filter((t) => t.status === "open").length + w.gaps.length;
      drawSide();
    } catch { /* השרת לא זמין. ההודעה כבר מוצגת במקום אחר */ }
  }
})();

const root = document.getElementById("app");
const side = h("aside", { class: "side" }), main = h("main", { class: "main", id: "main", tabindex: "-1" });
let leave = null, page = "";

function drawSide() {
  const st = app.status;
  if (!st) return;
  const lines = st.lines, down = lines.filter((x) => !x.connected);
  const problems = Object.values(st.problems);
  const line = (cls, ico, text, title) => h("span", { class: cls, title }, icon(ico), h("span", {}, text));
  fill(side,
    h("div", { class: "brand" }, h("img", { src: "/static/favicon.svg", alt: "" }), "סוכן"),
    h("nav", { class: "nav", "aria-label": "ניווט ראשי" }, Object.entries(PAGES).filter(([id, p]) => !p.when || p.when(st) || id === page).map(([id, p]) =>
      h("a", { href: `#/${id}`, "aria-current": id === page ? "page" : null }, icon(p.icon), p.short,
        id === "work" && app.waiting > 0 && h("span", { class: "count", "aria-label": `${app.waiting} ממתינים` }, app.waiting)))),
    h("div", { class: "health" },
      st.loading ? line("", "clock", "המודלים נטענים")
        : st.setup ? h("a", { class: "warn", href: "#/setup" }, icon("download"), h("span", {}, "צריך להשלים את ההתקנה"))
        : problems.length ? problems.map((p) => line("bad", "circle-alert", p))
          : line("ok", "circle-check", "הסוכן מוכן", st.model || "מצב קל"),
      !lines.length ? line("", "phone", "אין קו טלפון")
        : down.length ? down.map((x) => line("bad", "phone-off", `${x.name}: ${x.problem || "מתחבר"}`))
          : line("ok", "phone", lines.length > 1 ? `${lines.length} קווי טלפון מחוברים` : "קו הטלפון מחובר"),
      h("span", {}, button("בהיר או כהה", { class: "slim plain", onclick: flip }, "sun"))));
}

function flip() {
  const el = document.documentElement;
  const dark = el.dataset.theme ? el.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
  el.dataset.theme = dark ? "light" : "dark";
  localStorage.setItem("theme", el.dataset.theme);
  dispatchEvent(new Event("resize"));
}

/** כותרת המסך: שם, בחירת עסק, ופעולות. ``all`` מאפשר לבחור את כל העסקים יחד. */
export function heading(title, { all = true, extra = [] } = {}) {
  const pick = (app.businesses.length > 1 || !all) && h("select", { class: "pick", "aria-label": "עסק", onchange: (e) => { app.choose(e.target.value); app.count(); route(); } },
    all && h("option", { value: "" }, "כל העסקים"),
    app.businesses.map((b) => h("option", { value: b.id }, b.name)));
  if (pick) pick.value = all ? app.business : app.current?.id ?? "";
  return h("div", { class: "head" }, h("h1", {}, title), extra, pick);
}

async function route() {
  const [id, ...rest] = location.hash.replace(/^#\//, "").split("/");
  const p = PAGES[id] ?? PAGES.talk;
  leave?.();
  leave = null;
  page = PAGES[id] ? id : "talk";
  document.title = `${p.title} · סוכן`;
  drawSide();
  const box = h("div", { class: "wide" });
  const mine = page + rest.join("/");
  fill(main, box);
  try {
    const off = await p.render(box, rest.map(decodeURIComponent), p.title);
    if (box.isConnected) leave = off; else off?.();
  } catch (e) {
    if (e.status === 401) return;
    if (!(e instanceof ApiError)) console.error(e);
    if (box.isConnected) fill(box, h("div", { class: "note bad" }, icon("circle-alert"), h("span", {}, e.message)), h("p", { style: { marginTop: "14px" } }, button("לנסות שוב", { onclick: route })));
  }
  if (mine) main.scrollTop = 0;
}
export const reload = route;

// ---------- אירועים חיים

let retry = 1000;
function watch() {
  const url = new URL("/ws/watch", location.href);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  const ws = new WebSocket(url);
  ws.onopen = () => { if (retry > 1000) app.refresh().then(route).catch(() => {}); retry = 1000; };
  ws.onmessage = ({ data }) => {
    const e = JSON.parse(data);
    if (e.kind === "status") app.refresh();
    if (e.kind === "ended") app.count();
    if (e.kind === "refused") toast(e.text, false);
    app.dispatchEvent(Object.assign(new Event("live"), { detail: e }));
  };
  ws.onclose = () => { setTimeout(watch, retry); retry = Math.min(retry * 2, 15000); };
}

// ---------- כניסה

function login() {
  if (document.querySelector(".login")) return;
  leave?.();
  leave = null;
  const error = h("p", { class: "bad small", role: "alert" });
  const secret = h("input", { type: "password", name: "password", autocomplete: "current-password", required: true, "aria-label": "סיסמה" });
  fill(root, h("div", { class: "login" }, h("form", {
    class: "card", onsubmit: async (e) => {
      e.preventDefault();
      try { await api("/api/login", { body: { password: secret.value } }); location.reload(); } catch (err) { error.textContent = err.message; secret.select(); }
    },
  }, h("div", { class: "brand", style: { padding: 0 } }, h("img", { src: "/static/favicon.svg", alt: "" }), "סוכן"), h("label", { class: "field" }, h("span", {}, "סיסמה"), secret), error,
  h("button", { class: "btn primary", type: "submit" }, "כניסה"))));
  secret.focus();
}

addEventListener("need-login", login);
addEventListener("hashchange", () => { route(); main.focus({ preventScroll: true }); });

(async () => {
  try {
    await app.refresh();
  } catch (e) {
    if (e.status !== 401) fill(root, h("div", { class: "login" }, h("div", { class: "empty" }, h("strong", {}, "אין חיבור לשרת"), h("p", {}, e.message), button("לנסות שוב", { onclick: () => location.reload() }))));
    return;
  }
  fill(root, h("div", { class: "shell" }, side, main));
  if (app.status.setup && !location.hash) location.replace("#/setup");
  watch();
  app.count();
  route();
})();
