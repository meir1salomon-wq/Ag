// שמע בזמן אמת, בחוט נפרד מהמסך. המיקרופון נשלח בחבילות של 20 אלפיות שנייה, והדיבור של הסוכן מתנגן מתור.

const loudness = (x) => { let sum = 0; for (let i = 0; i < x.length; i++) sum += x[i] * x[i]; return Math.sqrt(sum / x.length); };

class Mic extends AudioWorkletProcessor {
  constructor() {
    super();
    this.block = new Float32Array(Math.round(sampleRate / 50));
    this.used = 0;
  }

  process([input]) {
    const x = input[0];
    if (!x) return true;
    for (let i = 0; i < x.length; i++) {
      this.block[this.used++] = x[i];
      if (this.used === this.block.length) {
        const pcm = new Int16Array(this.used);
        for (let j = 0; j < this.used; j++) pcm[j] = Math.max(-1, Math.min(1, this.block[j])) * 32767;
        this.port.postMessage({ pcm: pcm.buffer, level: loudness(this.block) }, [pcm.buffer]);
        this.used = 0;
      }
    }
    return true;
  }
}

class Speaker extends AudioWorkletProcessor {
  constructor() {
    super();
    this.queue = [];
    this.at = 0;
    this.gain = 1;
    this.fading = false;
    this.afterClear = [];
    this.meter = [];
    this.port.onmessage = ({ data }) => {
      if (data === "clear") {
        this.afterClear = [];
        this.fading = this.queue.length > 0;
        if (!this.fading) this.gain = 1;
      } else (this.fading ? this.afterClear : this.queue).push(new Int16Array(data));
    };
  }

  process(_, [output]) {
    const out = output[0];
    for (let i = 0; i < out.length; i++) {
      if (this.fading && (this.gain -= 1 / (sampleRate * 0.012)) <= 0) {     // עצירה תוך 12 אלפיות שנייה, בלי נקישה
        this.queue = this.afterClear;
        this.afterClear = [];
        this.at = 0;
        this.gain = 1;
        this.fading = false;
      }
      if (!this.queue.length) { out[i] = 0; continue; }
      out[i] = (this.queue[0][this.at] / 32768) * this.gain;
      if (++this.at >= this.queue[0].length) { this.queue.shift(); this.at = 0; }
    }
    this.meter.push(loudness(out));
    if (this.meter.length >= 8) {
      this.port.postMessage(Math.max(...this.meter));
      this.meter = [];
    }
    return true;
  }
}

registerProcessor("mic", Mic);
registerProcessor("speaker", Speaker);
