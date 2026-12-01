// The Pixi stage: close-up (visual novel) mode, town-map mode, and title cards.
import { Application, Assets, Container, Graphics, Sprite, Text } from "pixi.js";
import { background, H, portrait, token, W } from "./art";
import type { Broll, CastMember, LocationInfo, Scene } from "./types";

const TILE = 40; // 32 x 18 tiles on a 1280 x 720 map

export class Stage {
  app = new Application();
  root = new Container();
  private bg = new Container();
  private people = new Container();
  private mapLayer = new Container();
  private cardLayer = new Container();
  private fade = new Graphics();
  private portraits = new Map<string, Container>();
  private tokens = new Map<string, { c: Container; tx: number; ty: number }>();
  private zoom = 1;
  private zoomTarget = 1;
  private fadeAlpha = 0;
  private fadeTarget = 0;
  mode: "closeup" | "map" | "card" = "card";

  async init(el: HTMLElement): Promise<void> {
    await this.app.init({ background: 0x120f1a, antialias: true, resizeTo: el, autoDensity: true,
                          resolution: Math.min(window.devicePixelRatio || 1, 2) });
    el.appendChild(this.app.canvas);
    this.root.addChild(this.bg, this.mapLayer, this.people, this.cardLayer, this.fade);
    this.app.stage.addChild(this.root);
    this.fade.rect(0, 0, W, H).fill(0x000000);
    this.fade.alpha = 0;
    this.app.ticker.add((t) => this.tick(t.deltaMS));
    const fit = () => {
      const s = Math.min(this.app.screen.width / W, this.app.screen.height / H);
      this.root.scale.set(s * this.zoom);
      this.root.x = (this.app.screen.width - W * s * this.zoom) / 2;
      this.root.y = (this.app.screen.height - H * s * this.zoom) / 2 - (this.zoom - 1) * H * s * 0.25;
    };
    this.app.renderer.on("resize", fit);
    (this as any)._fit = fit;
    fit();
    this.titleCard("Neverending Lane", "燈灣鎮 · Lantern Bay");
  }

  private tick(ms: number) {
    const k = Math.min(1, ms / 250);
    this.zoom += (this.zoomTarget - this.zoom) * k * 0.5;
    this.fadeAlpha += (this.fadeTarget - this.fadeAlpha) * k;
    this.fade.alpha = this.fadeAlpha;
    (this as any)._fit?.();
    for (const t of this.tokens.values()) {
      t.c.x += (t.tx - t.c.x) * Math.min(1, ms / 900);
      t.c.y += (t.ty - t.c.y) * Math.min(1, ms / 900);
    }
    for (const p of this.portraits.values()) {
      const target = (p as any).targetAlpha ?? 1;
      p.alpha += (target - p.alpha) * k;
      const ts = (p as any).targetScale ?? 1;
      p.scale.set(p.scale.x + (ts - p.scale.x) * k);
    }
  }

  fadeTo(black: boolean) { this.fadeTarget = black ? 1 : 0; }
  setZoom(z: number) { this.zoomTarget = z; }

  private clear() {
    this.bg.removeChildren();
    this.people.removeChildren();
    this.mapLayer.removeChildren();
    this.cardLayer.removeChildren();
    this.portraits.clear();
    this.tokens.clear();
    this.zoomTarget = 1;
  }

  titleCard(title: string, sub = "") {
    this.clear();
    this.mode = "card";
    const g = new Graphics();
    for (let i = 0; i < 20; i++) g.rect(0, (H / 20) * i, W, H / 20 + 1).fill(i < 10 ? 0x1a1430 + i * 0x020101 : 0x2a1830);
    for (let i = 0; i < 9; i++) {
      const x = 140 + i * 125;
      g.roundRect(x - 16, 470 + 20 * Math.sin(i), 32, 40, 14).fill(0xd9452b);
      g.circle(x, 490 + 20 * Math.sin(i), 34).fill({ color: 0xffc46b, alpha: 0.12 });
    }
    this.cardLayer.addChild(g);
    const t = new Text({ text: title, style: { fontFamily: "Georgia, 'Noto Serif TC', serif", fontSize: 72, fill: 0xffe6b0, align: "center", fontWeight: "bold" } });
    t.anchor.set(0.5); t.x = W / 2; t.y = H * 0.38;
    const s = new Text({ text: sub, style: { fontFamily: "system-ui, 'Noto Sans TC', sans-serif", fontSize: 32, fill: 0xd8c8ff, align: "center", wordWrap: true, wordWrapWidth: W * 0.8 } });
    s.anchor.set(0.5); s.x = W / 2; s.y = H * 0.52;
    this.cardLayer.addChild(t, s);
  }

  /** Portrait sets painted by the offline portrait studio: id -> available expressions. */
  generated: Record<string, string[]> = {};

  private async paintGenerated(p: Container, id: string, emotion: string) {
    const set = this.generated[id];
    if (!set?.length) return false;
    const emo = set.includes(emotion) ? emotion : "neutral";
    try {
      const tex = await Assets.load(`/portraits/${id}/${emo}.png`);
      const s = new Sprite(tex);
      s.anchor.set(0.5, 1);
      s.scale.set(560 / tex.height);
      p.removeChildren();
      p.addChild(s);
      return true;
    } catch { return false; }
  }

