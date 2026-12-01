"""Reflection and memory compression (background maintenance, only when the
scene buffer is full)."""

from __future__ import annotations

import logging

from ..archive.store import Store
from ..sim.world import parse_time
from ..writer.schema import LifeSummary, Reflection

log = logging.getLogger("show.reflection")

REFLECT_AFTER_IMPORTANCE = 25  # sum of importance of new memories since the last reflection
ARCHIVE_AFTER_YEARS = 2


def reflection_due(store: Store, cid: str) -> bool:
    w = store.world
    mems = [m for m in w.memories.values() if m.owner == cid and not m.archived]
    last_ref = max((m.sim_time for m in mems if m.kind == "reflection"), default="")
    fresh = [m for m in mems if m.sim_time > last_ref and m.kind == "observation"]
    return sum(m.importance for m in fresh) >= REFLECT_AFTER_IMPORTANCE


async def reflect(store: Store, llm, cid: str) -> None:
    w = store.world
    c = w.characters[cid]
    mems = sorted((m for m in w.memories.values() if m.owner == cid and not m.archived),
                  key=lambda m: m.sim_time)[-12:]
    out = await llm.structured("reflection", {
        "name": c.name_en, "archetype": c.archetype,
        "agendas": "; ".join(a.text for a in c.agendas if not a.done) or "none",
        "memories": "\n".join(f"- ({m.sim_time[:10]}) {m.text}" for m in mems),
    }, Reflection, priority="background", purpose=f"reflection:{cid}", max_tokens=300)
    for text in out.insights[:3]:
        mid = w.next_id("m")
        store.emit("memory_added", {"memory": {"id": mid, "owner": cid, "sim_time": w.now, "text": text,
                                               "importance": out.importance, "participants": [],
                                               "kind": "reflection"}},
                   actors=[cid], source="director", origin="reflection")
    store.commit()


def compression_due(store: Store, cid: str) -> list:
    """Old raw memories that should be folded into the life summary."""
    w = store.world
    now = w.time
    old = [m for m in w.memories.values() if m.owner == cid and not m.archived
           and (now - parse_time(m.sim_time)).days > 365 * ARCHIVE_AFTER_YEARS]
    return sorted(old, key=lambda m: m.sim_time)


async def compress(store: Store, llm, cid: str) -> None:
    w = store.world
    c = w.characters[cid]
    old = compression_due(store, cid)
    if len(old) < 5:
        return
    batch = old[:40]
    try:
        out = await llm.structured("life_summary", {
            "name": c.name_en, "birth_date": c.birth_date, "life_summary": c.life_summary or "(none yet)",
            "period": f"{batch[0].sim_time[:7]} to {batch[-1].sim_time[:7]}",
            "memories": "\n".join(f"- ({m.sim_time[:10]}) {m.text}" for m in batch),
        }, LifeSummary, priority="background", purpose=f"life_summary:{cid}", max_tokens=400)
        text = out.text.strip()[:1200]
    except Exception as exc:
        log.warning("life summary for %s failed: %s", cid, exc)
        return
    store.emit("life_summary", {"character": cid, "text": text}, actors=[cid], source="director")
    store.emit("memories_archived", {"ids": [m.id for m in batch]}, actors=[cid], source="director")
    store.commit()
