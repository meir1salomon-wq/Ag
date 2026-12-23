// רצועת הקצב: שני נתיבים, הלקוח למעלה והסוכן למטה. רואים מי מדבר, כמה זמן עבר עד שענו, ומי נכנס לדברי מי.

const css = (el, name) => getComputedStyle(el).getPropertyValue(name).trim();

function prepare(canvas) {
  const ratio = devicePixelRatio || 1, { width, height } = canvas.getBoundingClientRect();
  if (canvas.width !== Math.round(width * ratio) || canvas.height !== Math.round(height * ratio)) {
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
  }
  const g = canvas.getContext("2d");
  g.setTransform(ratio, 0, 0, ratio, 0, 0);
  g.clearRect(0, 0, width, height);
  return [g, width, height];
}

function bar(g, x, middle, up, level, room, color, width) {
  const tall = Math.max(level > 0.02 ? 3 : 1.5, Math.min(1, level) * room);
  g.fillStyle = color;
  g.beginPath();
  g.roundRect(x, up ? middle - 3 - tall : middle + 3, width, tall, Math.min(1.5, width / 2));
  g.fill();
}

const STEP = 0.09, WIDTH = 3, GAP = 1.5;

export class LiveStrip {
  constructor(canvas) {
    this.canvas = canvas;
    this.rows = [];
    this.now = [0, 0];
    this.running = true;
    this.last = performance.now();
    const loop = (t) => {
      if (!this.running) return;
      while (t - this.last >= STEP * 1000) {
        this.last += STEP * 1000;
        this.rows.push(this.now);
        this.now = [0, 0];
        if (this.rows.length > 1200) this.rows.splice(0, 600);
      }
      this.draw();
      requestAnimationFrame(loop);
    };
    requestAnimationFrame(loop);
  }

  level(lane, value) { this.now[lane] = Math.max(this.now[lane], value); }

  draw() {
    const [g, width, height] = prepare(this.canvas);
    const colors = [css(this.canvas, "--customer"), css(this.canvas, "--series")], middle = height / 2, room = middle - 8;
    const fit = Math.floor(width / (WIDTH + GAP)), rows = this.rows.slice(-fit);
    rows.forEach((r, i) => {
      const x = width - (rows.length - i) * (WIDTH + GAP);
      bar(g, x, middle, true, r[0], room, colors[0], WIDTH);
      bar(g, x, middle, false, r[1], room, colors[1], WIDTH);
    });
  }

  stop() { this.running = false; }
}

/** רצועה של שיחה מוקלטת, עם סימון של הנקודה המושמעת. ``wave`` הוא זוג רשימות של עוצמות, 0 עד 100. */
export function drawWave(canvas, wave, progress = 0) {
  const [g, width, height] = prepare(canvas);
  const [customer, agent] = wave, middle = height / 2, room = middle - 5, fit = Math.max(1, Math.floor(width / (WIDTH + GAP)));
  const colors = [css(canvas, "--customer"), css(canvas, "--series")], faded = css(canvas, "--quiet");
  for (let i = 0; i < fit; i++) {
    const a = Math.floor((i * customer.length) / fit), b = Math.max(a + 1, Math.floor(((i + 1) * customer.length) / fit));
    const top = Math.max(0, ...customer.slice(a, b)) / 100, low = Math.max(0, ...agent.slice(a, b)) / 100, past = i / fit <= progress;
    bar(g, i * (WIDTH + GAP), middle, true, top, room, past ? colors[0] : faded, WIDTH);
    bar(g, i * (WIDTH + GAP), middle, false, low, room, past ? colors[1] : faded, WIDTH);
  }
}
