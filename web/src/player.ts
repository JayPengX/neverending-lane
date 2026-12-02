// A video-style player for the show. An episode is a timeline of scenes; every scene is
// cut into segments (time card, shots, a short tail). The clock can be paused, sought and
// skipped, and render(t) redraws the stage, captions and voice for any moment in time.
import { preloadScene } from "./assets";
import * as sound from "./sound";
import { Stage } from "./stage";
import type { CastMember, LocationInfo, Scene, Shot } from "./types";

export interface CaptionUI {
  wrap: HTMLElement; name: HTMLElement; text: HTMLElement; sub: HTMLElement;
  card: HTMLElement; cardText: HTMLElement;
}

const CARD_S = 3;

type SegKind = "card" | "shot" | "tail";
interface Seg { kind: SegKind; at: number; end: number; shot?: Shot; last?: boolean }
export interface Item { scene: Scene; start: number; dur: number; segs: Seg[] }

function segments(scene: Scene): { segs: Seg[]; dur: number } {
  const segs: Seg[] = [];
  let t = 0;
  if (scene.kind === "scene" && scene.card) { segs.push({ kind: "card", at: 0, end: CARD_S }); t = CARD_S; }
  scene.shots.forEach((shot, i) => {
    const d = Math.max(0.6, shot.duration_s || 0);
    segs.push({ kind: "shot", at: t, end: t + d, shot, last: i === scene.shots.length - 1 });
    t += d;
  });
  const tail = scene.cliffhanger ? 1.6 : 0.6;
  segs.push({ kind: "tail", at: t, end: t + tail });
  return { segs, dur: t + tail };
}

export class Player {
  items: Item[] = [];
  total = 0;
  pos = 0;
  playing = false;
  /** Live broadcasts: how far the viewer may go (seconds). Infinity for finished episodes. */
  edge = Infinity;
  /** More scenes may still arrive (live episode not finished). */
  open = false;
  showSubs = true;
  locations: LocationInfo[] = [];
  onScene: (s: Scene | null) => void = () => {};
  onTick: () => void = () => {};
  onEnded: () => void = () => {};
  onWaiting: (waiting: boolean) => void = () => {};

  private cur = -1;
  private seg: Seg | null = null;
  private audio: HTMLAudioElement | null = null;
  private audioTok = 0;
  private typing: number | undefined;
  private clock: number | undefined;
  private last = 0;
  private waiting = false;
  private ended = false;

  constructor(private stage: Stage, private ui: CaptionUI) {}

  // ------------------------------------------------------------- timeline
  load(scenes: Scene[], pos = 0) {
    this.reset();
    for (const s of scenes) this.append(s);
    this.seek(pos);
  }

  append(scene: Scene): Item | null {
    if (this.items.some((i) => i.scene.scene_id === scene.scene_id)) return null;
    const { segs, dur } = segments(scene);
    const it: Item = { scene, start: this.total, dur, segs };
    this.items.push(it);
    this.total += dur;
    void preloadScene(scene, 20000);
    if (this.waiting && this.pos >= it.start - 0.01) { this.setWaiting(false); this.render(true); }
    return it;
  }

  itemAt(t: number): number {
    for (let i = this.items.length - 1; i >= 0; i--) if (t >= this.items[i].start) return i;
    return this.items.length ? 0 : -1;
  }

  get limit() { return Math.min(this.total, this.edge); }
  get current(): Scene | null { return this.items[this.cur]?.scene ?? null; }

  // ------------------------------------------------------------- transport
  play() {
    sound.unlock();
    if (this.ended || this.pos >= this.total - 0.05) {
      if (!this.open && this.items.length) this.seek(0); // replay from the start
    }
    this.playing = true;
    this.ended = false;
    this.last = performance.now();
    if (this.audio && this.audio.currentTime < (this.audio.duration || Infinity)) void this.audio.play().catch(() => {});
    if (this.clock === undefined) this.clock = window.setInterval(() => this.tick(), 50);
    this.onTick();
  }

  pause() {
    this.playing = false;
    this.audio?.pause();
    this.finishTyping();
    this.onTick();
  }

