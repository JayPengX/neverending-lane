"""End to end with a mocked LLM and silent TTS: Director -> Writer -> apply -> package,
the show runtime's start/produce/stop, and the HTTP endpoints the hub uses."""

from __future__ import annotations

import asyncio

import httpx
from mock_llm import mock_llm

from engine.agents.memory import HashEmbedder, MemoryIndex
from engine.config import ShowConfig
from engine.director.director import Director
from engine.production.tts import SilentTTS
from engine.show import Show
from engine.sim.rules import advance_time
from engine.writer.writer import SceneWriter, apply_scene


async def test_director_writer_pipeline(store):
    llm = mock_llm(store)
    d = Director(store, 1, llm=llm)
    mem = MemoryIndex(store, HashEmbedder())
    writer = SceneWriter(store, llm, mem, "en")
    slots_seen = set()
    for i in range(12):
        brief = await d.next_scene(cliffhanger=(i == 11))
        advance_time(store, 1, brief.hours_later, (12, 30))
        draft = await writer.write(brief)
        apply_scene(store, brief, draft, f"t{i}")
        d.after_scene(brief, draft.summary)
        store.commit()
        slots_seen.add(brief.slot)
    w = store.world
    assert slots_seen == {"A", "B", "C"}
    assert {s.slot for s in w.storylines.values() if s.status == "active"} >= {"A", "B"}
    assert any(s.beat_index > 0 or s.status == "closed" for s in w.storylines.values())
    assert brief.cliffhanger
    assert store.rebuild(use_snapshot=False).to_dict() == w.to_dict()


async def test_storyline_runs_to_reveal_and_closes(store):
    llm = mock_llm(store)
    d = Director(store, 3, llm=llm)
    mem = MemoryIndex(store, HashEmbedder())
    writer = SceneWriter(store, llm, mem, "en", continuity_check=False)
    for i in range(40):
        brief = await d.next_scene()
        draft = await writer.write(brief)
        apply_scene(store, brief, draft, f"r{i}")
        d.after_scene(brief, draft.summary)
    w = store.world
    assert any(s.status == "closed" for s in w.storylines.values())
    assert any(e.kind == "storyline" for e in w.lore.values())


def make_show(tmp_path, **show) -> Show:
    cfg = ShowConfig.model_validate({"show": {"buffer_min_scenes": 2, "buffer_min_seconds": 30,
                                              "episode_target_minutes": 1.5, "dialogue_language": "en",
                                              "subtitles": "zh-TW", **show}})
    cfg.storage.data_dir = str(tmp_path / "data")
    cfg.path = tmp_path / "config.yaml"
    return Show(cfg, llm=mock_llm(), tts=SilentTTS(), embedder=HashEmbedder())


async def test_show_start_produce_stop(tmp_path):
    show = make_show(tmp_path)
    show.llm.store = show.store
    q = show.subscribe()
    await show.start()
    for _ in range(100):
        if len(show.buffer) >= 2 or show.now_playing:
            break
        await asyncio.sleep(0.05)
    assert show.state in ("warming", "playing")
    for _ in range(100):  # a real scene after the recap must get produced too
        if any(s.get("kind") == "scene" for s in show.buffer._q) or show.seq >= 2:
            break
        await asyncio.sleep(0.05)
    assert show.metrics["last_error"] is None, show.metrics["last_error"]
    msgs = []
    while not q.empty():
        msgs.append(q.get_nowait())
    assert any(m["type"] in ("scene", "broll", "status") for m in msgs)
    # subtitles were produced in the other language
    produced = [s for s in show.buffer._q if s.get("kind") == "scene"]
    if produced:
        shot = next(s for s in produced[0]["shots"] if s["type"] == "line")
        assert "zh-TW" in shot["text"] and "en" in shot["text"]
    await show.stop()
    assert show.state == "idle"
    rows = show.store.db.execute("SELECT status, COUNT(*) FROM scenes GROUP BY status").fetchall()
    statuses = {r[0] for r in rows}
    assert statuses <= {"aired", "unaired", "buffered"}
    eps = show.episodes()
    if eps:
        assert eps[0]["number"] == 1
    else:  # stopped before a story scene aired: the episode number is not used up
        assert show.next_episode_number() == 1
    show.store.close()


async def test_hub_endpoints(tmp_path):
    from engine.server import create_app

    show = make_show(tmp_path)
    exited = []
    app = create_app(show.cfg, show=show, on_exit=lambda: exited.append(True))
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://x") as c:
            assert (await c.get("/health")).json()["ok"] is True
            st = (await c.get("/api/status")).json()
            assert st["state"] == "idle" and st["population"] == 12
            cast = (await c.get("/api/cast")).json()
            assert len(cast["people"]) == 12 and cast["edges"]
            assert (await c.get("/api/chronicle")).json()["years"]
            art = (await c.get("/api/art")).json()
            assert set(art) >= {"portraits", "portrait_urls", "backgrounds", "title", "map", "map_pins", "version"}
            if art["title"]:
                r = await c.get("/art/title.webp")
                assert r.status_code == 200 and r.headers["content-type"] == "image/webp"
            assert (await c.get("/art/..%2F..%2Fpyproject.toml")).status_code == 404  # no path traversal
            assert (await c.get("/art/art.yaml")).status_code == 404  # only images/json are served
            town = (await c.get("/api/town")).json()
            assert len(town["locations"]) >= 20
            r = await c.post("/api/shutdown")
            assert r.json() == {"ok": True, "saved": True}
            await asyncio.sleep(0.5)
            assert exited
