// Procedural placeholder art: location backgrounds and character portraits with
// expressions. No third-party assets, so nothing to license (see ASSETS_LICENSES.md).
import { Container, Graphics } from "pixi.js";
import type { Appearance } from "./types";

export const W = 1280;
export const H = 720;

const hex = (c: string, fallback = 0x888888) => {
  const v = parseInt((c || "").replace("#", ""), 16);
  return Number.isFinite(v) ? v : fallback;
};

function shade(color: number, f: number): number {
  const r = Math.min(255, Math.max(0, Math.round(((color >> 16) & 255) * f)));
  const g = Math.min(255, Math.max(0, Math.round(((color >> 8) & 255) * f)));
  const b = Math.min(255, Math.max(0, Math.round((color & 255) * f)));
  return (r << 16) | (g << 8) | b;
}

function hash(s: string): number {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619);
  return h >>> 0;
}

function sky(g: Graphics, top: number, bottom: number, h = H) {
  const steps = 24;
  for (let i = 0; i < steps; i++) {
    const t = i / (steps - 1);
    const c = lerpColor(top, bottom, t);
    g.rect(0, (h / steps) * i, W, h / steps + 1).fill(c);
  }
}

function lerpColor(a: number, b: number, t: number): number {
  const ar = (a >> 16) & 255, ag = (a >> 8) & 255, ab = a & 255;
  const br = (b >> 16) & 255, bg = (b >> 8) & 255, bb = b & 255;
  return (Math.round(ar + (br - ar) * t) << 16) | (Math.round(ag + (bg - ag) * t) << 8) | Math.round(ab + (bb - ab) * t);
}

function lanterns(g: Graphics, y: number, n: number, color = 0xd9452b) {
  g.moveTo(0, y - 30).quadraticCurveTo(W / 2, y + 30, W, y - 30).stroke({ width: 2, color: 0x3a2a20, alpha: 0.7 });
  for (let i = 1; i < n; i++) {
    const x = (W / n) * i;
    const yy = y - 30 + 60 * Math.sin(Math.PI * (x / W)) * 0.5 + 6;
    g.roundRect(x - 14, yy, 28, 34, 12).fill(color);
    g.rect(x - 8, yy - 3, 16, 5).fill(0x2b1d14);
    g.circle(x, yy + 17, 22).fill({ color: 0xffc46b, alpha: 0.12 });
  }
}

function windowPane(g: Graphics, x: number, y: number, w: number, h: number, night: boolean) {
  g.rect(x - 6, y - 6, w + 12, h + 12).fill(0x5a4030);
  g.rect(x, y, w, h).fill(night ? 0x1b2a4a : 0x9fd3f0);
  g.rect(x + w / 2 - 3, y, 6, h).fill(0x5a4030);
  g.rect(x, y + h / 2 - 3, w, 6).fill(0x5a4030);
}