  closeup(scene: Scene) {
    this.clear();
    this.mode = "closeup";
    const hour = parseInt(scene.sim_time.slice(11, 13), 10) || 12;
    this.bg.addChild(background(scene.location?.kind ?? "home", scene.location?.id ?? "x", hour));
    const n = scene.cast.length;
    scene.cast.forEach((c, i) => {
      const p = portrait(c.appearance, "neutral", { kid: (c.age ?? 30) < 14, elder: (c.age ?? 30) > 62 });
      void this.paintGenerated(p, c.id, "neutral");
      p.x = W * ((i + 1) / (n + 1));
      p.y = H + 10;
      (p as any).member = c;
      this.people.addChild(p);
      this.portraits.set(c.id, p);
    });
    const label = new Text({ text: scene.location ? `${scene.location.name_zh} · ${scene.location.name_en}` : "", style: { fontFamily: "system-ui, 'Noto Sans TC', sans-serif", fontSize: 22, fill: 0xffffff, dropShadow: { alpha: 0.6, blur: 4, distance: 2 } } });
    label.x = 24; label.y = 18;
    this.cardLayer.addChild(label);
  }

  /** Update expressions and who is in focus. */
  focus(speaker: string, emotion: string, reacting?: string) {
    for (const [id, p] of this.portraits) {
      const active = id === speaker || id === reacting;
      (p as any).targetAlpha = speaker || reacting ? (active ? 1 : 0.55) : 1;
      (p as any).targetScale = active ? 1.04 : 0.96;
      if (active) {
        const c: CastMember = (p as any).member;
        if (this.generated[id]?.length) { void this.paintGenerated(p, id, emotion); continue; }
        const fresh = portrait(c.appearance, emotion, { kid: (c.age ?? 30) < 14, elder: (c.age ?? 30) > 62 });
        p.removeChildren();
        p.addChild(...fresh.removeChildren());
      }
    }
  }

  map(locations: LocationInfo[], cast: CastMember[], positions: Record<string, string>, highlight?: string) {
    const fresh = this.mode !== "map";
    if (fresh) {
      this.clear();
      this.mode = "map";
      this.drawMap(locations, highlight);
    }
    const byLoc: Record<string, number> = {};
    const locs = Object.fromEntries(locations.map((l) => [l.id, l]));
    for (const c of cast) {
      const lid = positions[c.id];
      const l = locs[lid];
      if (!l) continue;
      const k = (byLoc[lid] = (byLoc[lid] ?? 0) + 1);
      const tx = (l.pos[0] + 0.5) * TILE + ((k % 3) - 1) * 26;
      const ty = (l.pos[1] + 0.5) * TILE + 30 + Math.floor(k / 3) * 26;
      let t = this.tokens.get(c.id);
      if (!t) {
        const tc = token(c.appearance, c.name_en.slice(0, 1));
        tc.x = W / 2; tc.y = H / 2;
        this.people.addChild(tc);
        t = { c: tc, tx, ty };
        this.tokens.set(c.id, t);
      }
      t.tx = tx; t.ty = ty;
    }
  }

  private drawMap(locations: LocationInfo[], highlight?: string) {
    const g = new Graphics();
    g.rect(0, 0, W, H).fill(0x6fa05a);
    // sea on the east and south
    g.poly([W * 0.72, H, W, H * 0.45, W, H]).fill(0x2f7fb5);
    g.rect(W * 0.86, 0, W * 0.14, H).fill(0x2f7fb5);
    g.poly([W * 0.66, H, W * 0.86, H * 0.62, W * 0.86, H * 0.7, W * 0.72, H]).fill(0xe7cf9c);
    // roads
    for (let y = 2; y < 18; y += 5) g.rect(0, y * TILE + 14, W * 0.86, 12).fill(0xc9b38a);
    for (let x = 2; x < 30; x += 6) g.rect(x * TILE + 14, 0, 12, H).fill(0xc9b38a);
    for (let i = 0; i < 60; i++) g.circle((i * 97) % (W * 0.84), (i * 53) % H, 9).fill({ color: 0x3f7d3a, alpha: 0.6 });
    this.mapLayer.addChild(g);
    for (const l of locations) {
      const x = (l.pos[0] + 0.5) * TILE, y = (l.pos[1] + 0.5) * TILE;
      const color = l.kind === "home" ? 0xf1e2c6 : l.kind === "temple" ? 0xb22222 : l.kind === "harbor" ? 0x6b4f3a : 0xe8d5b0;
      const b = new Graphics();
      b.roundRect(x - 26, y - 22, 52, 40, 6).fill(color).stroke({ width: highlight === l.id ? 5 : 2, color: highlight === l.id ? 0xffd27a : 0x3a2a20 });
      b.poly([x - 30, y - 20, x, y - 40, x + 30, y - 20]).fill(l.kind === "home" ? 0x8b3a2b : 0x4a4a5a);
      const t = new Text({ text: l.name_zh, style: { fontFamily: "system-ui, 'Noto Sans TC', sans-serif", fontSize: 14, fill: 0xffffff, stroke: { color: 0x000000, width: 3 } } });
      t.anchor.set(0.5, 0); t.x = x; t.y = y + 20;
      this.mapLayer.addChild(b, t);
    }
  }

  broll(b: Broll) {
    this.map(b.locations, b.cast, b.positions);
  }
}
