"""JSON payloads for the cast page, family tree, Town Chronicle and Director's notes."""

from __future__ import annotations

from collections import defaultdict

from .archive.store import Store
from .sim.world import World


def cast_payload(w: World) -> dict:
    now = w.time
    people = []
    for c in sorted(w.characters.values(), key=lambda c: (c.status != "alive", -c.screen_count, c.id)):
        people.append({
            "id": c.id, "name_en": c.name_en, "name_zh": c.name_zh, "age": c.age(now), "gender": c.gender,
            "archetype": c.archetype, "job": c.job, "status": c.status, "appearance": c.appearance,
            "parents": c.parents, "spouse": c.spouse, "partner": c.partner, "home": c.home,
            "location": c.location, "activity": c.activity, "mood": c.mood, "screen_count": c.screen_count,
            "life_summary": c.life_summary, "birth_date": c.birth_date,
        })
    edges = []
    for (a, b), r in sorted(w.relationships.items()):
        if a in w.characters and b in w.characters:
            strength = max(abs(r.affection), abs(r.rivalry), abs(r.attraction))
            if strength >= 25 or r.family_relation:
                edges.append({"from": a, "to": b, "affection": r.affection, "trust": r.trust,
                              "attraction": r.attraction, "rivalry": r.rivalry,
                              "family": r.family_relation})
    return {"now": w.now, "town": w.town, "people": people, "edges": edges}


def chronicle_payload(store: Store) -> dict:
    w = store.world
    by_year: dict[str, list] = defaultdict(list)
    for e in sorted(w.lore.values(), key=lambda e: (e.sim_time, e.id)):
        by_year[e.sim_time[:4]].append({"date": e.sim_time[:10], "kind": e.kind, "text": e.text,
                                        "characters": e.characters, "importance": e.importance})
    per_char: dict[str, list] = defaultdict(list)
    for e in w.lore.values():
        for c in e.characters:
            per_char[c].append({"date": e.sim_time[:10], "text": e.text})
    for v in per_char.values():
        v.sort(key=lambda x: x["date"])
    return {"years": dict(sorted(by_year.items())), "characters": per_char,
            "events": store.event_count()}


def storylines_payload(w: World) -> dict:
    out = []
    for s in sorted(w.storylines.values(), key=lambda s: (s.status != "active", s.slot, s.opened_at)):
        out.append({"id": s.id, "title": s.title, "trope": s.trope, "slot": s.slot, "status": s.status,
                    "beat": s.beat, "beat_index": s.beat_index, "cast": s.cast, "stakes": s.stakes,
                    "scenes": s.scene_count, "notes": s.notes[-3:], "opened_at": s.opened_at,
                    "closed_at": s.closed_at})
    threads = [{"id": t.id, "text": t.text, "opened_at": t.opened_at, "characters": t.characters}
               for t in w.threads.values() if t.status == "open"]
    return {"storylines": out, "open_threads": threads}
