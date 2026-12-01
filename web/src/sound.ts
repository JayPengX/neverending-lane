// Synthesized sound (no audio assets): the dun-dun-DUN sting, a reveal hit and a soft
// ambient pad for title cards and B-roll.
let ctx: AudioContext | null = null;
let master: GainNode | null = null;
let ambient: { stop: () => void } | null = null;
export let volume = 0.8;

export function unlock(): void {
  if (!ctx) {
    ctx = new AudioContext();
    master = ctx.createGain();
    master.gain.value = volume;
    master.connect(ctx.destination);
  }
  if (ctx.state === "suspended") void ctx.resume();
}

export function setVolume(v: number): void {
  volume = v;
  if (master) master.gain.value = v;
  document.querySelectorAll("audio").forEach((a) => ((a as HTMLAudioElement).volume = v));
}

function tone(freq: number, start: number, dur: number, type: OscillatorType = "sawtooth", gain = 0.25) {
  if (!ctx || !master) return;
  const o = ctx.createOscillator();
  const g = ctx.createGain();
  const f = ctx.createBiquadFilter();
  f.type = "lowpass";
  f.frequency.value = 900;
  o.type = type;
  o.frequency.value = freq;
  const t = ctx.currentTime + start;
  g.gain.setValueAtTime(0, t);
  g.gain.linearRampToValueAtTime(gain, t + 0.03);
  g.gain.exponentialRampToValueAtTime(0.001, t + dur);
  o.connect(f).connect(g).connect(master);
  o.start(t);
  o.stop(t + dur + 0.05);
}

export function sting(): void {
  // dun ... dun ... DUN
  tone(110, 0, 0.5);
  tone(103.8, 0.55, 0.5);
  tone(82.4, 1.15, 1.6, "sawtooth", 0.35);
  tone(41.2, 1.15, 1.8, "square", 0.12);
}

export function reveal(): void {
  tone(220, 0, 0.25, "triangle", 0.2);
  tone(277, 0.08, 0.3, "triangle", 0.18);
  tone(55, 0, 1.2, "sine", 0.3);
}

export function startAmbient(): void {
  if (!ctx || !master || ambient) return;
  const g = ctx.createGain();
  g.gain.value = 0.05;
  g.connect(master);
  const oscs = [196, 246.9, 293.7].map((f, i) => {
    const o = ctx!.createOscillator();
    o.type = "sine";
    o.frequency.value = f;
    const lfo = ctx!.createOscillator();
    const lg = ctx!.createGain();
    lfo.frequency.value = 0.07 + i * 0.03;
    lg.gain.value = 2;
    lfo.connect(lg).connect(o.frequency);
    o.connect(g);
    o.start();
    lfo.start();
    return [o, lfo];
  });
  ambient = { stop: () => { oscs.flat().forEach((o) => o.stop()); g.disconnect(); } };
}

export function stopAmbient(): void {
  ambient?.stop();
  ambient = null;
}
