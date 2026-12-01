// Plays one scene: cards, close-ups, dialogue box with typewriter text, subtitles,
// voiced audio in sync, and the dramatic touches (zoom on reveals, sting on cliffhangers).
import * as sound from "./sound";
import { Stage } from "./stage";
import type { CastMember, LocationInfo, Scene, Shot } from "./types";

export interface DialogueUI {
  box: HTMLElement; name: HTMLElement; text: HTMLElement; sub: HTMLElement;
  card: HTMLElement; cardText: HTMLElement;
}

const CARD_S = 3;

export class Player {
  private timers: number[] = [];
  private audio: HTMLAudioElement | null = null;
  private typing: number | undefined;
  current: Scene | null = null;
  showSubs = true;
  locations: LocationInfo[] = [];

  constructor(private stage: Stage, private ui: DialogueUI) {}

  stop(): void {
    this.timers.forEach(clearTimeout);
    this.timers = [];
    clearInterval(this.typing);
    this.audio?.pause();
    this.audio = null;
    this.current = null;
  }

  /** Play from `offset` seconds into the scene. Resolves when it ends. */
  play(scene: Scene, offset = 0): Promise<void> {
    this.stop();
    this.current = scene;
    return new Promise((resolve) => {
      const lang = scene.language;
      const cast: Record<string, CastMember> = Object.fromEntries(scene.cast.map((c) => [c.id, c]));
      let t = 0;
      const steps: { at: number; run: (late: number) => void }[] = [];
      const narrated = scene.kind !== "scene";
      if (narrated) {
        this.ui.box.hidden = true;
        this.stage.titleCard(scene.title, "");
        if (scene.kind === "end") sound.sting();
      } else if (scene.card) {
        steps.push({ at: 0, run: () => this.showCard(scene.card!) });
        t = CARD_S;
      }
      steps.push({ at: t, run: () => {
        this.hideCard();
        if (!narrated) {
          this.stage.fadeTo(false);
          if (scene.mode === "map" && scene.location && this.locations.length) {
            // establishing shot on the town map, then cut to the close-up when people talk
            this.stage.map(this.locations, scene.cast,
                           Object.fromEntries(scene.cast.map((c) => [c.id, scene.location!.id])), scene.location.id);
          } else this.stage.closeup(scene);
        }
      } });
      const lastIdx = scene.shots.length - 1;
      scene.shots.forEach((shot, i) => {
        const at = t;
        steps.push({ at, run: (late) => this.shot(scene, shot, cast, lang, late, i === lastIdx) });
        t += shot.duration_s;
      });
      steps.push({ at: t, run: () => {
        if (scene.cliffhanger && scene.kind === "scene") {
          this.stage.fadeTo(true);
        }
      } });
      const end = t + (scene.cliffhanger ? 1.2 : 0.4);
      for (const s of steps) {
        if (s.at < offset) {
          // joined mid-scene: catch up instantly (no typing, no audio for past shots)
          s.run(offset - s.at);
          continue;
        }
        this.timers.push(window.setTimeout(() => s.run(0), (s.at - offset) * 1000));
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
      this.ui.box.hidden = true;
      this.stage.focus("", "neutral");
      return;
    }
    if (narrated) {
      this.stage.titleCard(scene.title, text);
    }
    const who = shot.type === "line" ? cast[shot.speaker] : cast[shot.character];
    if (!narrated && this.stage.mode !== "closeup" && (shot.type === "line" || shot.type === "reaction")) {
      this.stage.closeup(scene); // map establishing shot -> cut to close-up
    }
    if (shot.type === "line" || shot.type === "reaction" || shot.type === "action") {
      this.stage.focus(shot.type === "line" ? shot.speaker : "", shot.emotion, shot.type !== "line" ? shot.character : undefined);
    }
    if (shot.emotion === "shocked" && (scene.beat === "climax" || scene.beat === "crisis")) {
      this.stage.setZoom(1.12);
      sound.reveal();
    } else if (!last) this.stage.setZoom(1);
    if (last && scene.cliffhanger && scene.kind === "scene") {
      this.stage.setZoom(1.18);
      sound.sting();
    }
    this.ui.box.hidden = narrated && !text;
    this.ui.box.classList.toggle("narration", shot.type === "narration" || narrated);
    this.ui.name.textContent = shot.type === "narration" || narrated ? "" : who ? (lang === "zh-TW" ? who.name_zh : who.name_en) : "";
    this.ui.name.hidden = !this.ui.name.textContent;
    const shown = text || (shot.action ? `（${shot.action}）` : "");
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
    if (instant || !text) { this.ui.text.textContent = text; return; }
    let i = 0;
    const chars = Array.from(text);
    const step = Math.max(1, Math.round(chars.length / 40));
    this.ui.text.textContent = "";
    this.typing = window.setInterval(() => {
      i += step;
      this.ui.text.textContent = chars.slice(0, i).join("");
      if (i >= chars.length) clearInterval(this.typing);
    }, 28);
  }

  private showCard(text: string) {
    this.ui.card.hidden = false;
    this.ui.cardText.textContent = text;
    this.ui.box.hidden = true;
  }

  private hideCard() { this.ui.card.hidden = true; }
}
