"""Headless soak test (Phase B6): fast-forward many sim years with the rules engine,
the lifecycle engine and the Director's storyline machinery, and report what an
endless show needs to stay healthy: DB size, prompt sizes, population stability,
storyline variety, and a lore sample to read for contradictions.

Lazy catch-up via the LLM is optional (``catch_up_sample``) because it needs the hub.
"""

from __future__ import annotations

import asyncio
import json
import random
import time
from collections import Counter

from .agents.memory import HashEmbedder, MemoryIndex
from .archive.store import Store
from .config import ShowConfig
from .director.director import Director
from .director.newcomers import create_newcomer
from .director.tropes import BEATS
from .sim.rules import advance_time
from .sim.seed import seed_town
from .writer.writer import SceneWriter


def run_soak(cfg: ShowConfig, years: int = 50, catch_up_sample: int = 0) -> dict:
    return asyncio.run(_soak(cfg, years, catch_up_sample))


async def _soak(cfg: ShowConfig, years: int, catch_up_sample: int) -> dict:
    cfg.data_dir.mkdir(parents=True, exist_ok=True)
    store = Store(cfg.data_dir / "world.db")
    store.load()
    if store.event_count() == 0:
        seed_town(store, cfg.town.name_en, cfg.town.name_zh, cfg.town.start_date)
    w = store.world
    seed = cfg.town.seed
    pop = (cfg.town.population_min, cfg.town.population_max)
    llm = None
    if catch_up_sample:
        from .llm.client import LLMClient

        llm = LLMClient(cfg.llm, store)
    director = Director(store, seed, llm=None, rating=cfg.town.content_rating)
    writer = SceneWriter(store, llm, MemoryIndex(store, HashEmbedder()), cfg.show.dialogue_language)
    rng = random.Random(seed)
    t0 = time.time()
    start_year = w.time.year
    yearly = []
    tropes: Counter[str] = Counter()
    prompt_chars: list[int] = []
    for y in range(years):
        for month in range(12):
            # one "session" a month: storylines advance a beat or two off-camera
            await director.ensure_storylines()
            for s in director.active():
                if rng.random() < 0.6:
                    if s.beat_index >= len(BEATS) - 1:
                        store.emit("storyline_closed", {"storyline": s.id, "note": "resolved off-camera"},
                                   source="director")
                        tropes[s.trope] += 1
                    else:
                        store.emit("storyline_beat", {"storyline": s.id, "beat_index": s.beat_index + 1},
                                   source="director")
            if month % 4 == 0:
                brief = await director.next_scene()
                prompt_chars.append(len(json.dumps(writer.variables(brief), ensure_ascii=False)))
                store.emit("on_screen", {"cast": brief.cast, "location": brief.location}, source="director")
            if store.kv_get("newcomer_wanted") or len(w.alive()) < pop[0]:
                await create_newcomer(store, None, seed)
            advance_time(store, seed, 24 * 30.4, pop)
        if catch_up_sample and llm is not None:
            from .sim.catchup import catch_up

            for c in rng.sample(w.alive(), k=min(catch_up_sample, len(w.alive()))):
                await catch_up(store, llm, writer.memory, c.id)
        store.snapshot(f"soak year {y + 1}")
        alive = w.alive()
        yearly.append({"year": start_year + y + 1, "population": len(alive),
                       "dead": sum(1 for c in w.characters.values() if c.status == "dead"),
                       "moved_away": sum(1 for c in w.characters.values() if c.status == "moved_away"),
                       "events": store.event_count(), "memories": len(w.memories),
                       "db_mb": round((cfg.data_dir / "world.db").stat().st_size / 2**20, 1)})
        print(f"year {yearly[-1]['year']}: pop {yearly[-1]['population']:>2}  dead {yearly[-1]['dead']:>2}  "
              f"left {yearly[-1]['moved_away']:>2}  events {yearly[-1]['events']:>7}  "
              f"db {yearly[-1]['db_mb']} MB  ({time.time() - t0:.0f}s)", flush=True)
    store.commit()
    rebuilt_ok = store.rebuild().to_dict() == w.to_dict()
    lore = sorted(w.lore.values(), key=lambda e: e.sim_time)
    sample = [f"{e.sim_time[:10]} {e.text}" for e in random.Random(1).sample(lore, k=min(25, len(lore)))]
    report = {
        "years": years, "seconds": round(time.time() - t0),
        "population_min_max": [min(r["population"] for r in yearly), max(r["population"] for r in yearly)],
        "final": yearly[-1], "characters_ever": len(w.characters),
        "generations": max((len(c.parents) and 1) for c in w.characters.values()),
        "storylines_closed": sum(tropes.values()), "distinct_tropes": len(tropes),
        "top_tropes": tropes.most_common(8),
        "prompt_chars_max": max(prompt_chars) if prompt_chars else 0,
        "prompt_chars_avg": round(sum(prompt_chars) / len(prompt_chars)) if prompt_chars else 0,
        "approx_prompt_tokens_max": round((max(prompt_chars) if prompt_chars else 0) / 3.2),
        "rebuild_matches": rebuilt_ok,
        "lore_sample": sorted(sample),
    }
    print(json.dumps({k: v for k, v in report.items() if k != "lore_sample"}, ensure_ascii=False, indent=1))
    print("\nLORE SAMPLE (read for contradictions):")
    for line in report["lore_sample"]:
        print("  " + line)
    (cfg.data_dir / "soak-report.json").write_text(json.dumps({"report": report, "yearly": yearly},
                                                              ensure_ascii=False, indent=1), encoding="utf-8")
    if llm is not None:
        await llm.aclose()
    store.close()
    return report
