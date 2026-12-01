// The illustrated art set: manifest, URLs and texture loading.
import { Assets, Texture } from "pixi.js";
import { api } from "./api";
import type { Scene } from "./types";

export interface ArtManifest {
  portraits: Record<string, string[]>;
  portrait_urls: Record<string, string>;
  backgrounds: string[];
  title: boolean;
  map: boolean;
  map_pins: Record<string, [number, number]>;
  version?: number;
}

export let art: ArtManifest = { portraits: {}, portrait_urls: {}, backgrounds: [], title: false, map: false, map_pins: {} };
const v = () => (art.version ? `?v=${art.version}` : "");

export async function loadArt(): Promise<ArtManifest> {
  try { art = await api<ArtManifest>("/api/art"); } catch { /* keep defaults */ }
  return art;
}

const SILHOUETTE = "/art/portraits/_silhouette/neutral.webp";

export function portraitUrl(id: string, emotion = "neutral"): string {
  const set = art.portraits[id];
  if (!set?.length) return SILHOUETTE + v();
  const e = set.includes(emotion) ? emotion : "neutral";
  return `${art.portrait_urls[id] ?? `/art/portraits/${id}`}/${e}.webp${v()}`;
}

export function isNight(simTime: string): boolean {
  const h = parseInt(simTime.slice(11, 13), 10);
  return !(h >= 6 && h < 18);
}

export function backgroundUrl(locId: string | undefined, simTime: string): string {
  const tod = isNight(simTime) ? "night" : "day";
  const other = tod === "day" ? "night" : "day";
  if (locId && art.backgrounds.includes(`${locId}_${tod}`)) return `/art/backgrounds/${locId}_${tod}.webp${v()}`;
  if (locId && art.backgrounds.includes(`${locId}_${other}`)) return `/art/backgrounds/${locId}_${other}.webp${v()}`;
  return titleUrl();
}

export const titleUrl = () => (art.title ? `/art/title.webp${v()}` : "");
export const mapUrl = () => (art.map ? `/art/map.webp${v()}` : "");

const pending = new Map<string, Promise<Texture | null>>();

export function texture(url: string): Promise<Texture | null> {
  if (!url) return Promise.resolve(null);
  if (!pending.has(url)) pending.set(url, Assets.load<Texture>(url).catch(() => null));
  return pending.get(url)!;
}

/** Load everything a scene needs (backgrounds, every portrait/expression, audio) up front. */
export async function preloadScene(scene: Scene, timeoutMs = 4000): Promise<void> {
  const urls = new Set<string>();
  if (scene.location) urls.add(backgroundUrl(scene.location.id, scene.sim_time));
  else if (titleUrl()) urls.add(titleUrl());
  for (const c of scene.cast) {
    urls.add(portraitUrl(c.id, "neutral"));
    for (const s of scene.shots) if (s.speaker === c.id || s.character === c.id) urls.add(portraitUrl(c.id, s.emotion));
  }
  if (scene.mode === "map" && mapUrl()) urls.add(mapUrl());
  for (const s of scene.shots) if (s.audio) { const a = new Audio(); a.preload = "auto"; a.src = `/audio/${s.audio}`; }
  const all = Promise.all([...urls].map(texture));
  await Promise.race([all, new Promise((r) => setTimeout(r, timeoutMs))]);
}
