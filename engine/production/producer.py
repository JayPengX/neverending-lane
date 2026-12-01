"""Production: turn an applied SceneDraft into a playable scene package
(bilingual text, voiced audio, durations, art references) and archive it."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from pathlib import Path

from ..archive.store import Store
from ..continuity.zh import to_traditional
from ..director.director import SceneBrief
from ..writer.schema import SceneDraft, Translation
from .tts import estimate_seconds

log = logging.getLogger("show.production")

LANG_NAME = {"en": "English", "zh-TW": "Traditional Chinese (Taiwan)"}
TARGET_RULES = {"en": "Natural spoken English.",
                "zh-TW": "Use Traditional characters and Taiwanese phrasing only."}
GAP_S = {"establish": 2.5, "reaction": 1.6, "action": 1.8}


def cast_info(store: Store, ids: list[str]) -> list[dict]:
    w = store.world
    out = []
    for cid in ids:
        c = w.characters[cid]
        out.append({"id": cid, "name_en": c.name_en, "name_zh": c.name_zh, "gender": c.gender,
                    "age": c.age(w.time), "appearance": c.appearance, "archetype": c.archetype})
    return out


def time_card(prev_time: str | None, now: str, lang: str) -> str | None:
    from ..sim.world import parse_time

    if not prev_time:
        return None
    hours = (parse_time(now) - parse_time(prev_time)).total_seconds() / 3600
    if hours < 20:
        return None
    days = round(hours / 24)
    if lang == "zh-TW":
        return "第二天……" if days <= 1 else (f"{days} 天後……" if days < 30 else f"{round(days / 30)} 個月後……")
    return "The next day…" if days <= 1 else (f"{days} days later…" if days < 30
                                             else f"{round(days / 30)} months later…")


class Producer:
    def __init__(self, store: Store, llm, tts, audio_dir: Path, language: str, subtitles: str) -> None:
        self.store = store
        self.llm = llm
        self.tts = tts
        self.audio_dir = Path(audio_dir)
        self.language = language
        self.subtitles = subtitles

    async def translate(self, lines: list[str], target: str, stop_event=None) -> list[str]:
        if not lines:
            return []
        try:
            out = await self.llm.structured("translate", {
                "target_rules": TARGET_RULES[target], "count": len(lines),
                "source_name": LANG_NAME[self.language], "target_name": LANG_NAME[target],
                "lines": "\n".join(f"{i + 1}. {t}" for i, t in enumerate(lines)),
            }, Translation, priority="background", purpose="translate", temperature=0.2,
                max_tokens=1500, stop_event=stop_event)
            res = [t.strip() for t in out.lines]
            if len(res) != len(lines):
                raise ValueError(f"got {len(res)} lines for {len(lines)}")
            if target == "zh-TW":
                res = [to_traditional(t) for t in res]
            return res
        except Exception as exc:
            log.warning("subtitle translation failed: %s", exc)
            return [""] * len(lines)

    async def package(self, brief: SceneBrief, draft: SceneDraft, scene_id: str, episode: int, seq: int,
                      prev_time: str | None, stop_event=None) -> dict:
        w = self.store.world
        lang = self.language
        loc = w.locations[brief.location]
        texts = [s.text for s in draft.shots if s.text]
        subs: list[str] = []
        if self.subtitles not in ("none", lang) and texts:
            subs = await self.translate(texts, self.subtitles, stop_event)
        sub_iter = iter(subs)
        shots = []
        for i, s in enumerate(draft.shots):
            shot = {"type": s.type, "speaker": s.speaker, "character": s.character or s.speaker,
                    "emotion": s.emotion, "action": s.action, "text": {}}
            if s.text:
                shot["text"][lang] = s.text
                if subs:
                    shot["text"][self.subtitles] = next(sub_iter, "")
            shots.append(shot)
            shot["duration_s"] = round(estimate_seconds(s.text, lang), 2) if s.text else GAP_S.get(s.type, 1.5)
            if s.text and s.type in ("line", "narration"):
                voice = (w.characters[s.speaker].voice if s.type == "line" and s.speaker in w.characters
                         else {"en": "bm_george", "zh": "zm_yunjian", "speed": 0.95})
                fname = f"{scene_id}_{i:02d}.ogg"
                path = self.audio_dir / f"ep{episode:04d}" / fname
                try:
                    dur = await asyncio.to_thread(self.tts.synthesize, s.text, voice, lang, s.emotion, path)
                except Exception as exc:
                    log.warning("TTS failed for %s: %s", fname, exc)
                    dur = None
                if dur:
                    shot["audio"] = f"ep{episode:04d}/{fname}"
                    shot["duration_s"] = round(dur + 0.35, 2)
        scene = {
            "scene_id": scene_id, "episode": episode, "seq": seq, "kind": "scene",
            "storyline_id": brief.storyline_id, "slot": brief.slot, "beat": brief.beat,
            "trope": brief.trope, "storyline_title": brief.storyline_title, "title": draft.title,
            "sim_time": w.now, "mode": draft.mode,
            "location": {"id": loc.id, "name_en": loc.name_en, "name_zh": loc.name_zh, "kind": loc.kind,
                         "pos": list(loc.pos)},
            "cast": cast_info(self.store, brief.cast),
            "language": lang, "subtitles": self.subtitles,
            "card": time_card(prev_time, w.now, lang),
            "shots": shots,
            "summary": draft.summary,
            "cliffhanger": bool(brief.cliffhanger),
        }
        scene["duration_s"] = round(sum(s["duration_s"] for s in shots) + (3 if scene["card"] else 0), 1)
        self.archive(scene, status="buffered")
        return scene

    async def narration(self, kind: str, lines: list[str], episode: int, seq: int, title: str,
                        stop_event=None) -> dict:
        """Recap / title / 'to be continued' cards voiced by the narrator."""
        lang = self.language
        scene_id = f"e{episode}{kind[:1]}{seq}"
        subs = []
        if self.subtitles not in ("none", lang) and lines:
            subs = await self.translate(lines, self.subtitles, stop_event)
        shots = []
        voice = {"en": "bm_george", "zh": "zm_yunjian", "speed": 0.95}
        for i, t in enumerate(lines):
            shot = {"type": "narration", "speaker": "", "character": "", "emotion": "neutral",
                    "action": "", "text": {lang: t}, "duration_s": round(estimate_seconds(t, lang), 2)}
            if subs:
                shot["text"][self.subtitles] = subs[i]
            fname = f"{scene_id}_{i:02d}.ogg"
            try:
                dur = await asyncio.to_thread(self.tts.synthesize, t, voice, lang, "neutral",
                                              self.audio_dir / f"ep{episode:04d}" / fname)
            except Exception as exc:
                log.warning("narrator TTS failed: %s", exc)
                dur = None
            if dur:
                shot["audio"] = f"ep{episode:04d}/{fname}"
                shot["duration_s"] = round(dur + 0.4, 2)
            shots.append(shot)
        scene = {"scene_id": scene_id, "episode": episode, "seq": seq, "kind": kind, "title": title,
                 "sim_time": self.store.world.now, "mode": "map", "location": None, "cast": [],
                 "language": lang, "subtitles": self.subtitles, "card": None, "shots": shots,
                 "summary": title, "cliffhanger": False}
        scene["duration_s"] = round(sum(s["duration_s"] for s in shots), 1)
        self.archive(scene, status="buffered")
        return scene

    def archive(self, scene: dict, status: str) -> None:
        with self.store.lock:
            self.store.db.execute(
                "INSERT OR REPLACE INTO scenes (id, episode, seq, storyline_id, sim_time, created_at, status, "
                "language, duration_s, script, audio) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (scene["scene_id"], scene["episode"], scene["seq"], scene.get("storyline_id"),
                 scene["sim_time"], time.time(), status, scene["language"], scene["duration_s"],
                 json.dumps(scene, ensure_ascii=False),
                 json.dumps([s.get("audio") for s in scene["shots"] if s.get("audio")])))
