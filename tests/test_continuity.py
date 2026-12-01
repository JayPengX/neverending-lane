"""Continuity validator and state-change application."""

from __future__ import annotations

import copy

from mock_llm import responder

from engine.continuity.context import facts_for, secrets_text
from engine.continuity.validator import validate_scene
from engine.director.director import SceneBrief
from engine.writer.schema import SceneDraft
from engine.writer.writer import apply_scene


def draft_for(cast, language="en", **over):
    d = responder("scene_writer", {"cast_ids": ", ".join(cast), "director_note": "",
                                   "language_name": "English" if language == "en" else "Traditional Chinese"},
                  SceneDraft)
    d.update(over)
    return SceneDraft.model_validate(copy.deepcopy(d))


def brief(cast, location="cafe"):
    return SceneBrief(storyline_id="", slot="A", trope="affair", storyline_title="t", beat="setup",
                      beat_goal="", cast=cast, location=location, tone="", director_note="")


def test_valid_scene_passes(store):
    res = validate_scene(store.world, draft_for(["mei", "tom"]), ["mei", "tom"], "cafe", "en")
    assert res.ok, res.errors


def test_dead_character_cannot_appear(store):
    store.emit("died", {"character": "tom"})
    res = validate_scene(store.world, draft_for(["mei", "tom"]), ["mei", "tom"], "cafe", "en")
    assert any("dead" in e for e in res.errors)


def test_one_resident_may_walk_in(store):
    d = draft_for(["mei", "tom"])
    d.shots[1].speaker = "victor"
    cast = ["mei", "tom"]
    res = validate_scene(store.world, d, cast, "cafe", "en")
    assert res.ok, res.errors
    assert "victor" in cast


def test_unknown_or_many_extra_speakers_rejected(store):
    d = draft_for(["mei", "tom"])
    d.shots[1].speaker = "victor"
    d.shots[3].speaker = "daisy"
    res = validate_scene(store.world, d, ["mei", "tom"], "cafe", "en")
    assert any("not in the cast" in e for e in res.errors)
    d2 = draft_for(["mei", "tom"])
    d2.shots[1].speaker = "nobody"
    res2 = validate_scene(store.world, d2, ["mei", "tom"], "cafe", "en")
    assert any("not in the cast" in e for e in res2.errors)


def test_cannot_reveal_unknown_secret(store):
    d = draft_for(["tom", "ray"])
    d.state_changes.append(d.state_changes[0].model_copy(update={
        "type": "secret_revealed", "character": "tom", "secret_id": "s1", "to": ["ray"]}))
    res = validate_scene(store.world, d, ["tom", "ray"], "harbor", "en")
    assert any("don't know" in e for e in res.errors)


def test_minor_romance_blocked(store):
    d = draft_for(["leo", "daisy"])
    d.state_changes.append(d.state_changes[0].model_copy(update={
        "type": "started_dating", "character": "daisy", "target": "leo"}))
    res = validate_scene(store.world, d, ["leo", "daisy"], "park", "en")
    assert any("minor" in e for e in res.errors)


def test_wrong_language_rejected(store):
    res = validate_scene(store.world, draft_for(["mei", "tom"], "en"), ["mei", "tom"], "cafe", "zh-TW")
    assert any("not in" in e for e in res.errors)


def test_simplified_repaired_and_quotes_extracted(store):
    d = draft_for(["mei", "tom"], "zh-TW")
    d.shots[1].text = "这是我们的问题。"
    d.shots[2].text = "湯姆嘆了口氣：「我知道了。」"
    res = validate_scene(store.world, d, ["mei", "tom"], "cafe", "zh-TW")
    assert res.ok, res.errors
    assert d.shots[1].text == "這是我們的問題。"
    assert d.shots[2].text == "我知道了。"


def test_script_prefix_and_duplicates_repaired(store):
    d = draft_for(["mei", "tom"], "zh-TW")
    d.shots[1].text = "林美：我們得談談。"
    d.shots[3].text = d.shots[5].text = "你到底在隱瞞什麼？"
    n = len(d.shots)
    res = validate_scene(store.world, d, ["mei", "tom"], "cafe", "zh-TW")
    assert res.ok, res.errors
    assert d.shots[1].text == "我們得談談。"
    assert len(d.shots) == n - 1


def test_third_person_line_rejected(store):
    d = draft_for(["mei", "tom"], "zh-TW")
    d.shots[1].text = "林美蹲下身，輕輕撫摸沙灘上的足跡。"
    res = validate_scene(store.world, d, ["mei", "tom"], "beach", "zh-TW")
    assert any("third person" in e for e in res.errors)


def test_apply_scene_writes_events_and_memories(store):
    w = store.world
    t0 = w.get_rel("mei", "tom").trust
    n_mem = len(w.memories)
    d = draft_for(["mei", "tom"])
    apply_scene(store, brief(["mei", "tom"]), d, "x1")
    assert w.get_rel("mei", "tom").trust == t0 - 10
    assert len(w.memories) >= n_mem + 2
    assert w.characters["mei"].screen_count == 1
    assert any(t.text.startswith("What is mei hiding") for t in w.threads.values())
    assert store.rebuild(use_snapshot=False).to_dict() == w.to_dict()


def test_reveal_updates_knowledge_and_lore(store):
    w = store.world
    d = draft_for(["mei", "tom"])
    d.state_changes.append(d.state_changes[0].model_copy(update={
        "type": "secret_revealed", "character": "mei", "secret_id": "s1", "to": ["tom"]}))
    apply_scene(store, brief(["mei", "tom"]), d, "x2")
    assert "tom" in w.secrets["s1"].known_by
    assert any(e.kind == "reveal" for e in w.lore.values())


def test_affair_not_dating_when_married(store):
    w = store.world
    d = draft_for(["mei", "ray"])
    d.state_changes = [d.state_changes[0].model_copy(update={"type": "started_dating", "character": "mei",
                                                             "target": "ray"})]
    apply_scene(store, brief(["mei", "ray"]), d, "x3")
    assert w.characters["mei"].spouse == "tom" and w.characters["mei"].partner is None
    assert any(f.predicate == "having_an_affair_with" for f in w.facts.values())


def test_context_hides_secret_facts_and_lists_knowers(store):
    facts = facts_for(store.world, ["tom", "leo"])
    assert "biological" not in facts
    st = secrets_text(store.world, ["tom", "mei"])
    assert "does NOT know: tom" in st