/** Background for a location kind at a given hour (0-23). */
export function background(kind: string, id: string, hour: number): Container {
  const c = new Container();
  const g = new Graphics();
  const night = hour < 6 || hour >= 19;
  const dusk = hour >= 17 && hour < 19;
  const skyTop = night ? 0x0b1026 : dusk ? 0x3b2a5a : 0x7fb8e8;
  const skyBot = night ? 0x26305a : dusk ? 0xf19a63 : 0xcfe9f7;
  const r = hash(id);
  switch (kind) {
    case "harbor":
    case "beach": {
      sky(g, skyTop, skyBot, H * 0.6);
      g.rect(0, H * 0.55, W, H * 0.25).fill(night ? 0x0f2a44 : 0x2f7fb5);
      for (let i = 0; i < 8; i++) g.rect(80 + i * 150, H * 0.6 + (i % 3) * 18, 70, 3).fill({ color: 0xffffff, alpha: 0.25 });
      if (night) g.circle(W * 0.8, H * 0.15, 38).fill(0xfff4cc);
      else g.circle(W * 0.82, H * 0.16, 46).fill({ color: 0xfff2a8, alpha: 0.9 });
      if (kind === "beach") {
        g.poly([0, H * 0.78, W, H * 0.7, W, H, 0, H]).fill(0xe7cf9c);
      } else {
        g.rect(0, H * 0.76, W, H * 0.24).fill(0x6b4f3a);
        for (let i = 0; i < 14; i++) g.rect(i * 95, H * 0.76, 4, H * 0.24).fill(0x4e3828);
        for (let i = 0; i < 3; i++) {
          const x = 220 + i * 330;
          g.poly([x, H * 0.6, x + 180, H * 0.6, x + 150, H * 0.68, x + 30, H * 0.68]).fill([0xc0392b, 0xf4f1ea, 0x2e86c1][i]);
          g.rect(x + 85, H * 0.42, 5, H * 0.18).fill(0x3b2a20);
          g.poly([x + 92, H * 0.43, x + 150, H * 0.56, x + 92, H * 0.56]).fill({ color: 0xffffff, alpha: 0.85 });
        }
        lanterns(g, H * 0.12, 7);
      }
      break;
    }
    case "landmark": { // lighthouse
      sky(g, night ? 0x070b1e : skyTop, skyBot);
      g.rect(0, H * 0.7, W, H * 0.3).fill(0x3a4a3a);
      g.poly([W * 0.62, H * 0.7, W * 0.7, H * 0.18, W * 0.76, H * 0.18, W * 0.84, H * 0.7]).fill(0xf4f1ea);
      for (let i = 0; i < 3; i++) g.rect(W * 0.64 + i * 6, H * (0.3 + i * 0.13), W * 0.18 - i * 12, 26).fill(0xc0392b);
      g.rect(W * 0.69, H * 0.1, W * 0.08, H * 0.08).fill(night ? 0xffe27a : 0x99aabb);
      if (night) g.poly([W * 0.73, H * 0.14, 0, H * 0.02, 0, H * 0.3]).fill({ color: 0xffe9a0, alpha: 0.18 });
      break;
    }
    case "temple": {
      sky(g, skyTop, skyBot, H * 0.5);
      g.rect(0, H * 0.45, W, H * 0.55).fill(0x8b2c1f);
      g.poly([W * 0.1, H * 0.32, W * 0.5, H * 0.12, W * 0.9, H * 0.32, W * 0.95, H * 0.38, W * 0.05, H * 0.38]).fill(0x2f5d50);
      g.rect(W * 0.08, H * 0.38, W * 0.84, 18).fill(0xd4a017);
      for (let i = 0; i < 6; i++) g.rect(W * 0.12 + i * (W * 0.15), H * 0.4, 26, H * 0.6).fill(0xb22222);
      g.rect(0, H * 0.86, W, H * 0.14).fill(0x7a6a5a);
      lanterns(g, H * 0.46, 6, 0xe8b23a);
      break;
    }
    case "park": {
      sky(g, skyTop, skyBot, H * 0.7);
      g.rect(0, H * 0.68, W, H * 0.32).fill(night ? 0x1f3b26 : 0x5f9e4f);
      g.rect(W * 0.42, H * 0.3, 70, H * 0.42).fill(0x5b3a24);
      for (let i = 0; i < 9; i++) {
        const a = (i / 9) * Math.PI;
        g.circle(W * 0.45 + Math.cos(a) * 240, H * 0.28 - Math.sin(a) * 110, 110).fill(night ? 0x1b3a22 : [0x3f7d3a, 0x4a8c40, 0x367033][i % 3]);
      }
      for (let i = 0; i < 6; i++) g.rect(W * 0.38 + i * 18, H * 0.38, 3, H * 0.3).fill({ color: 0x4a2f1c, alpha: 0.8 });
      g.rect(W * 0.12, H * 0.78, 220, 18).fill(0x7a5a3a);
      g.rect(W * 0.66, H * 0.8, 220, 18).fill(0x7a5a3a);
      break;
    }
    case "market": {
      sky(g, 0x0b0d22, 0x3a1f4a, H * 0.6);
      g.rect(0, H * 0.62, W, H * 0.38).fill(0x2a2430);
      const awn = [0xc0392b, 0xf39c12, 0x16a085, 0x8e44ad, 0xe74c3c];
      for (let i = 0; i < 5; i++) {
        const x = 30 + i * 250;
        g.rect(x, H * 0.45, 220, H * 0.3).fill(0x3d2b22);
        for (let s = 0; s < 6; s++) g.rect(x + s * 37, H * 0.4, 37, 40).fill(s % 2 ? awn[i] : 0xf4f1ea);
        g.rect(x + 10, H * 0.55, 200, 16).fill({ color: 0xffd27a, alpha: 0.35 });
      }
      for (let i = 0; i < 40; i++) g.circle(i * 33, H * 0.18 + 20 * Math.sin(i / 3), 4).fill([0xffe27a, 0xff6b6b, 0x7bed9f][i % 3]);
      break;
    }
    default: { // interiors
      const walls: Record<string, number> = {
        cafe: 0xd9a066, shop: 0xf0d58c, bar: 0x4a2c20, clinic: 0xdff3ef, civic: 0xc9c2b8,
        school: 0xe8e2c8, hotel: 0xe9dcc9, home: [0xe8d5c0, 0xd6e4d8, 0xe6d3e0, 0xf1e2c6][r % 4],
      };
      const wall = walls[kind] ?? 0xd8cfc4;
      g.rect(0, 0, W, H).fill(wall);
      g.rect(0, H * 0.72, W, H * 0.28).fill(shade(wall, kind === "bar" ? 0.6 : 0.55));
      for (let i = 0; i < 10; i++) g.rect(i * 130, H * 0.72, 3, H * 0.28).fill({ color: 0x000000, alpha: 0.12 });
      windowPane(g, W * 0.08, H * 0.16, 220, 180, night);
      if (kind === "cafe" || kind === "shop") {
        g.rect(W * 0.52, H * 0.5, W * 0.46, H * 0.22).fill(0x7a4a2a);
        g.rect(W * 0.52, H * 0.48, W * 0.46, 16).fill(0x5a3420);
        for (let i = 0; i < 8; i++) g.ellipse(W * 0.56 + i * 62, H * 0.45, 22, 12).fill(kind === "shop" ? 0xd99a4e : 0xf4f1ea);
        g.rect(W * 0.55, H * 0.2, W * 0.4, 12).fill(0x5a3420);
        for (let i = 0; i < 6; i++) g.roundRect(W * 0.57 + i * 80, H * 0.12, 40, 50, 8).fill(kind === "shop" ? 0xc98a3e : 0x8b5a2b);
        lanterns(g, H * 0.08, 5);
      } else if (kind === "bar") {
        g.rect(W * 0.45, H * 0.15, W * 0.5, 10).fill(0x2a1810);
        g.rect(W * 0.45, H * 0.32, W * 0.5, 10).fill(0x2a1810);
        for (let i = 0; i < 14; i++) g.roundRect(W * 0.47 + i * 44, H * (i % 2 ? 0.2 : 0.07), 16, 46, 5).fill([0x2e7d32, 0x8d6e63, 0xc62828, 0xf9a825][i % 4]);
        g.rect(0, H * 0.58, W, H * 0.14).fill(0x6d4c32);
        g.circle(W * 0.3, H * 0.05, 120).fill({ color: 0xffc46b, alpha: 0.12 });
      } else if (kind === "clinic") {
        g.rect(W * 0.6, H * 0.18, 120, 120).fill(0xffffff);
        g.rect(W * 0.6 + 45, H * 0.18 + 15, 30, 90).fill(0x2a9d8f);
        g.rect(W * 0.6 + 15, H * 0.18 + 45, 90, 30).fill(0x2a9d8f);
        g.rect(W * 0.75, H * 0.48, 240, 26).fill(0xf4f4f4);
      } else if (kind === "civic" || kind === "school") {
        if (kind === "school") g.rect(W * 0.45, H * 0.15, W * 0.45, H * 0.32).fill(0x2f4f3f);
        else for (let i = 0; i < 3; i++) g.rect(W * (0.5 + i * 0.15), H * 0.05, 18, H * 0.67).fill(0xe8e4dc);
        g.rect(W * 0.5, H * 0.55, W * 0.4, 40).fill(0x6a4a30);
      } else {
        g.roundRect(W * 0.5, H * 0.5, W * 0.38, H * 0.22, 30).fill(shade(wall, 0.7));
        g.rect(W * 0.9, H * 0.25, 10, H * 0.45).fill(0x3a2a20);
        g.poly([W * 0.86, H * 0.25, W * 0.95, H * 0.25, W * 0.97, H * 0.18, W * 0.84, H * 0.18]).fill(0xf3e2b0);
        g.rect(W * 0.35, H * 0.18, 140, 100).fill(0x8a6a4a);
        g.rect(W * 0.35 + 10, H * 0.18 + 10, 120, 80).fill(lerpColor(0x7fb8e8, 0xf19a63, (r % 10) / 10));
      }
    }
  }
  c.addChild(g);
  if (night && !["market", "landmark"].includes(kind)) {
    const n = new Graphics().rect(0, 0, W, H).fill({ color: 0x0a0a30, alpha: kind === "harbor" || kind === "beach" || kind === "park" ? 0.25 : 0.12 });
    c.addChild(n);
  }
  return c;
}

