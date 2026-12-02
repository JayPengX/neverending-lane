"""The show runtime: episodes, the production line, the broadcast playhead and
clean save/stop.

Production line (GPU only works on what viewers are about to watch):
    Director picks -> clock advances (rules) -> lazy catch-up -> Scene Writer ->
    validator + continuity check -> apply to world -> translate + voice -> buffer
The playhead airs buffered scenes in order, like TV with a broadcast delay; if the
buffer ever runs dry it shows B-roll (town map, ambient narration), never a spinner.
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
import time
from pathlib import Path

from .agents.memory import MemoryIndex, make_embedder
from .agents.reflection import compress, compression_due, reflect, reflection_due
from .archive.store import Store
from .config import ShowConfig
from .director.director import Director
from .llm.client import LLMClient, LLMInvalid, LLMUnavailable
from .production.producer import Producer
from .production.tts import make_tts
from .scheduler.jobs import JobKind, JobQueue, SceneBuffer
from .sim.catchup import catch_up, needs_catch_up
from .sim.rules import advance_time, where_now
from .sim.seed import seed_town
from .writer.schema import EpisodeMeta, Recap
from .writer.writer import SceneRejected, SceneWriter, apply_scene

log = logging.getLogger("show")

BROLL_LINES = {
    "en": ["Meanwhile, life goes on in Lantern Bay.", "The tide comes in. The tide goes out.",
           "Somewhere in town, someone is keeping a secret.", "The lanterns flicker along the harbor."],
    "zh-TW": ["與此同時，燈灣鎮的日子照常過著。", "潮水來了又走。", "鎮上的某個角落，有人正守著一個秘密。",
              "港邊的燈籠在風中閃爍。"],
}


class Show:
    def __init__(self, cfg: ShowConfig, llm=None, tts=None, embedder=None) -> None:
        self.cfg = cfg
        data = cfg.data_dir
        data.mkdir(parents=True, exist_ok=True)
        self.store = Store(data / "world.db")
        self.store.load()
        if self.store.event_count() == 0:
            t = cfg.town
            seed_town(self.store, t.name_en, t.name_zh, t.start_date)
        self.llm = llm or LLMClient(cfg.llm, self.store)
        self.memory = MemoryIndex(self.store, embedder or make_embedder(
            "fastembed", cache_dir=str(data / "embed-cache")))
        s = cfg.show
        self.director = Director(self.store, cfg.town.seed, llm=self.llm, rating=cfg.town.content_rating,
                                 comic_every_n=s.comic_every_n)
        self.writer = SceneWriter(self.store, self.llm, self.memory, s.dialogue_language,
                                  cfg.town.content_rating, tuple(s.scene_lines))
        self.tts = tts or make_tts(cfg.tts.engine, cfg.resolve(cfg.tts.models_dir))
        self.audio_dir = data / "audio"
        self.producer = Producer(self.store, self.llm, self.tts, self.audio_dir, s.dialogue_language,
                                 s.subtitles)
        self.buffer = SceneBuffer(s.buffer_min_scenes, s.buffer_min_seconds)
        self.jobs = JobQueue()
        self.state = "idle"  # idle | warming | playing | ending | stopping
        self.status_note = ""
        self.episode: dict | None = None
        self.produced_s = 0.0
        self.seq = 0
        self.final_queued = False
        self.now_playing: dict | None = None
        self.play_started = 0.0
        self.in_broll = False
        self.listeners: set[asyncio.Queue] = set()
        self.metrics: dict = {"scene_seconds": [], "last_error": None}
        self._tasks: list[asyncio.Task] = []
        self._voice_q: asyncio.Queue = asyncio.Queue()
        self.stop_event = asyncio.Event()
        self._lock = asyncio.Lock()

    # ----------------------------------------------------------- broadcast
    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=200)
        self.listeners.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self.listeners.discard(q)

    def broadcast(self, msg: dict) -> None:
        for q in list(self.listeners):
            try:
                q.put_nowait(msg)
            except asyncio.QueueFull:
                pass

    def hello(self) -> dict:
        offset = time.time() - self.play_started if self.now_playing else 0
        return {"type": "hello", "status": self.status(), "scene": self.now_playing,
                "offset": round(offset, 2), "broll": self.broll_payload() if self.in_broll else None,
                "next_episode": self.next_episode_number()}

    def next_episode_number(self) -> int:
        row = self.store.db.execute("SELECT MAX(number) FROM episodes").fetchone()
        return (row[0] or 0) + 1

    def status(self) -> dict:
        times = self.metrics["scene_seconds"][-10:]
        w = self.store.world
        return {
            "state": self.state, "note": self.status_note,
            "episode": self.episode, "language": self.writer.language,
            "subtitles": self.producer.subtitles,
            "sim_time": w.now, "town": w.town,
            "buffer": {"scenes": len(self.buffer), "seconds": round(self.buffer.seconds),
                       "target_scenes": self.buffer.min_scenes, "target_seconds": self.buffer.min_seconds},
            "produced_s": round(self.produced_s), "target_s": self.cfg.show.episode_target_minutes * 60,
            "llm": self.llm.stats.as_dict(),
            "avg_scene_production_s": round(sum(times) / len(times), 1) if times else None,
            "arbiter_version": getattr(self.llm, "arbiter_version", None),
            "jobs": self.jobs.kinds(),
            "last_error": self.metrics["last_error"],
            "population": len(w.alive()),
        }

    def _status_changed(self, note: str | None = None) -> None:
        if note is not None:
            self.status_note = note
        self.broadcast({"type": "status", "status": self.status()})

    # --------------------------------------------------------------- start
    async def start(self, language: str | None = None, subtitles: str | None = None) -> dict:
        async with self._lock:
            if self.state not in ("idle",):
                return self.status()
            if language in ("en", "zh-TW"):
                self.writer.language = self.producer.language = language
            if subtitles in ("none", "en", "zh-TW"):
                self.producer.subtitles = subtitles
            self.stop_event.clear()
            self.state = "warming"
            self._status_changed("Getting the town ready…")
            store, w = self.store, self.store.world
            prev = store.db.execute("SELECT * FROM episodes ORDER BY number DESC LIMIT 1").fetchone()
            number = (prev["number"] + 1) if prev else 1
            start_year = int(self.cfg.town.start_date[:4])
            gap_days = 0
            if prev and self.cfg.show.catch_up_on_start:
                lo, hi = self.cfg.show.gap_between_sessions_days
                gap_days = random.Random(f"{self.cfg.town.seed}:gap:{number}").randint(lo, hi)
                self._status_changed(f"Simulating {gap_days} days off-screen…")
                await asyncio.to_thread(advance_time, store, self.cfg.town.seed, gap_days * 24,
                                        (self.cfg.town.population_min, self.cfg.town.population_max))
            else:
                await asyncio.to_thread(advance_time, store, self.cfg.town.seed, 1,
                                        (self.cfg.town.population_min, self.cfg.town.population_max))
            # population control: newcomers hook into existing storylines
            from .director.newcomers import create_newcomer

            while (store.kv_get("newcomer_wanted") or len(w.alive()) < self.cfg.town.population_min) \
                    and len(w.alive()) < self.cfg.town.population_max:
                self._status_changed("A newcomer is arriving in town…")
                if not await create_newcomer(store, self.llm, self.cfg.town.seed, self.cfg.town.content_rating):
                    break
            season = w.time.year - start_year + 1
            store.emit("episode_started", {"episode": number, "season": season}, source="director")
            store.db.execute("INSERT INTO episodes (number, season, started_at, sim_start, language) "
                             "VALUES (?,?,?,?,?)", (number, season, time.time(), w.now, self.writer.language))
            store.commit()
            self.episode = {"number": number, "season": season, "gap_days": gap_days,
                            "title": f"Episode {number}"}
            self.produced_s, self.seq, self.final_queued = 0.0, 0, False
            self.director.history.clear()
            self._voice_q = asyncio.Queue()
            self._tasks = [asyncio.create_task(self._producer_loop(prev), name="producer"),
                           asyncio.create_task(self._voice_loop(), name="voice"),
                           asyncio.create_task(self._playhead_loop(), name="playhead")]
            self._status_changed("Warming up the broadcast…")
            return self.status()

    async def _opening(self, prev) -> None:
        lang = self.writer.language
        town = self.store.world.town
        number = self.episode["number"]
        title = (f"{town.get('name_zh')} 第 {number} 集" if lang == "zh-TW"
                 else f"Neverending Lane — Episode {number}")
        lines: list[str]
        if prev is None:
            lines = (["歡迎來到燈灣鎮。", "一個海風、燈籠和秘密交織的小鎮。", "在這裡，每個人都藏著一點什麼。"]
                     if lang == "zh-TW" else
                     ["Welcome to Lantern Bay.", "A small town of sea breezes, lanterns and secrets.",
                      "Here, everybody is hiding something."])
        else:
            active = ", ".join(s.title for s in self.director.active()) or "none"
            gap = self.episode["gap_days"]
            try:
                recap = await self.llm.structured("recap", {
                    "language_name": {"en": "English", "zh-TW": "Traditional Chinese (Taiwan)"}[lang],
                    "language_rules": "Traditional characters, Taiwanese phrasing." if lang == "zh-TW" else "",
                    "last_summary": prev["summary"] or prev["title"] or "", "cliffhanger": prev["cliffhanger"] or "",
                    "storylines": active, "gap": f"{gap} days",
                }, Recap, priority="normal", purpose="recap", max_tokens=500, stop_event=self.stop_event)
                lines = (["前情提要……"] if lang == "zh-TW" else ["Previously on Neverending Lane…"]) + recap.narration[:6]
            except Exception as exc:
                log.warning("recap failed: %s", exc)
                lines = ["前情提要……"] if lang == "zh-TW" else ["Previously on Neverending Lane…"]
            if gap:
                lines.append(f"與此同時，{gap} 天後……" if lang == "zh-TW" else f"Meanwhile, {gap} days later…")
        self.seq += 1
        scene = await self.producer.narration("recap", lines, number, self.seq, title, self.stop_event)
        self.buffer.push(scene)
        self.produced_s += scene["duration_s"]

    # ---------------------------------------------------------- production
    async def _producer_loop(self, prev) -> None:
        try:
            await self._opening(prev)
        except Exception as exc:
            log.exception("opening failed: %s", exc)
        failures = 0
        while not self.stop_event.is_set():
            try:
                if self.final_queued:
                    await self._maintenance_or_sleep()
                    continue
                pending = len(self.buffer) + self._voice_q.qsize()
                if pending < self.buffer.min_scenes + 2 or (self.buffer.needs_more()
                                                            and self._voice_q.qsize() == 0):
                    await self._produce_scene()
                    failures = 0
                else:
                    await self._maintenance_or_sleep()
            except asyncio.CancelledError:
                raise
            except LLMUnavailable as exc:
                if self.stop_event.is_set():
                    break
                self.metrics["last_error"] = f"hub unavailable: {exc}"
                self._status_changed("Waiting for the AI hub (busy or off)…")
                await asyncio.sleep(10)
            except (SceneRejected, LLMInvalid) as exc:
                failures += 1
                self.metrics["last_error"] = f"scene rejected: {exc}"
                log.warning("scene rejected, trying another: %s", exc)
                if failures > 5:
                    await asyncio.sleep(15)
            except Exception as exc:
                failures += 1
                self.metrics["last_error"] = repr(exc)
                log.exception("production error")
                await asyncio.sleep(min(30, 3 * failures))

    async def _produce_scene(self) -> None:
        t0 = time.monotonic()
        store = self.store
        target = self.cfg.show.episode_target_minutes * 60
        remaining = target - self.produced_s
        cliff = remaining <= 150
        now = store.world.time
        finale = cliff and (now.month == 12 or (now.month == 11 and now.day > 15))  # a season = a sim year
        if finale:
            self.episode["finale"] = True
        brief = await self.director.next_scene(cliffhanger=cliff, finale=finale)
        prev_time = store.world.now
        await asyncio.to_thread(advance_time, store, self.cfg.town.seed, brief.hours_later,
                                (self.cfg.town.population_min, self.cfg.town.population_max))
        prio = self.buffer.urgency()
        self._status_changed(f"Writing: {brief.storyline_title} ({brief.beat})")
        for cid in brief.cast:
            if needs_catch_up(store, cid):
                await catch_up(store, self.llm, self.memory, cid, priority=prio, stop_event=self.stop_event)
        store.commit()
        draft = await self.writer.write(brief, priority=prio, stop_event=self.stop_event)
        self.seq += 1
        scene_id = f"e{self.episode['number']}s{self.seq}"
        apply_scene(store, brief, draft, scene_id)
        self.director.after_scene(brief, draft.summary)
        store.commit()
        # Voicing (CPU) runs in parallel with writing the next scene (GPU), in order.
        from .production.tts import estimate_seconds

        est = sum(estimate_seconds(s.text, self.writer.language) for s in draft.shots if s.text)
        self.produced_s += est
        self.metrics["scene_seconds"].append(round(time.monotonic() - t0, 1))
        self.metrics["last_error"] = None
        await self._voice_q.put(("scene", brief, draft, scene_id, self.seq, prev_time))
        if cliff:
            self.final_queued = True
            self.seq += 1
            await self._voice_q.put(("end", None, None, None, self.seq, None))
        while self._voice_q.qsize() > 2 and not self.stop_event.is_set():
            await asyncio.sleep(0.5)  # don't run too far ahead of the voice actors
        for cid in brief.cast:  # queue cheap maintenance for later
            if reflection_due(store, cid):
                self.jobs.push(JobKind.MAINTAIN, f"reflect:{cid}", task="reflect", cid=cid)
            if len(compression_due(store, cid)) >= 5:
                self.jobs.push(JobKind.MAINTAIN, f"compress:{cid}", task="compress", cid=cid)
        self._status_changed("")

    async def _voice_loop(self) -> None:
        """Package + voice produced scenes in order, then put them in the buffer."""
        while True:
            kind, brief, draft, scene_id, seq, prev_time = await self._voice_q.get()
            try:
                if kind == "end":
                    lang = self.writer.language
                    scene = await self.producer.narration(
                        "end", ["待續……" if lang == "zh-TW" else "To be continued…"],
                        self.episode["number"], seq, "To be continued", self.stop_event)
                    scene["final"] = True
                else:
                    scene = await self.producer.package(brief, draft, scene_id, self.episode["number"], seq,
                                                        prev_time, self.stop_event)
                self.buffer.push(scene)
                self._status_changed()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("voicing %s failed", scene_id)
            finally:
                self._voice_q.task_done()

    async def _maintenance_or_sleep(self) -> None:
        job = self.jobs.pop(buffer_full=self.buffer.full())
        if job is None:
            await asyncio.sleep(2)
            return
        try:
            if job.payload.get("task") == "reflect":
                await reflect(self.store, self.llm, job.payload["cid"])
            elif job.payload.get("task") == "compress":
                await compress(self.store, self.llm, job.payload["cid"])
        except LLMUnavailable:
            raise
        except Exception as exc:
            log.warning("maintenance job %s failed: %s", job.name, exc)

    # ------------------------------------------------------------ playhead
    def broll_payload(self) -> dict:
        w = self.store.world
        lang = self.writer.language
        where = where_now(w, self.cfg.town.seed)
        return {"type": "broll", "line": random.choice(BROLL_LINES.get(lang, BROLL_LINES["en"])),
                "positions": {cid: loc for cid, (loc, _a) in where.items()},
                "cast": [{"id": c.id, "name_en": c.name_en, "name_zh": c.name_zh, "appearance": c.appearance}
                         for c in w.alive()],
                "locations": [{"id": l.id, "name_en": l.name_en, "name_zh": l.name_zh, "kind": l.kind,
                               "pos": list(l.pos)} for l in w.locations.values()]}

    async def _playhead_loop(self) -> None:
        warm_until = time.time() + 3
        try:
            while not self.stop_event.is_set():
                if self.now_playing:
                    if time.time() - self.play_started < self.now_playing["duration_s"] + 0.8:
                        await asyncio.sleep(0.25)
                        continue
                    finished = self.now_playing
                    self._mark(finished, "aired")
                    self.now_playing = None
                    if finished.get("final"):
                        await self._end_episode()
                        return
                # warm-up: title card / town map with ambient sound until a real head start is buffered
                if self.state == "warming" and (len(self.buffer) < min(3, self.buffer.min_scenes)
                                                and self.buffer.seconds < min(180, self.buffer.min_seconds)
                                                and time.time() < warm_until + 300):
                    if not self.in_broll:
                        self.in_broll = True
                        self.broadcast(self.broll_payload())
                    await asyncio.sleep(1)
                    continue
                nxt = self.buffer.pop()
                if nxt:
                    self.state = "playing"
                    self.in_broll = False
                    self.now_playing = nxt
                    self.play_started = time.time()
                    self.broadcast({"type": "scene", "scene": nxt, "offset": 0})
                    upcoming = self.buffer.peek()
                    if upcoming:  # let players preload art and audio for the next scene
                        self.broadcast({"type": "prefetch", "scene": upcoming})
                    self._status_changed()
                else:
                    if not self.in_broll:
                        self.in_broll = True
                        self.broadcast(self.broll_payload())
                    await asyncio.sleep(1)
        except asyncio.CancelledError:
            pass

    def _mark(self, scene: dict, status: str) -> None:
        with self.store.lock:
            self.store.db.execute("UPDATE scenes SET status = ?, aired_at = ? WHERE id = ?",
                                  (status, time.time() if status == "aired" else None, scene["scene_id"]))
        if status == "aired" and scene.get("kind") == "scene":
            self.store.emit("scene_aired", {"scene": scene["scene_id"], "episode": scene["episode"]},
                            source="director")
            self.store.commit()

    async def _end_episode(self) -> None:
        self.state = "ending"
        self.stop_event.set()
        for t in self._tasks:
            if t is not asyncio.current_task():
                t.cancel()
        await self._finish_episode()
        self.state = "idle"
        self.broadcast({"type": "episode_end", "episode": self.episode})
        self._status_changed("Episode over. Press Start for the next one.")

    # ---------------------------------------------------------------- stop
    async def stop(self, reason: str = "user") -> dict:
        async with self._lock:
            if self.state == "idle":
                return self.status()
            self.state = "stopping"
            self._status_changed("Saving…")
            self.stop_event.set()
            for t in self._tasks:
                t.cancel()
            await asyncio.gather(*self._tasks, return_exceptions=True)
            self._tasks = []
            if self.now_playing:
                self._mark(self.now_playing, "aired")
                self.now_playing = None
            for s in self.buffer.clear():
                self._mark(s, "unaired")
            if self._aired_story_scenes() == 0:
                self._discard_episode()  # nothing aired: the next Start reuses this number
            else:
                await self._finish_episode(timeout=20 if reason == "user" else 8)
            self.state = "idle"
            self.in_broll = False
            self.broadcast({"type": "stopped", "reason": reason})
            self._status_changed("Stopped and saved.")
            return self.status()

    def _aired_story_scenes(self) -> int:
        if not self.episode:
            return 0
        return self.store.db.execute("SELECT COUNT(*) FROM scenes WHERE episode = ? AND status = 'aired' "
                                     "AND json_extract(script, '$.kind') = 'scene'", (self.episode["number"],)).fetchone()[0]

    def _discard_episode(self) -> None:
        number = self.episode["number"]
        with self.store.lock:
            self.store.db.execute("DELETE FROM scenes WHERE episode = ?", (number,))
            self.store.db.execute("DELETE FROM episodes WHERE number = ?", (number,))
        self.store.commit()
        log.info("episode %s had no aired scenes; discarded", number)
        self.episode = None

    async def _finish_episode(self, timeout: float = 30) -> None:
        if not self.episode:
            return
        store = self.store
        number = self.episode["number"]
        rows = store.db.execute("SELECT script FROM scenes WHERE episode = ? AND status = 'aired' "
                                "ORDER BY seq", (number,)).fetchall()
        scenes = [json.loads(r[0]) for r in rows]
        story = [s for s in scenes if s.get("kind") == "scene"]
        cliff = story[-1]["summary"] if story else ""
        title_en, title_zh, summary, summary_zh = f"Episode {number}", f"第 {number} 集", "", ""
        if story:
            try:
                meta = await asyncio.wait_for(self.llm.structured("episode_meta", {
                    "scenes": "\n".join(f"- {s['summary']}" for s in story), "cliffhanger": cliff,
                }, EpisodeMeta, priority="background", purpose="episode_meta", max_tokens=400), timeout)
                title_en, title_zh, summary, summary_zh = meta.title_en, meta.title_zh, meta.summary, meta.summary_zh
            except Exception as exc:
                log.warning("episode meta failed (%s); using defaults", exc)
        with store.lock:
            store.db.execute("UPDATE episodes SET title = ?, ended_at = ?, sim_end = ?, cliffhanger = ?, "
                             "summary = ?, summary_zh = ?, recap = ? WHERE number = ?",
                             (json.dumps({"en": title_en, "zh-TW": title_zh}, ensure_ascii=False),
                              time.time(), store.world.now, cliff, summary[:4000], summary_zh[:2000], None, number))
        self.episode["title"] = title_en
        store.commit()
        store.snapshot(f"episode {number}")

    async def shutdown(self) -> None:
        await self.stop("hub")
        await self.llm.aclose()
        self.store.close()

    # ----------------------------------------------------------- archive
    def episodes(self) -> list[dict]:
        """Every episode with aired scenes (oldest first), with a still for its thumbnail."""
        from collections import Counter

        out = []
        airing = self.episode["number"] if self.episode and self.state != "idle" else None
        for r in self.store.db.execute("SELECT * FROM episodes ORDER BY number"):
            title = json.loads(r["title"]) if r["title"] else {"en": f"Episode {r['number']}"}
            scenes = self.episode_scenes(r["number"])
            if self.now_playing and r["number"] == airing:
                scenes.append(self.now_playing)
            story = [x for x in scenes if x.get("kind") == "scene"]
            if not story and r["number"] != airing:
                continue
            speakers = Counter(sh.get("speaker") for x in story for sh in x.get("shots", []) if sh.get("speaker"))
            places = Counter((x["location"]["id"], x["sim_time"][11:13]) for x in story if x.get("location"))
            still = None
            if places:
                (loc, hour), _ = places.most_common(1)[0]
                still = {"location": loc, "sim_time": f"2000-01-01T{hour}:00"}
            out.append({"number": r["number"], "season": r["season"], "title": title,
                        "summary": r["summary"], "summary_zh": r["summary_zh"], "cliffhanger": r["cliffhanger"], "sim_start": r["sim_start"],
                        "sim_end": r["sim_end"], "scenes": len(scenes),
                        "minutes": round(sum(x.get("duration_s", 0) for x in scenes) / 60, 1),
                        "language": r["language"], "airing": r["number"] == airing,
                        "still": still, "lead": [c for c, _ in speakers.most_common(2)]})
        return out

    def episode_scenes(self, number: int) -> list[dict]:
        rows = self.store.db.execute("SELECT script FROM scenes WHERE episode = ? AND status = 'aired' "
                                     "ORDER BY seq", (number,)).fetchall()
        return [json.loads(r[0]) for r in rows]

    def audio_path(self, rel: str) -> Path | None:
        p = (self.audio_dir / rel).resolve()
        return p if self.audio_dir.resolve() in p.parents and p.exists() else None
