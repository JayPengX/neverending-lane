// The Pixi stage: painted backgrounds with a slow Ken Burns drift, visual-novel
// character sprites with expressions, the illustrated town map, and the title screen.
import { Application, Container, Graphics, Sprite, Text, Texture } from "pixi.js";
import { backgroundUrl, mapUrl, portraitUrl, texture, titleUrl } from "./assets";
import { art } from "./assets";
import type { Broll, CastMember, LocationInfo, Scene } from "./types";

export const W = 1280;
export const H = 720;
const DIM = 0x8c8c94;

interface Actor { c: Container; sprite: Sprite; emotion: string; targetTint: number; targetScale: number; }
interface Tok { c: Container; tx: number; ty: number; }

function cover(s: Sprite, tex: Texture) {
  const k = Math.max(W / tex.width, H / tex.height);
  s.anchor.set(0.5);
  s.scale.set(k);
  s.x = W / 2;
  s.y = H / 2;
  (s as any).baseScale = k;
}

export class Stage {
  app = new Application();
  root = new Container();
  private bg = new Container();
  private mapLayer = new Container();
  private people = new Container();
  private shade = new Graphics();
  private fade = new Graphics();
  private actors = new Map<string, Actor>();
  private tokens = new Map<string, Tok>();
  private zoom = 1;
  private zoomTarget = 1;
  private fadeAlpha = 0;
  private fadeTarget = 0;
  private drift = 0;
  private bgKey = "";
  mode: "closeup" | "map" | "title" = "title";

  async init(el: HTMLElement): Promise<void> {
    await this.app.init({ background: 0x0b0a10, antialias: true, resizeTo: el, autoDensity: true,
                          resolution: Math.min(window.devicePixelRatio || 1, 2) });
    el.appendChild(this.app.canvas);
    this.shade.rect(0, 0, W, H).fill({ color: 0x000000, alpha: 0 });
    this.fade.rect(0, 0, W, H).fill(0x000000);
    this.fade.alpha = 0;
    this.root.addChild(this.bg, this.mapLayer, this.people, this.shade, this.fade);
    this.app.stage.addChild(this.root);
    this.app.ticker.add((t) => this.tick(t.deltaMS));
  }

  private fit() {
    const s = Math.min(this.app.screen.width / W, this.app.screen.height / H);
    const z = this.zoom;
    // push in towards face height so a zoom never crops the tops of heads
    this.root.scale.set(s * z);
    this.root.x = (this.app.screen.width - W * s) / 2 + (W / 2) * s * (1 - z);
    this.root.y = (this.app.screen.height - H * s) / 2 + H * 0.3 * s * (1 - z);
  }

  private tick(ms: number) {
    const k = Math.min(1, ms / 220);
    this.zoom += (this.zoomTarget - this.zoom) * k * 0.35;
    this.fadeAlpha += (this.fadeTarget - this.fadeAlpha) * k;
    this.fade.alpha = this.fadeAlpha;
    this.fit();
    // slow Ken Burns drift on the current background
    this.drift = Math.min(1, this.drift + ms / 90000);
    const cur = this.bg.children[this.bg.children.length - 1] as Sprite | undefined;
    if (cur && (cur as any).baseScale) {
      cur.scale.set((cur as any).baseScale * (1 + 0.05 * this.drift));
      cur.x = W / 2 - 18 * this.drift;
    }
    // cross-fade: older backgrounds fade out under the newest
    for (let i = 0; i < this.bg.children.length - 1; i++) {
      const old = this.bg.children[i];
      old.alpha -= ms / 600;
      if (old.alpha <= 0) { this.bg.removeChild(old); i--; }
    }
    if (cur && cur.alpha < 1) cur.alpha = Math.min(1, cur.alpha + ms / 600);
    for (const a of this.actors.values()) {
      const s = a.c.scale.x + (a.targetScale - a.c.scale.x) * k;
      a.c.scale.set(s);
      a.sprite.tint = a.targetTint;
      a.c.alpha = Math.min(1, a.c.alpha + ms / 400);
    }
    for (const t of this.tokens.values()) {
      t.c.x += (t.tx - t.c.x) * Math.min(1, ms / 1400);
      t.c.y += (t.ty - t.c.y) * Math.min(1, ms / 1400);
    }
  }

  fadeTo(black: boolean) { this.fadeTarget = black ? 1 : 0; }
  setZoom(z: number) { this.zoomTarget = z; }
  setShade(alpha: number) { this.shade.clear().rect(0, 0, W, H).fill({ color: 0x000000, alpha }); }

  private async setBackground(url: string) {
    if (!url || url === this.bgKey) return;
    this.bgKey = url;
    const tex = await texture(url);
    if (!tex || this.bgKey !== url) return;
    const s = new Sprite(tex);
    cover(s, tex);
    s.alpha = this.bg.children.length ? 0 : 1;
    this.drift = 0;
    this.bg.addChild(s);
  }

  private clearPeople() {
    this.people.removeChildren();
    this.actors.clear();
    this.mapLayer.removeChildren();
    this.tokens.clear();
    this.zoomTarget = 1;
  }

  title() {
    this.mode = "title";
    this.clearPeople();
    this.setShade(0.15);
    void this.setBackground(titleUrl());
  }