/** A bust portrait with an expression. Origin at the bottom centre. */
export function portrait(look: Appearance, emotion: string, opts: { kid?: boolean; elder?: boolean } = {}): Container {
  const c = new Container();
  const g = new Graphics();
  const skin = hex(look.skin, 0xe8c0a0);
  const hair = hex(look.hair, 0x2b1d14);
  const accent = hex(look.accent, 0x2e86c1);
  const s = opts.kid ? 0.82 : 1;
  const headY = -360 * s;
  const style = look.hair_style || "short";
  // body
  g.roundRect(-150 * s, -170 * s, 300 * s, 200 * s, 80 * s).fill(accent);
  g.poly([-40 * s, -170 * s, 0, -110 * s, 40 * s, -170 * s]).fill(shade(accent, 0.75));
  g.rect(-28 * s, -215 * s, 56 * s, 60 * s).fill(shade(skin, 0.9));
  // back hair
  if (style === "long" || style === "ponytail") g.roundRect(-112 * s, headY - 70 * s, 224 * s, (style === "long" ? 300 : 180) * s, 90 * s).fill(hair);
  if (style === "bob") g.roundRect(-118 * s, headY - 80 * s, 236 * s, 210 * s, 100 * s).fill(hair);
  if (style === "ponytail") g.ellipse(112 * s, headY + 10 * s, 34 * s, 90 * s).fill(hair);
  // head
  g.ellipse(0, headY + 40 * s, 95 * s, 115 * s).fill(skin);
  g.ellipse(-96 * s, headY + 48 * s, 14 * s, 24 * s).fill(skin);
  g.ellipse(96 * s, headY + 48 * s, 14 * s, 24 * s).fill(skin);
  if (look.beard === "yes") g.ellipse(0, headY + 110 * s, 80 * s, 55 * s).fill({ color: hair, alpha: 0.85 });
  // front hair
  const top = headY - 60 * s;
  switch (style) {
    case "bald":
      g.ellipse(-90 * s, headY + 10 * s, 16 * s, 30 * s).fill(hair);
      g.ellipse(90 * s, headY + 10 * s, 16 * s, 30 * s).fill(hair);
      break;
    case "bun":
      g.circle(0, top - 30 * s, 48 * s).fill(hair);
      g.ellipse(0, top + 30 * s, 100 * s, 60 * s).fill(hair);
      break;
    case "messy":
      for (let i = -4; i <= 4; i++) g.poly([i * 24 * s - 20 * s, top + 40 * s, i * 24 * s, top - 30 * s + Math.abs(i) * 6 * s, i * 24 * s + 20 * s, top + 40 * s]).fill(hair);
      g.ellipse(0, top + 30 * s, 98 * s, 55 * s).fill(hair);
      break;
    case "curly":
      for (let i = 0; i < 11; i++) { const a = Math.PI + (i / 10) * Math.PI; g.circle(Math.cos(a) * 92 * s, top + 50 * s + Math.sin(a) * 70 * s, 32 * s).fill(hair); }
      break;
    case "slick":
      g.ellipse(0, top + 28 * s, 100 * s, 50 * s).fill(hair);
      g.poly([-100 * s, top + 40 * s, 60 * s, top - 10 * s, 100 * s, top + 50 * s]).fill(shade(hair, 1.25));
      break;
    default: // short, short_dyed, long, bob, ponytail fringe
      g.ellipse(0, top + 30 * s, 102 * s, 58 * s).fill(hair);
      g.poly([-102 * s, top + 40 * s, -20 * s, top + 70 * s, 60 * s, top + 40 * s, 102 * s, top + 60 * s, 102 * s, top + 20 * s, -102 * s, top + 20 * s]).fill(hair);
      if (look.hair_tip) g.ellipse(40 * s, top + 50 * s, 50 * s, 18 * s).fill(hex(look.hair_tip));
  }
  face(g, emotion, headY + 40 * s, s, hair);
  if (look.glasses === "yes") {
    g.circle(-36 * s, headY + 30 * s, 26 * s).stroke({ width: 5 * s, color: 0x222222 });
    g.circle(36 * s, headY + 30 * s, 26 * s).stroke({ width: 5 * s, color: 0x222222 });
    g.moveTo(-10 * s, headY + 30 * s).lineTo(10 * s, headY + 30 * s).stroke({ width: 4 * s, color: 0x222222 });
  }
  if (opts.elder) {
    g.moveTo(-60 * s, headY + 70 * s).quadraticCurveTo(-50 * s, headY + 76 * s, -42 * s, headY + 70 * s).stroke({ width: 2, color: shade(skin, 0.75) });
    g.moveTo(42 * s, headY + 70 * s).quadraticCurveTo(50 * s, headY + 76 * s, 60 * s, headY + 70 * s).stroke({ width: 2, color: shade(skin, 0.75) });
  }
  c.addChild(g);
  return c;
}

