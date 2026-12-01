"""Event sourcing, rules engine and lifecycle."""

from __future__ import annotations

from engine.sim.lifecycle import annual_mortality
from engine.sim.rules import advance_time, where_now
from engine.sim.world import World

POP = (12, 30)


def test_seed_town(store):
    w = store.world
    assert len(w.alive()) == 12
    assert w.characters["mei"].spouse == "tom"
    assert "mei" in w.secrets["s1"].known_by and "tom" not in w.secrets["s1"].known_by
    assert any(f.predicate == "married_to" for f in w.active_facts("mei"))
    assert w.get_rel("ahma", "mei").family_relation == "grandmother"


def test_rebuild_equals_live_after_simulation(store):
    advance_time(store, 7, 24 * 60, POP)
    live = store.world.to_dict()
    assert store.rebuild(use_snapshot=False).to_dict() == live
    assert store.rebuild(use_snapshot=True).to_dict() == live


def test_snapshot_roundtrip(store):
    advance_time(store, 7, 24 * 10, POP)
    store.snapshot("t")
    w2 = World.from_dict(store.world.to_dict())
    assert w2.to_dict() == store.world.to_dict()


def test_simulation_is_deterministic(tmp_path):
    from engine.archive.store import Store
    from engine.sim.seed import seed_town

    outs = []
    for i in range(2):
        s = Store(tmp_path / f"w{i}.db")
        seed_town(s)
        advance_time(s, 42, 24 * 30, POP)
        d = s.world.to_dict()
        outs.append(d)
        s.close()
    assert outs[0] == outs[1]


def test_time_and_pressure_advance(store):
    w = store.world
    p0 = w.secrets["s1"].reveal_pressure
    advance_time(store, 7, 24 * 20, POP)
    assert w.now.startswith("2031-03-21")
    assert w.secrets["s1"].reveal_pressure > p0
    assert set(w.characters["mei"].pressure) == {"secret", "agenda", "conflict", "absent_days"}


def test_relationships_change_off_screen(store):
    before = {k: (r.affection, r.trust) for k, r in store.world.relationships.items()}
    advance_time(store, 7, 24 * 30, POP)
    after = {k: (r.affection, r.trust) for k, r in store.world.relationships.items()}
    assert sum(1 for k in before if after.get(k) != before[k]) >= 3


def test_where_now_uses_schedule(store):
    w = store.world
    store.emit("clock_advanced", {"to": "2031-03-03T10:00"})  # Monday morning
    where = where_now(w, 1)
    assert where["tom"][0] == "clinic"
    assert where["leo"][0] == "school"
    store.emit("clock_advanced", {"to": "2031-03-04T02:00"})
    assert where_now(w, 1)["tom"] == ("mei_tom_home", "asleep")


def test_mortality_rises_with_age_and_poor_health():
    assert annual_mortality(80, 80) > annual_mortality(40, 80)
    assert annual_mortality(70, 20) > annual_mortality(70, 90)


def test_birth_creates_child_with_parents(store):
    w = store.world
    store.emit("pregnancy", {"character": "mei", "with": "tom", "due": "2031-03-02T00:00"})
    advance_time(store, 3, 48, POP)
    kids = [c for c in w.characters.values() if "mei" in c.parents and c.id != "leo"]
    assert len(kids) == 1
    kid = kids[0]
    assert set(kid.parents) == {"mei", "tom"}
    assert w.characters["mei"].pregnancy is None
    assert any(e.kind == "birth" for e in w.lore.values())
    assert store.rebuild(use_snapshot=False).to_dict() == w.to_dict()


def test_death_ends_marriage_and_writes_lore(store):
    w = store.world
    store.emit("died", {"character": "tom"})
    assert w.characters["tom"].status == "dead"
    assert w.characters["mei"].spouse is None
    assert any(f.predicate == "widowed_by" and f.subject == "mei" for f in w.facts.values())


def test_unknown_event_rejected():
    import pytest

    with pytest.raises(ValueError):
        World().apply({"type": "nope", "payload": {}, "sim_time": "2031-01-01T00:00"})
