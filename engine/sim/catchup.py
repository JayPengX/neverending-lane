"""Lazy catch-up ("what have you been up to?").

Off-screen characters are not simulated. When the Director picks someone for a
scene, one LLM call works out what plausibly happened to them since
``last_resolved_at``; the result is validated and written to the log as canon.
Characters who never come back on camera never cost an LLM call.
"""

from __future__ import annotations

import logging

from ..archive.store import Store
from ..continuity.context import facts_for, lore_text, relationships_text, secrets_text
from ..sim.world import parse_time
from ..writer.schema import CatchUp

log = logging.getLogger("show.catchup")

MIN_GAP_HOURS = 20


def needs_catch_up(store: Store, cid: str) -> bool:
    c = store.world.characters.get(cid)
    if c is None or not c.active:
        return False
    if not c.last_resolved_at:
        return True
    gap = (store.world.time - parse_time(c.last_resolved_at)).total_seconds() / 3600
    return gap >= MIN_GAP_HOURS


def _gap_text(hours: float) -> str:
    if hours < 48:
        return f"{int(hours)} hours"
    days = hours / 24
    return f"{int(days)} days" if days < 60 else f"{days / 30:.0f} months"


async def catch_up(store: Store, llm, memory, cid: str, priority: str = "background",
                   stop_event=None) -> CatchUp | None:
    w = store.world
    c = w.characters[cid]
    last = c.last_resolved_at or w.now
    hours = (w.time - parse_time(last)).total_seconds() / 3600
    mems = memory.retrieve(w, cid, f"{c.name_en} recent life agendas", k=6) if memory else []
    news = [e for e in w.lore.values() if e.sim_time >= last]
    news.sort(key=lambda e: e.sim_time)
    related = sorted({b for (a, b) in w.relationships if a == cid and b in w.characters
                      and w.characters[b].active})[:8]
    try:
        out = await llm.structured("catch_up", {
            "town": w.town.get("name_en"), "name": c.name_en, "id": cid, "age": c.age(w.time),
            "archetype": c.archetype, "job": c.job or "no job",
            "personality": f"Big Five {c.big5}; {c.speech_style}",
            "agendas": "; ".join(f"[{a.id}] {a.text} ({a.progress}%)" for a in c.agendas if not a.done) or "none",
            "mood": c.mood, "money": c.money, "reputation": c.reputation, "health": c.health,
            "life_summary": c.life_summary or "(see memories)",
            "relationships": relationships_text(w, [cid, *related]).replace("\n- ", "\n- ")[:2500],
            "secrets": secrets_text(w, [cid], viewer=cid),
            "facts": facts_for(w, [cid]),
            "memories": "\n".join(f"- {m.text}" for m in mems) or "- (none)",
            "town_news": "\n".join(f"- {e.text}" for e in news[-6:]) or lore_text(w, [cid], 3),
            "last_seen": last[:16], "now": w.now, "gap": _gap_text(hours),
            "locations": ", ".join(sorted(w.locations)),
        }, CatchUp, priority=priority, purpose=f"catch_up:{cid}", max_tokens=700, stop_event=stop_event)
    except Exception as exc:
        log.warning("catch-up for %s failed (%s); resolving with rules only", cid, exc)
        store.emit("character_resolved", {"character": cid}, actors=[cid], source="catch_up")
        return None
    apply_catch_up(store, cid, out)
    return out


def apply_catch_up(store: Store, cid: str, out: CatchUp) -> None:
    w = store.world
    origin = f"catch_up:{cid}"
    emit = store.emit
    loc = out.location if out.location in w.locations else w.characters[cid].home
    emit("moved", {"character": cid, "location": loc, "activity": out.current_activity[:80]},
         actors=[cid], source="catch_up", origin=origin)
    if out.mood_delta:
        emit("stats_changed", {"character": cid, "deltas": {"mood": max(-20, min(20, out.mood_delta))}},
             actors=[cid], source="catch_up", origin=origin)
    agendas = {a.id for a in w.characters[cid].agendas}
    for ev in out.events[:4]:
        tgt = ev.target if ev.target in w.characters and w.characters[ev.target].active else ""
        if ev.kind == "relationship" and tgt and tgt != cid:
            d = max(-15, min(15, ev.delta))
            emit("relationship_changed", {"from": cid, "to": tgt, "affection": d, "trust": d // 2,
                                          "note": ev.text[:160]}, actors=[cid, tgt], source="catch_up",
                 origin=origin)
        elif ev.kind == "mood" and ev.delta:
            emit("stats_changed", {"character": cid, "deltas": {"mood": max(-15, min(15, ev.delta))}},
                 actors=[cid], source="catch_up", origin=origin)
        elif ev.kind == "money" and ev.delta:
            emit("stats_changed", {"character": cid, "deltas": {"money": max(-50000, min(50000, ev.delta))}},
                 actors=[cid], source="catch_up", origin=origin)
        elif ev.kind == "agenda_progress" and ev.agenda_id in agendas:
            emit("agenda_progress", {"character": cid, "agenda": ev.agenda_id,
                                     "delta": max(0, min(20, ev.delta))}, actors=[cid], source="catch_up",
                 origin=origin)
        elif ev.kind == "job" and ev.job and ev.job != w.characters[cid].job:
            emit("job_changed", {"character": cid, "job": ev.job[:40], "workplace": loc}, actors=[cid],
                 source="catch_up", origin=origin)
        elif ev.kind == "secret_learned" and ev.secret_id in w.secrets:
            s = w.secrets[ev.secret_id]
            if s.damage <= 6 and cid not in s.known_by:  # big secrets only come out on screen
                emit("secret_learned", {"secret": s.id, "who": [cid]}, actors=[cid], source="catch_up",
                     origin=origin)
        if ev.text:
            mid = w.next_id("m")
            emit("memory_added", {"memory": {"id": mid, "owner": cid, "sim_time": w.now, "text": ev.text,
                                             "importance": ev.importance,
                                             "participants": [tgt] if tgt else []}},
                 actors=[cid], source="catch_up", origin=origin)
    mid = w.next_id("m")
    emit("memory_added", {"memory": {"id": mid, "owner": cid, "sim_time": w.now, "text": out.summary,
                                     "importance": 4, "participants": [], "kind": "summary"}},
         actors=[cid], source="catch_up", origin=origin)
    emit("character_resolved", {"character": cid}, actors=[cid], source="catch_up", origin=origin)