function face(g: Graphics, emotion: string, cy: number, s: number, hair: number) {
  const ink = 0x2a1c16;
  const ex = 36 * s, ey = cy - 10 * s;
  const brow = (dy1: number, dy2: number, side: 1 | -1) => {
    g.moveTo(side * (ex - 22 * s), ey - 34 * s + dy1 * s).lineTo(side * (ex + 22 * s), ey - 34 * s + dy2 * s).stroke({ width: 7 * s, color: shade(hair, 0.9), cap: "round" });
  };
  const eyes = (r = 9) => { g.circle(-ex, ey, r * s).fill(ink); g.circle(ex, ey, r * s).fill(ink); g.circle(-ex + 3 * s, ey - 3 * s, 3 * s).fill(0xffffff); g.circle(ex + 3 * s, ey - 3 * s, 3 * s).fill(0xffffff); };
  const arcEyes = () => { for (const side of [-1, 1]) g.moveTo(side * ex - 14 * s, ey + 2 * s).quadraticCurveTo(side * ex, ey - 12 * s, side * ex + 14 * s, ey + 2 * s).stroke({ width: 6 * s, color: ink, cap: "round" }); };
  const mouth = (curve: number, w = 34, open = 0) => {
    if (open) { g.ellipse(0, cy + 52 * s, w * 0.55 * s, open * s).fill(0x7a2a2a); return; }
    g.moveTo(-w * s, cy + 52 * s).quadraticCurveTo(0, cy + 52 * s + curve * s, w * s, cy + 52 * s).stroke({ width: 6 * s, color: 0x8a3a3a, cap: "round" });
  };
  const blush = (a = 0.35) => { g.ellipse(-60 * s, cy + 24 * s, 20 * s, 11 * s).fill({ color: 0xff7a8a, alpha: a }); g.ellipse(60 * s, cy + 24 * s, 20 * s, 11 * s).fill({ color: 0xff7a8a, alpha: a }); };
  switch (emotion) {
    case "happy": arcEyes(); brow(-4, -4, -1); brow(-4, -4, 1); mouth(22, 36); blush(0.25); break;
    case "sad": eyes(8); brow(-10, 2, -1); brow(-10, 2, 1); mouth(-14, 26); break;
    case "crying": eyes(8); brow(-12, 2, -1); brow(-12, 2, 1); mouth(-18, 28, 0);
      g.roundRect(-ex - 5 * s, ey + 12 * s, 10 * s, 40 * s, 5 * s).fill({ color: 0x7ec8ff, alpha: 0.8 });
      g.roundRect(ex - 5 * s, ey + 12 * s, 10 * s, 34 * s, 5 * s).fill({ color: 0x7ec8ff, alpha: 0.8 }); break;
    case "angry": eyes(8); brow(8, -6, -1); brow(8, -6, 1); mouth(-10, 30); break;
    case "shocked": eyes(12); brow(-14, -14, -1); brow(-14, -14, 1); mouth(0, 30, 20); break;
    case "smug": g.rect(-ex - 14 * s, ey - 4 * s, 28 * s, 6 * s).fill(ink); g.rect(ex - 14 * s, ey - 4 * s, 28 * s, 6 * s).fill(ink);
      brow(-2, -8, -1); brow(-8, -2, 1);
      g.moveTo(-26 * s, cy + 52 * s).quadraticCurveTo(10 * s, cy + 62 * s, 32 * s, cy + 40 * s).stroke({ width: 6 * s, color: 0x8a3a3a, cap: "round" }); break;
    case "loving": arcEyes(); brow(-6, -6, -1); brow(-6, -6, 1); mouth(16, 26); blush(0.5); break;
    case "worried": eyes(8); brow(-12, -2, -1); brow(-12, -2, 1); mouth(-6, 24); break;
    case "embarrassed": eyes(7); brow(-8, -2, -1); brow(-8, -2, 1); mouth(4, 20); blush(0.6); break;
    default: eyes(9); brow(0, 0, -1); brow(0, 0, 1); mouth(6, 28);
  }
  g.moveTo(0, cy + 6 * s).lineTo(-6 * s, cy + 26 * s).lineTo(4 * s, cy + 28 * s).stroke({ width: 4 * s, color: 0x000000, alpha: 0.18 });
}

/** Small round map sprite with initials. */
export function token(look: Appearance, initials: string): Container {
  const c = new Container();
  const g = new Graphics();
  g.circle(0, 0, 13).fill(hex(look.accent, 0x2e86c1)).stroke({ width: 3, color: 0xffffff });
  g.circle(0, -4, 7).fill(hex(look.skin, 0xe8c0a0));
  g.ellipse(0, -9, 7, 4).fill(hex(look.hair, 0x222222));
  c.addChild(g);
  (c as any).initials = initials;
  return c;
}