  toggle() { this.playing ? this.pause() : this.play(); }

  seek(t: number) {
    this.pos = Math.max(0, Math.min(t, Math.max(0, this.limit - 0.05)));
    this.ended = false;
    if (this.waiting && this.pos < this.total) this.setWaiting(false);
    this.render(true);
    this.onTick();
  }

  skip(dt: number) { this.seek(this.pos + dt); }

  /** Jump to the start of the previous (dir -1) or next (dir 1) scene. */
  chapter(dir: 1 | -1) {
    const i = this.itemAt(this.pos);
    if (i < 0) return;
    if (dir < 0) {
      const into = this.pos - this.items[i].start;
      const target = into > 3 || i === 0 ? i : i - 1;
      this.seek(this.items[target].start);
    } else if (i + 1 < this.items.length) {
      this.seek(this.items[i + 1].start);
    }
  }

  reset() {
    this.stopMedia();
    this.items = [];
    this.total = 0;
    this.pos = 0;
    this.cur = -1;
    this.seg = null;
    this.edge = Infinity;
    this.open = false;
    this.ended = false;
    this.setWaiting(false);
  }

  destroy() {
    this.pause();
    clearInterval(this.clock);
    this.clock = undefined;
    this.reset();
    this.hideCaption();
    this.hideCard();
  }

  private stopMedia() {
    this.audioTok++;
    this.audio?.pause();
    this.audio = null;
    clearInterval(this.typing);
  }

  private setWaiting(w: boolean) {
    if (this.waiting === w) return;
    this.waiting = w;
    this.onWaiting(w);
  }

  private tick() {
    const now = performance.now();
    const dt = Math.min(0.5, (now - this.last) / 1000);
    this.last = now;
    if (!this.playing) return;
    const next = this.pos + dt;
    if (next >= this.total) {
      this.pos = this.total;
      if (this.open) { this.setWaiting(true); return; } // live: the next scene isn't ready yet
      this.playing = false;
      this.ended = true;
      this.stopMedia();
      this.hideCaption();
      this.onTick();
      this.onEnded();
      return;
    }
    this.pos = next;
    this.render(false);
    this.onTick();
  }

  // ------------------------------------------------------------- drawing
  private render(jumped: boolean) {
    const i = this.itemAt(this.pos);
    if (i < 0) return;
    const it = this.items[i];
    if (i !== this.cur) {
      this.cur = i;
      this.seg = null;
      this.enterScene(it.scene);
    }
    const local = this.pos - it.start;
    const seg = it.segs.find((s) => local >= s.at && local < s.end) ?? it.segs[it.segs.length - 1];
    if (seg !== this.seg || jumped) {
      // stepping back into the scene's earlier shots must restore its staging
      if (jumped && seg !== this.seg && this.seg && seg.at < this.seg.at) this.enterScene(it.scene);
      this.seg = seg;
      this.enterSeg(it.scene, seg, local - seg.at, jumped);
    }
  }

  private enterScene(scene: Scene) {
    this.stopMedia();
    this.stage.setZoom(1);
    this.stage.fadeTo(false);
    const narrated = scene.kind !== "scene";
    if (narrated) {
      this.stage.title();
    } else if (scene.mode === "map" && scene.location && this.locations.length) {
      this.stage.map(this.locations, scene.cast,
                     Object.fromEntries(scene.cast.map((c) => [c.id, scene.location!.id])), scene.location.id);
    } else this.stage.closeup(scene);
    this.onScene(scene);
  }

  private enterSeg(scene: Scene, seg: Seg, late: number, jumped: boolean) {
    this.stopMedia();
    if (seg.kind === "card") { this.showCard(scene.card ?? ""); return; }
    this.hideCard();
    if (seg.kind === "tail") {
      this.hideCaption();
      if (scene.cliffhanger && scene.kind === "scene") this.stage.fadeTo(true);
      if (scene.kind === "end" && !jumped) sound.sting();
      return;
    }
    this.stage.fadeTo(false);
    this.shot(scene, seg.shot!, late, !!seg.last, jumped);
  }

