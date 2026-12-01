"""Newcomers: when the population drops below the minimum (or the Director wants a
'mysterious stranger'), create a resident who hooks into existing storylines."""

from __future__ import annotations

import logging
import random
import re

from ..archive.store import Store
from ..sim.names import SURNAMES, full_name, pick_voice, random_look
from ..sim.world import advance
from ..writer.schema import NewcomerDraft

log = logging.getLogger("show.newcomers")

ARCHETYPES = ["schemer", "saint", "hothead", "golden child", "black sheep", "matriarch",
              "mysterious stranger", "gossip", "social climber", "wise fool"]
HOOKS = ["estranged sister", "estranged brother", "ex-fiancé", "old business partner", "long-lost cousin",
         "former best friend", "the person they owe money to", "childhood sweetheart"]
JOBS = [("journalist", "cafe"), ("nurse", "clinic"), ("teacher", "school"), ("chef", "night_market"),
        ("lawyer", "town_hall"), ("fisherman", "harbor"), ("hotel manager", "hotel"), ("artist", "beach")]
HOMES = ["guesthouse", "hotel"]


async def create_newcomer(store: Store, llm, seed: int, rating: str = "PG-13") -> str | None:
    w = store.world
    rng = random.Random(f"{seed}:newcomer:{w.now}:{len(w.characters)}")
    residents = sorted(w.alive(), key=lambda c: (-c.screen_count, c.id))
    if not residents:
        return None
    present = {c.archetype for c in residents}
    wanted = [a for a in ARCHETYPES if a not in present] or ARCHETYPES
    draft: NewcomerDraft | None = None
    if llm is not None:
        try:
            draft = await llm.structured("newcomer", {
                "town": w.town.get("name_en"), "rating": rating,
                "residents": "; ".join(f"{c.name_en} [{c.id}] ({c.archetype}, {c.age(w.time)})" for c in residents[:16]),
                "threads": "; ".join(t.text for t in w.threads.values() if t.status == "open")[:1200] or "none",
                "lore": "; ".join(e.text for e in sorted(w.lore.values(), key=lambda e: -e.importance)[:6]),
                "wanted": ", ".join(wanted[:4]),
            }, NewcomerDraft, priority="background", purpose="newcomer", max_tokens=600)
            if draft.hook_character not in w.characters or not w.characters[draft.hook_character].active:
                draft.hook_character = residents[0].id
        except Exception as exc:
            log.warning("newcomer via LLM failed (%s); using the procedural generator", exc)
            draft = None
    if draft is None:
        hook = rng.choice(residents[:8])
        gender = rng.choice(["female", "male"])
        surname = rng.choice(list(SURNAMES))
        en, zh = full_name(surname, gender, rng, {c.name_en for c in w.characters.values()})
        job, _place = rng.choice(JOBS)
        rel = rng.choice(HOOKS)
        draft = NewcomerDraft(
            name_en=en, name_zh=zh, gender=gender, age=rng.randint(24, 58), archetype=rng.choice(wanted),
            job=job, speech_style="guarded at first, then disarmingly frank", catchphrase="We'll see.",
            hook_character=hook.id, hook_relation=rel,
            agenda=f"settle an old score with {hook.name_en}",
            secret=f"{en} is {hook.name_en}'s {rel} and came back for a reason nobody suspects.",
            backstory=f"Left town years ago after a falling-out with {hook.name_en}.")
    return _arrive(store, draft, rng)


def _arrive(store: Store, d: NewcomerDraft, rng: random.Random) -> str:
    w = store.world
    cid = w.next_id("c")
    year = w.time.year - d.age
    taken = {c.voice.get("en") for c in w.alive()}
    job_place = next((p for j, p in JOBS if j in d.job.lower()), rng.choice(["cafe", "hotel", "harbor"]))
    char = dict(
        id=cid, name_en=d.name_en.strip()[:40], name_zh=d.name_zh.strip()[:12],
        birth_date=f"{year}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}", gender=d.gender,
        archetype=d.archetype[:30], big5={k: rng.randint(20, 85) for k in "OCEAN"},
        speech_style=d.speech_style[:120], catchphrases=[d.catchphrase[:80]],
        appearance=random_look(d.gender, rng), voice=pick_voice(d.gender, rng, taken),
        home=rng.choice(HOMES), job=d.job[:40], workplace=job_place, mood=0, health=85,
        money=rng.randint(2000, 60000), reputation=0,
        agendas=[{"id": "a1", "text": d.agenda[:160]}],
        life_summary=d.backstory[:400],
    )
    hook = d.hook_character
    store.emit("character_created", {"character": char}, actors=[cid, hook], source="lifecycle")
    rel = re.sub(r"[^a-z' -]", "", d.hook_relation.lower())[:40]
    family = rel if any(k in rel for k in ("sister", "brother", "cousin", "mother", "father", "aunt", "uncle")) else None
    for a, b in ((cid, hook), (hook, cid)):
        store.emit("relationship_set", {"from": a, "to": b, "affection": rng.randint(-30, 40), "trust": rng.randint(-40, 20),
                                        "rivalry": rng.randint(10, 60), "family_relation": family,
                                        "note": f"{d.name_en} is {w.characters[hook].name_en}'s {rel}" if a == cid else
                                        f"{d.name_en} is back"}, actors=[a, b], source="lifecycle")
    sid = w.next_id("s")
    store.emit("secret_created", {"secret": {"id": sid, "about": [cid, hook], "text": d.secret[:300],
                                             "known_by": [cid], "damage": 7, "reveal_pressure": 25}},
               actors=[cid], source="lifecycle")
    lid = w.next_id("l")
    store.emit("lore_added", {"entry": {"id": lid, "sim_time": w.now, "kind": "arrival",
                                        "text": f"{d.name_en} ({d.job}) arrived in town. {d.backstory[:200]}",
                                        "characters": [cid, hook], "importance": 7}}, actors=[cid, hook],
               source="lifecycle")
    tid = w.next_id("t")
    store.emit("thread_opened", {"thread": {"id": tid, "text": f"Why has {d.name_en} really come to town?",
                                            "characters": [cid, hook], "opened_at": w.now}},
               actors=[cid, hook], source="lifecycle")
    mid = w.next_id("m")
    store.emit("memory_added", {"memory": {"id": mid, "owner": cid, "sim_time": advance(w.now, minutes=-30),
                                           "text": f"I'm back. {d.agenda}.", "importance": 8,
                                           "participants": [hook]}}, actors=[cid], source="lifecycle")
    store.kv_set("newcomer_wanted", False)
    store.commit()
    return cid