  closeup(scene: Scene) {
    this.mode = "closeup";
    this.clearPeople();
    this.setShade(0);
    void this.setBackground(backgroundUrl(scene.location?.id, scene.sim_time));
    const n = scene.cast.length;
    const xs = n === 1 ? [0.5] : n === 2 ? [0.3, 0.7] : n === 3 ? [0.2, 0.5, 0.8] : scene.cast.map((_, i) => (i + 1) / (n + 1));
    scene.cast.forEach((c, i) => {
      const cont = new Container();
      const sprite = new Sprite();
      sprite.anchor.set(0.5, 1);
      cont.addChild(sprite);
      cont.x = W * xs[i];
      cont.y = H + 24;
      cont.alpha = 0;
      this.people.addChild(cont);
      const a: Actor = { c: cont, sprite, emotion: "", targetTint: 0xffffff, targetScale: 1 };
      this.actors.set(c.id, a);
      void this.express(c, a, "neutral", (c.age ?? 30) < 14 ? 0.68 : 0.88);
    });
  }

  private async express(c: CastMember, a: Actor, emotion: string, heightFrac?: number) {
    if (a.emotion === emotion) return;
    a.emotion = emotion;
    const tex = await texture(portraitUrl(c.id, emotion));
    if (!tex || a.emotion !== emotion) return;
    a.sprite.texture = tex;
    const frac = heightFrac ?? (a.sprite as any).frac ?? 0.88;
    (a.sprite as any).frac = frac;
    a.sprite.scale.set((H * frac) / tex.height);
  }

  /** Who is speaking (lit, slightly forward) and with which expression. */
  focus(cast: CastMember[], speaker: string, emotion: string, reacting?: string) {
    const lit = speaker || reacting || "";
    for (const c of cast) {
      const a = this.actors.get(c.id);
      if (!a) continue;
      const active = c.id === lit;
      a.targetTint = lit && !active ? DIM : 0xffffff;
      a.targetScale = lit ? (active ? 1.02 : 0.97) : 1;
      if (active) {
        void this.express(c, a, emotion);
        this.people.setChildIndex(a.c, this.people.children.length - 1);
      }
    }
  }

  map(locations: LocationInfo[], cast: CastMember[], positions: Record<string, string>, highlight?: string) {
    if (this.mode !== "map") {
      this.mode = "map";
      this.clearPeople();
      this.setShade(0.08);
      void this.setBackground(mapUrl() || titleUrl());
      this.drawPins(locations, highlight);
    }
    const byLoc: Record<string, number> = {};
    const where = Object.fromEntries(locations.map((l) => [l.id, this.pin(l)]));
    for (const c of cast) {
      const p = where[positions[c.id]];
      if (!p) continue;
      const k = (byLoc[positions[c.id]] = (byLoc[positions[c.id]] ?? 0) + 1) - 1;
      const tx = p[0] + ((k % 4) - 1.5) * 30;
      const ty = p[1] - 34 - Math.floor(k / 4) * 30;
      let t = this.tokens.get(c.id);
      if (!t) {
        const tc = this.avatar(c);
        tc.x = tx + (Math.random() - 0.5) * 200;
        tc.y = ty + (Math.random() - 0.5) * 120;
        this.mapLayer.addChild(tc);
        t = { c: tc, tx, ty };
        this.tokens.set(c.id, t);
      }
      t.tx = tx;
      t.ty = ty;
    }
  }

  private pin(l: LocationInfo): [number, number] {
    return art.map_pins[l.id] ?? [(l.pos[0] + 0.5) * 40, (l.pos[1] + 0.5) * 36];
  }

  private drawPins(locations: LocationInfo[], highlight?: string) {
    for (const l of locations) {
      if (l.kind === "home" && l.id !== highlight) continue; // keep the map clean
      const [x, y] = this.pin(l);
      const on = l.id === highlight;
      const g = new Graphics();
      g.circle(x, y, on ? 16 : 11).fill({ color: 0xffd9a0, alpha: on ? 0.35 : 0.2 });
      g.circle(x, y, on ? 6 : 4.5).fill(on ? 0xffe2b0 : 0xf3e6d0).stroke({ width: 1.5, color: 0x1a1410, alpha: 0.6 });
      const t = new Text({ text: l.name_zh, style: { fontFamily: "Noto Serif TC, serif", fontSize: on ? 17 : 14,
        fill: 0xfff6e8, fontWeight: "600", dropShadow: { alpha: 0.85, blur: 4, distance: 1, color: 0x000000 } } });
      t.anchor.set(0.5, 0);
      t.x = x;
      t.y = y + 9;
      this.mapLayer.addChild(g, t);
    }
  }

  private avatar(c: CastMember): Container {
    const cont = new Container();
    const ring = new Graphics().circle(0, 0, 19).fill(0x15121a).stroke({ width: 2, color: 0xd8b27a });
    const mask = new Graphics().circle(0, 0, 17).fill(0xffffff);
    const face = new Sprite();
    face.anchor.set(0.5, 0.24);
    face.mask = mask;
    cont.addChild(ring, face, mask);
    void texture(portraitUrl(c.id)).then((tex) => {
      if (!tex) return;
      face.texture = tex;
      face.scale.set(46 / (tex.width * 0.5));
    });
    return cont;
  }

  broll(b: Broll) { this.map(b.locations, b.cast, b.positions); }
}
