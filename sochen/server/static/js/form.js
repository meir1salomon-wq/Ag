// טופס שנבנה מתוך תיאור של שדות. הערכים נערכים ישירות בתוך אובייקט הנתונים של העסק.
import { button, fill, h, icon, iconButton } from "./ui.js";

const blank = (v) => v === undefined || v === null || v === "" || (Array.isArray(v) && !v.length) || (typeof v === "object" && !Object.keys(v).length);

/** גישה לשדה לפי נתיב כמו "agent.name". כתיבה יוצרת את מה שחסר בדרך, וערך ריק מוחק את השדה. */
export function ref(root, path, changed) {
  const keys = path.split("."), last = keys.pop();
  return {
    get: () => keys.reduce((o, k) => o?.[k], root)?.[last],
    set(v) {
      if (blank(v)) { const o = keys.reduce((x, k) => x?.[k], root); if (o) delete o[last]; } else keys.reduce((o, k) => (o[k] ??= {}), root)[last] = v;
      changed();
    },
  };
}

const wrap = (f, control) => h(f.type === "list" || f.type === "hours" || f.type === "lines" || f.type === "many" ? "div" : "label", { class: `field ${f.wide || ["long", "list", "lines", "hours", "tags", "many"].includes(f.type) ? "full" : ""}` },
  f.label && h("span", {}, f.label), control, f.hint && h("small", {}, f.hint));

const DAYS = ["ראשון", "שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת"];

