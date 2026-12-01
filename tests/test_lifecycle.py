"""Newcomers, forgetting trivia, snapshots and branching."""

from __future__ import annotations

from engine.archive.store import Store
from engine.director.newcomers import create_newcomer
from engine.sim.rules import advance_time, forget_trivia
from engine.sim.world import parse_time


async def test_procedural_newcomer_hooks_into_town(store):
    w = store.world
    n = len(w.alive())
    cid = await create_newcomer(store, None, seed=5)
    assert len(w.alive()) == n + 1
    c = w.characters[cid]
    assert c.agendas and c.voice["en"]
    hooks = [b for (a, b) in w.relationships if a == cid]
    assert hooks, "newcomer must be tied to an existing resident"
    assert any(cid in s.about for s in w.secrets.values())
    assert any(e.kind == "arrival" for e in w.lore.values())
    assert store.rebuild(use_snapshot=False).to_dict() == w.to_dict()


async def test_llm_newcomer(store):
    from mock_llm import mock_llm

    cid = await create_newcomer(store, mock_llm(store), seed=5)
    assert store.world.characters[cid].name_en == "June Walsh"


def test_forget_trivia_keeps_important_memories(store):
    w = store.world
    advance_time(store, 7, 24 * 60, (12, 30))
    important = [m.id for m in w.memories.values() if m.importance >= 7]
    forget_trivia(store, parse_time("2033-01-01T00:00"))
    assert all(mid in w.memories for mid in important)
    assert all(m.importance > 4 or m.kind != "observation" for m in w.memories.values())
    assert store.rebuild(use_snapshot=False).to_dict() == w.to_dict()


def test_snapshots_are_thinned(store):
    for i in range(25):
        store.emit("note", {"i": i})
        store.snapshot(f"s{i}", keep_last=5, keep_every=10)
    n = store.db.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0]
    assert n <= 8
    assert store.rebuild().to_dict() == store.world.to_dict()


def test_branch_what_if(store, tmp_path):
    w = store.world
    before = w.last_event_id
    store.emit("secret_revealed", {"secret": "s1", "to": ["tom"], "public": False})
    assert "tom" in w.secrets["s1"].known_by
    path = store.branch(tmp_path / "what-if.db", upto_event=before)
    alt = Store(path)
    alt.load()
    assert "tom" not in alt.world.secrets["s1"].known_by
    alt.close()
