// Plays one scene: time cards, close-ups, captions with subtitles, voiced audio in
// sync, and the dramatic touches (push-in on reveals, sting and fade on cliffhangers).
import { preloadScene } from "./assets";
import * as sound from "./sound";
import { Stage } from "./stage";
import type { CastMember, LocationInfo, Scene, Shot } from "./types";

export interface CaptionUI {
  wrap: HTMLElement; name: HTMLElement; text: HTMLElement; sub: HTMLElement;
  card: HTMLElement; cardText: HTMLElement;
}

const CARD_S = 3;

export class Player {
  private timers: number[] = [];
  private audio: HTMLAudioElement | null = null;
  private typing: number | undefined;
  private token = 0;
  current: Scene | null = null;
  showSubs = true;
  locations: LocationInfo[] = [];
  onScene: (s: Scene | null) => void = () => {};

  constructor(private stage: Stage, private ui: CaptionUI) {}

  stop(): void {
    this.token++;
    this.timers.forEach(clearTimeout);
    this.timers = [];
    clearInterval(this.typing);
    this.audio?.pause();
    this.audio = null;
    this.current = null;
  }

  hideCaption() { this.ui.wrap.classList.remove("show"); }

  /** Play from `offset` seconds into the scene. Resolves when it ends. */
  async play(scene: Scene, offset = 0): Promise<void> {
    this.stop();
    const token = this.token;
    const t0 = performance.now();
    await preloadScene(scene);
    if (token !== this.token) return;
    offset += (performance.now() - t0) / 1000; // stay in sync with the broadcast
    this.current = scene;
    this.onScene(scene);
    return new Promise((resolve) => {
      const lang = scene.language;
      const cast: Record<string, CastMember> = Object.fromEntries(scene.cast.map((c) => [c.id, c]));
      const narrated = scene.kind !== "scene";
      const steps: { at: number; run: (late: number) => void }[] = [];
      let t = 0;
      if (!narrated && scene.card) {
        steps.push({ at: 0, run: () => this.showCard(scene.card!) });
        t = CARD_S;
      }
      steps.push({ at: t, run: () => {
        this.hideCard();
        this.stage.fadeTo(false);
        if (narrated) {
          this.stage.title();
          if (scene.kind === "end") sound.sting();
        } else if (scene.mode === "map" && scene.location && this.locations.length) {
          this.stage.map(this.locations, scene.cast,
                         Object.fromEntries(scene.cast.map((c) => [c.id, scene.location!.id])), scene.location.id);
        } else this.stage.closeup(scene);
      } });
      const last = scene.shots.length - 1;
      scene.shots.forEach((shot, i) => {
        const at = t;
        steps.push({ at, run: (late) => this.shot(scene, shot, cast, lang, late, i === last) });
        t += shot.duration_s;
      });
      steps.push({ at: t, run: () => {
        this.hideCaption();
        if (scene.cliffhanger && !narrated) this.stage.fadeTo(true);
      } });
      const end = t + (scene.cliffhanger ? 1.4 : 0.5);
      for (const s of steps) {
        if (s.at < offset) { s.run(offset - s.at); continue; } // joined mid-scene: catch up silently
        this.timers.push(window.setTimeout(() => token === this.token && s.run(0), (s.at - offset) * 1000));
      }
      this.timers.push(window.setTimeout(() => { this.stage.setZoom(1); resolve(); }, Math.max(0, (end - offset) * 1000)));
    });
  }

  private shot(scene: Scene, shot: Shot, cast: Record<string, CastMember>, lang: string, late: number, last: boolean) {
    const text = shot.text[lang] ?? "";
    const subLang = scene.subtitles;
    const sub = subLang && subLang !== "none" && subLang !== lang ? shot.text[subLang] ?? "" : "";
    const narrated = scene.kind !== "scene";
    if (shot.type === "establish") {
      this.hideCaption();
      this.stage.focus(scene.cast, "", "neutral");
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
    const dramatic = scene.beat === "climax" || scene.beat === "crisis";
    if (shot.emotion === "shocked" && dramatic) { this.stage.setZoom(1.1); sound.reveal(); }
    else if (!last) this.stage.setZoom(1);
    if (last && scene.cliffhanger && !narrated) { this.stage.setZoom(1.16); sound.sting(); }

    const isNarration = shot.type === "narration" || narrated;
    const shown = text || (shot.type !== "line" && shot.action ? shot.action : "");
    if (!shown) { this.hideCaption(); return; }
    this.ui.wrap.classList.add("show");
    this.ui.wrap.classList.toggle("narration", isNarration);
    this.ui.wrap.classList.toggle("stage-direction", !text);
    this.ui.name.textContent = isNarration || !who ? "" : lang === "zh-TW" ? who.name_zh : who.name_en;
    this.ui.name.hidden = !this.ui.name.textContent;
    this.type(shown, late > 0.2);
    this.ui.sub.textContent = this.showSubs ? sub : "";
    if (shot.audio && late < 0.3) {
      this.audio?.pause();
      const a = new Audio(`/audio/${shot.audio}`);
      a.volume = sound.volume;
      void a.play().catch(() => {});
      this.audio = a;
    }
  }

  private type(text: string, instant: boolean) {
    clearInterval(this.typing);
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

  private showCard(text: string) {
    this.hideCaption();
    this.ui.cardText.textContent = text;
    this.ui.card.classList.add("show");
  }

  private hideCard() { this.ui.card.classList.remove("show"); }
}