const CONTROLS = {
  text: (f, r) => h("input", { value: r.get() ?? "", placeholder: f.placeholder, dir: f.dir, oninput: (e) => r.set(e.target.value) }),
  long: (f, r) => h("textarea", { value: String(r.get() ?? "").trim(), rows: f.rows ?? 3, placeholder: f.placeholder, oninput: (e) => r.set(e.target.value) }),
  number: (f, r) => h("input", { type: "number", step: f.step ?? "any", min: 0, value: r.get() ?? "", placeholder: f.placeholder, oninput: (e) => r.set(e.target.value === "" ? undefined : +e.target.value) }),
  tags: (f, r) => h("input", { value: (r.get() ?? []).join(", "), placeholder: f.placeholder, oninput: (e) => r.set(e.target.value.split(",").map((x) => x.trim()).filter(Boolean)) }),
  bool: (f, r) => h("span", { class: "check" }, h("input", { type: "checkbox", checked: r.get() ?? f.value ?? false, onchange: (e) => r.set(e.target.checked) }), f.text),
  choice(f, r) {
    const el = h("select", { onchange: (e) => r.set(e.target.value) });
    const draw = () => { fill(el, (typeof f.options === "function" ? f.options() : f.options).map(([v, t]) => h("option", { value: v }, t))); el.value = r.get() ?? f.value ?? ""; };
    if (typeof f.options === "function") el.addEventListener("focus", draw);
    draw();
    return el;
  },
  many: (f, r) => h("div", { class: "row wrap" }, f.options.map(([v, t]) => h("label", { class: "check" }, h("input", { type: "checkbox", checked: (r.get() ?? f.value ?? []).includes(v), onchange: (e) => {
    const now = new Set(r.get() ?? f.value ?? []);
    now[e.target.checked ? "add" : "delete"](v);
    r.set(f.options.map(([x]) => x).filter((x) => now.has(x)));
  } }), t))),
  lines(f, r) {
    const box = h("div", { class: "stack tight" });
    const draw = (focus) => {
      const list = r.get() ?? [];
      fill(box, list.map((v, i) => h("div", { class: "row" }, h("input", { value: v, "aria-label": `${f.label ?? f.item} ${i + 1}`, oninput: (e) => { list[i] = e.target.value; r.set(list); }, onblur: (e) => { if (!e.target.value.trim() && list.length > i) { list.splice(i, 1); r.set(list); draw(); } } }),
        iconButton("להסיר", "x", { class: "slim", onclick: () => { list.splice(i, 1); r.set(list); draw(); } }))),
      h("div", {}, button(f.add ?? "להוסיף", { class: "slim", onclick: () => { r.set([...list, " "]); draw(true); } }, "plus")));
      if (focus) { const inputs = box.querySelectorAll("input"), el = inputs[inputs.length - 1]; el.value = ""; el.focus(); }
    };
    draw();
    return box;
  },
  hours(f, r) {
    const now = () => ({ ...(r.get() ?? {}) });
    return h("div", { class: "stack tight" }, DAYS.map((d) => {
      const [from, to] = String(now()[d] ?? "").split("-"), open = !!now()[d];
      const a = h("input", { type: "time", value: (from || "09:00").padStart(5, "0"), "aria-label": `${d}, פתיחה` }), b = h("input", { type: "time", value: (to || "17:00").padStart(5, "0"), "aria-label": `${d}, סגירה` });
      const on = h("input", { type: "checkbox", checked: open });
      const times = h("span", { class: "row", hidden: !open }, a, "עד", b), shut = h("span", { class: "soft", hidden: open }, "סגור");
      const save = () => {
        const v = now();
        if (on.checked && a.value && b.value) v[d] = `${a.value}-${b.value}`; else delete v[d];
        times.hidden = !on.checked;
        shut.hidden = on.checked;
        r.set(Object.fromEntries(DAYS.filter((x) => v[x]).map((x) => [x, v[x]])));
      };
      for (const el of [a, b, on]) el.addEventListener("change", save);
      return h("div", { class: "row", style: { minHeight: "38px" } }, h("label", { class: "check", style: { width: "92px" } }, on, d), times, shut);
    }));
  },
  list(f, r) {
    const box = h("div", { class: "stack tight" });
    const draw = (focus) => {
      const list = r.get() ?? [];
      const open = new Set([...box.querySelectorAll(":scope > details")].filter((d) => d.open).map((d) => d.item));
      fill(box, list.map((item, i) => {
        const name = h("span", { class: "name" }), title = () => { name.textContent = f.title(item) || `${f.one} ${i + 1}`; };
        title();
        const row = h("details", { class: "rowbox", open: open.has(item) || (focus && i === list.length - 1) }, h("summary", {}, icon("chevron-left"), name,
          iconButton(`להסיר ${f.one}`, "trash-2", { class: "slim", onclick: (e) => { e.preventDefault(); list.splice(i, 1); r.set(list); draw(); } })));
        const inside = h("div", { class: "formgrid" });
        const show = () => { if (row.open && !inside.childElementCount) fill(inside, fields(typeof f.fields === "function" ? f.fields(item, list, draw) : f.fields, item, () => { r.set(list); title(); })); };
        row.item = item;
        row.append(inside);
        row.addEventListener("toggle", show);
        show();
        return row;
      }),
      h("div", {}, button(`להוסיף ${f.one}`, { class: "slim", onclick: () => { r.set([...list, f.make?.(list) ?? { _: "" }]); draw(true); } }, "plus")));
      if (focus) box.querySelector(":scope > details:last-of-type")?.querySelector("input, textarea, select")?.focus();
    };
    draw();
    return box;
  },
  pairs(f, r) {
    const box = h("div", { class: "stack tight" }), rows = Object.entries(r.get() ?? {});
    const save = () => r.set(Object.fromEntries(rows.filter(([a, b]) => a.trim() && b.trim())));
    const draw = () => fill(box, rows.map((p, i) => h("div", { class: "row" }, h("input", { value: p[0], placeholder: f.from, "aria-label": f.from, oninput: (e) => { p[0] = e.target.value; save(); } }), h("input", { value: p[1], placeholder: f.to, "aria-label": f.to, oninput: (e) => { p[1] = e.target.value; save(); } }),
      iconButton("להסיר", "x", { class: "slim", onclick: () => { rows.splice(i, 1); save(); draw(); } }))), h("div", {}, button("להוסיף", { class: "slim", onclick: () => { rows.push(["", ""]); draw(); } }, "plus")));
    draw();
    return box;
  },
};

export const fields = (list, data, changed) => list.filter(Boolean).map((f) => wrap(f, f.control ? f.control(ref(data, f.key, changed)) : CONTROLS[f.type ?? "text"](f, ref(data, f.key, changed))));

/** מנקה לפני שמירה: רווחים מיותרים, שורות ריקות ושדות עזר של הטופס. */
export function clean(x) {
  if (typeof x === "string") return x.trim();
  if (Array.isArray(x)) return x.map(clean).filter((v) => !blank(v));
  if (x && typeof x === "object") return Object.fromEntries(Object.entries(x).filter(([k]) => k !== "_").map(([k, v]) => [k, clean(v)]).filter(([, v]) => !blank(v)));
  return x;
}
