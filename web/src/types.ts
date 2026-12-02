export type Lang = "en" | "zh-TW";

export interface Appearance {
  skin: string; hair: string; hair_style: string; accent: string; glasses: string;
  beard?: string; hair_tip?: string;
}

export interface CastMember {
  id: string; name_en: string; name_zh: string; gender?: string; age?: number;
  appearance: Appearance; archetype?: string;
}

export interface Shot {
  type: "establish" | "line" | "reaction" | "narration" | "action";
  speaker: string; character: string; emotion: string; action: string;
  text: Record<string, string>; duration_s: number; audio?: string;
}

export interface LocationInfo { id: string; name_en: string; name_zh: string; kind: string; pos: [number, number]; }

export interface Scene {
  scene_id: string; episode: number; seq: number; kind: "scene" | "recap" | "end";
  title: string; storyline_title?: string; slot?: string; beat?: string; sim_time: string;
  mode: "closeup" | "map"; location: LocationInfo | null; cast: CastMember[];
  language: Lang; subtitles: string; card: string | null; shots: Shot[]; summary: string;
  cliffhanger: boolean; duration_s: number; final?: boolean;
}

export interface Broll {
  type: "broll"; line: string; positions: Record<string, string>;
  cast: CastMember[]; locations: LocationInfo[];
}

export interface Status {
  state: string; note: string; episode: { number: number; season: number; title: string } | null;
  language: Lang; subtitles: string; sim_time: string; town: { name_en: string; name_zh: string };
  buffer: { scenes: number; seconds: number; target_scenes: number; target_seconds: number };
  produced_s: number; target_s: number; llm: Record<string, unknown>;
  avg_scene_production_s: number | null; arbiter_version: string | null; jobs: string[];
  last_error: string | null; population: number;
}

export interface Episode {
  number: number; season: number; title: { en?: string; "zh-TW"?: string }; summary: string | null; summary_zh: string | null;
  cliffhanger: string | null; sim_start: string; sim_end: string | null; scenes: number; minutes: number;
  language: Lang; airing: boolean; still: { location: string; sim_time: string } | null; lead: string[];
}
