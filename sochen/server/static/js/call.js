// שיחה קולית מהדפדפן: מיקרופון ורמקול מול השרת המקומי.

const socket = (path, params) => {
  const url = new URL(path, location.href);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  for (const [k, v] of Object.entries(params)) if (v) url.searchParams.set(k, v);
  return new WebSocket(url);
};

const MIC_ERRORS = {
  NotAllowedError: "אין הרשאה למיקרופון. לוחצים על סמל המנעול ליד הכתובת, מאשרים מיקרופון ומנסים שוב.",
  NotFoundError: "לא נמצא מיקרופון במחשב.",
  NotReadableError: "המיקרופון תפוס על ידי תוכנה אחרת.",
};

export class VoiceCall {
  /** ``on`` מקבלת כל אירוע: call, state, customer, agent, cut, timing, card, transfer, error, closed. ``level`` מקבלת נתיב ועוצמה. */
  constructor(params, on, level) { Object.assign(this, { params, on, level, muted: false, done: false }); }

  async start() {
    if (!navigator.mediaDevices?.getUserMedia || !window.AudioWorkletNode) {
      throw new Error("הדפדפן מאפשר מיקרופון רק בכתובת מאובטחת. במחשב שבו התוכנה מותקנת נכנסים דרך localhost, וממחשב אחר צריך HTTPS.");
    }
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } });
    } catch (e) { throw new Error(MIC_ERRORS[e.name] ?? `המיקרופון לא נפתח: ${e.message}`); }
    try {
      const ctx = this.ctx = new AudioContext({ latencyHint: "interactive" });
      await ctx.audioWorklet.addModule("/static/js/worklet.js");
      await ctx.resume();
      this.speaker = new AudioWorkletNode(ctx, "speaker", { numberOfInputs: 0, outputChannelCount: [1] });
      this.speaker.port.onmessage = ({ data }) => this.level(1, data * 5);
      this.speaker.connect(ctx.destination);
      this.mic = new AudioWorkletNode(ctx, "mic", { numberOfOutputs: 0 });
      this.mic.port.onmessage = ({ data }) => {
        if (this.muted) new Int16Array(data.pcm).fill(0);
        else this.level(0, data.level * 7);
        if (this.ws.readyState === WebSocket.OPEN) this.ws.send(data.pcm);
      };
      this.ws = socket("/ws/call", { ...this.params, rate: ctx.sampleRate });
      this.ws.binaryType = "arraybuffer";
      this.ws.onmessage = ({ data }) => {
        if (data instanceof ArrayBuffer) return this.speaker.port.postMessage(data, [data]);
        const e = JSON.parse(data);
        if (e.kind === "clear") this.speaker.port.postMessage("clear");
        else this.on(e);
      };
      this.ws.onclose = () => this.finish();
      ctx.createMediaStreamSource(this.stream).connect(this.mic);
    } catch (e) { this.finish(); throw e; }
  }

  digit(d) { this.ws?.readyState === WebSocket.OPEN && this.ws.send(JSON.stringify({ digit: d })); }

  hangup() {
    if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(JSON.stringify({ hangup: true }));
    this.speaker?.port.postMessage("clear");
    setTimeout(() => this.finish(), 1500);
  }

  finish() {
    if (this.done) return;
    this.done = true;
    this.stream?.getTracks().forEach((t) => t.stop());
    this.ws?.close();
    setTimeout(() => this.ctx?.close(), 300);
    this.on({ kind: "closed" });
  }
}

export class ChatCall {
  constructor(params, on) { Object.assign(this, { params, on, done: false }); }

  async start() {
    this.ws = socket("/ws/chat", this.params);
    this.ws.onmessage = ({ data }) => this.on(JSON.parse(data));
    this.ws.onclose = () => this.finish();
  }

  send(text) { this.ws.send(JSON.stringify({ text })); }

  hangup() { this.finish(); }

  finish() {
    if (this.done) return;
    this.done = true;
    this.ws?.close();
    this.on({ kind: "closed" });
  }
}