  private shot(scene: Scene, shot: Shot, late: number, last: boolean, jumped: boolean) {
    const lang = scene.language;
    const cast: Record<string, CastMember> = Object.fromEntries(scene.cast.map((c) => [c.id, c]));
    const text = shot.text[lang] ?? "";
    const subLang = scene.subtitles;
    const sub = subLang && subLang !== "none" && subLang !== lang ? shot.text[subLang] ?? "" : "";
    const narrated = scene.kind !== "scene";
    if (shot.type === "establish") {
      this.hideCaption();
      if (!narrated) this.stage.focus(scene.cast, "", "neutral");
      return;
    }
    if (!narrated && this.stage.mode !== "closeup" && (shot.type === "line" || shot.type === "reaction")) {
      this.stage.closeup(scene); // establishing shot on the map, then cut to the close-up
    }
    const who = shot.type === "line" ? cast[shot.speaker] : cast[shot.character];
    if (!narrated) {
      this.stage.focus(scene.cast, shot.type === "line" ? shot.speaker : "", shot.emotion,
                       shot.type !== "line" ? shot.character : undefined);
    }
    const quiet = jumped || !this.playing;
    const dramatic = scene.beat === "climax" || scene.beat === "crisis";
    if (shot.emotion === "shocked" && dramatic) { this.stage.setZoom(1.1); if (!quiet) sound.reveal(); }
    else if (!last) this.stage.setZoom(1);
    if (last && scene.cliffhanger && !narrated) { this.stage.setZoom(1.16); if (!quiet) sound.sting(); }

    const isNarration = shot.type === "narration" || narrated;
    const shown = text || (shot.type !== "line" && shot.action ? shot.action : "");
    if (!shown) { this.hideCaption(); return; }
    this.ui.wrap.classList.add("show");
    this.ui.wrap.classList.toggle("narration", isNarration);
    this.ui.wrap.classList.toggle("stage-direction", !text);
    this.ui.name.textContent = isNarration || !who ? "" : lang === "zh-TW" ? who.name_zh : who.name_en;
    this.ui.name.hidden = !this.ui.name.textContent;
    this.type(shown, jumped || late > 0.25 || !this.playing);
    this.ui.sub.textContent = this.showSubs ? sub : "";
    if (shot.audio) {
      const a = sound.voice;
      const tok = ++this.audioTok;
      a.pause();
      a.src = `/audio/${shot.audio}`;
      a.volume = sound.volume;
      this.audio = a;
      const start = () => {
        if (tok !== this.audioTok) return;
        if (late > 0.05) { try { a.currentTime = late; } catch { /* not seekable yet */ } }
        if (this.playing && (!a.duration || late < a.duration)) void a.play().catch(() => {});
      };
      if (a.readyState >= 1) start(); else a.addEventListener("loadedmetadata", start, { once: true });
    }
  }

  setSubs(on: boolean) {
    this.showSubs = on;
    if (this.seg?.kind === "shot") {
      const it = this.items[this.cur];
      const s = it.scene, shot = this.seg.shot!;
      const sl = s.subtitles;
      this.ui.sub.textContent = on && sl && sl !== "none" && sl !== s.language ? shot.text[sl] ?? "" : "";
    }
  }

  hideCaption() { this.ui.wrap.classList.remove("show"); }

  private type(text: string, instant: boolean) {
    clearInterval(this.typing);
    this.ui.text.dataset.full = text;
    if (instant) { this.ui.text.textContent = text; return; }
    const chars = Array.from(text);
    let i = 0;
    const step = Math.max(1, Math.round(chars.length / 28));
    this.ui.text.textContent = "";
    this.typing = window.setInterval(() => {
      i += step;
      this.ui.text.textContent = chars.slice(0, i).join("");
      if (i >= chars.length) clearInterval(this.typing);
    }, 24);
  }

  private finishTyping() {
    clearInterval(this.typing);
    if (this.ui.text.dataset.full) this.ui.text.textContent = this.ui.text.dataset.full;
  }

  private showCard(text: string) {
    this.hideCaption();
    this.ui.cardText.textContent = text;
    this.ui.card.classList.add("show");
  }

  private hideCard() { this.ui.card.classList.remove("show"); }
}
