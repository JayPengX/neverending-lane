"""Cheap off-screen rules: the sim clock, daily drift, secret pressure, the
Director's "pressure" numbers and where everyone is right now. No LLM calls.

Every random choice uses an RNG seeded from (town seed, day), so a run is
reproducible; and every change is an event, so the log rebuilds it exactly.
"""

from __future__ import annotations

import random
from datetime import datetime, timedelta

from ..archive.store import Store
from .lifecycle import daily_lifecycle
from .world import World, fmt_time, parse_time

JOB_INCOME = {"doctor": 900, "mayor": 700, "real-estate developer": 1500, "police officer": 450,
              "bakery owner": 350, "head baker": 300, "café owner": 300, "fishing boat captain": 220,
              "bartender": 180, "delivery driver": 150, "temple caretaker": 120}


def rng_for(seed: int, key: str) -> random.Random:
    return random.Random(f"{seed}:{key}")


def characters_in_storylines(w: World) -> set[str]:
    out: set[str] = set()
    for s in w.storylines.values():
        if s.status == "active":
            out.update(s.cast)
    return out


def daily_tick(store: Store, seed: int, day: datetime, pop_range: tuple[int, int]) -> None:
    """One sim day of rules. Emits a handful of batched events."""
    w = store.world
    rng = rng_for(seed, day.strftime("%Y-%m-%d"))
    changes: dict[str, dict[str, int]] = {}
    for c in sorted(w.alive(), key=lambda c: c.id):
        d: dict[str, int] = {}
        # mood drifts back toward a personality baseline, with noise
        baseline = (c.big5.get("E", 50) - c.big5.get("N", 50)) // 5
        drift = round((baseline - c.mood) * 0.08 + rng.gauss(0, 2))
        if drift:
            d["mood"] = drift
        # health: slow decline with age, small recovery when young
        age = c.age(day)
        hd = -1 if (age > 60 and rng.random() < (age - 55) / 120) else (1 if c.health < 85 and age < 50
                                                                        and rng.random() < 0.15 else 0)
        if hd:
            d["health"] = hd
        income = JOB_INCOME.get(c.job or "", 80 if age >= 18 else 0)
        spend = 60 + max(0, c.money) // 400
        if age >= 18:
            d["money"] = income - spend + round(rng.gauss(0, 30))
        if d:
            changes[c.id] = d
    if changes:
        store.emit("stats_batch", {"changes": changes}, source="rule")

    # secret reveal pressure rises with time, damage and how many people know
    values = {}
    for s in sorted(w.secrets.values(), key=lambda s: s.id):
        if s.revealed:
            continue
        alive_knowers = [k for k in s.known_by if k in w.characters and w.characters[k].active]
        rise = 0.12 + 0.04 * max(0, len(alive_knowers) - 1) + 0.02 * s.damage + rng.random() * 0.1
        values[s.id] = round(min(100.0, s.reveal_pressure + rise), 2)
    if values:
        store.emit("secret_pressure", {"values": values}, source="rule")

    daily_interactions(store, seed, day)
    daily_lifecycle(store, seed, day, pop_range)
    if day.day == 1:
        forget_trivia(store, day)


def forget_trivia(store: Store, day: datetime, max_importance: int = 4, after_days: int = 365) -> None:
    """Monthly: drop small everyday memories older than a year (they stay in the event log;
    anything important lives on in memories, the life summary and the Lore Bible)."""
    w = store.world
    cutoff = fmt_time(day - timedelta(days=after_days))
    ids = sorted(m.id for m in w.memories.values()
                 if m.importance <= max_importance and m.kind == "observation" and m.sim_time < cutoff)
    if ids:
        store.emit("memories_forgotten", {"ids": ids}, source="rule")


POSITIVE = ["shared a laugh with {b} at {loc}", "helped {b} with something at {loc}",
            "had a long talk with {b} at {loc}", "bumped into {b} at {loc} and chatted"]
NEGATIVE = ["argued with {b} at {loc}", "snapped at {b} at {loc}",
            "overheard {b} gossiping about them at {loc}", "had a cold exchange with {b} at {loc}"]


def daily_interactions(store: Store, seed: int, day: datetime, max_events: int = 3) -> None:
    """Free off-screen texture: people who share a workplace, a home or an evening spot
    sometimes interact. Small relationship nudges plus a remembered moment."""
    w = store.world
    rng = rng_for(seed, "meet:" + day.strftime("%Y-%m-%d"))
    evening = w.time.replace(hour=19, minute=0)
    by_place: dict[str, list[str]] = {}
    for c in sorted(w.alive(), key=lambda c: c.id):
        spots = {c.home}
        if c.workplace and day.weekday() < 5:
            spots.add(c.workplace)
        if rng.random() < 0.3:
            spots.add(rng.choice(["cafe", "bar", "park", "temple", "night_market", "harbor"]))
        for s in spots:
            if s in w.locations:
                by_place.setdefault(s, []).append(c.id)
    pairs = []
    for place, ids in sorted(by_place.items()):
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                pairs.append((place, a, b))
    rng.shuffle(pairs)
    done = 0
    for place, a, b in pairs:
        if done >= max_events or rng.random() > 0.12:
            continue
        if w.characters[a].age(evening) < 10 and w.characters[b].age(evening) < 10:
            continue
        ra, rb = w.get_rel(a, b), w.get_rel(b, a)  # read-only: state changes only via events
        rivalry = max(ra.rivalry if ra else 0, rb.rivalry if rb else 0)
        negative = rng.random() < 0.25 + rivalry / 200
        loc = w.locations[place].name_en
        tmpl = rng.choice(NEGATIVE if negative else POSITIVE)
        for x, y in ((a, b), (b, a)):
            delta = {"affection": -rng.randint(1, 4), "trust": -rng.randint(0, 2), "rivalry": rng.randint(1, 3)} \
                if negative else {"affection": rng.randint(1, 3), "trust": rng.randint(0, 2)}
            store.emit("relationship_changed", {"from": x, "to": y, **delta}, actors=[x, y], source="rule")
        text = f"{w.characters[a].name_en} " + tmpl.format(b=w.characters[b].name_en, loc=loc)
        for owner in (a, b):
            mid = w.next_id("m")
            store.emit("memory_added", {"memory": {"id": mid, "owner": owner, "sim_time": w.now, "text": text,
                                                   "importance": 3 if not negative else 4,
                                                   "participants": [b if owner == a else a]}},
                       actors=[a, b], source="rule")
        done += 1


def update_pressure(store: Store) -> None:
    """Recompute the Director's per-character pressure numbers from state."""
    w = store.world
    now = w.time
    values = {}
    for c in sorted(w.alive(), key=lambda c: c.id):
        secret = max((s.reveal_pressure * s.damage / 10 for s in w.secrets.values()
                      if not s.revealed and c.id in s.about), default=0.0)
        agenda = max((100 - a.progress for a in c.agendas if not a.done), default=0) / 100
        conflict = max((max(r.rivalry, -r.affection, -r.trust) for (a, _b), r in w.relationships.items()
                        if a == c.id and w.characters.get(_b) and w.characters[_b].active), default=0)
        absent = ((now - parse_time(c.last_on_screen_at)).days if c.last_on_screen_at else 30)
        values[c.id] = {"secret": round(secret, 1), "agenda": round(agenda, 2),
                        "conflict": max(0, conflict), "absent_days": absent}
    store.emit("pressure_updated", {"values": values}, source="rule")


def where_now(w: World, seed: int) -> dict[str, tuple[str, str]]:
    """Schedule-based location for everyone at the current sim time (for the map)."""
    now = w.time
    rng = rng_for(seed, "where:" + fmt_time(now))
    hour = now.hour
    weekend = now.weekday() >= 5
    out = {}
    leisure = [l for l in ("cafe", "bar", "park", "temple", "night_market", "beach", "harbor")
               if l in w.locations]
    for c in sorted(w.alive(), key=lambda c: c.id):
        age = c.age(now)
        if hour < 7 or hour >= 23:
            out[c.id] = (c.home, "asleep")
        elif 9 <= hour < 17 and not weekend and c.workplace and c.workplace in w.locations:
            out[c.id] = (c.workplace, "at school" if age < 18 else f"working as {c.job}")
        elif hour >= 18 and rng.random() < (0.5 if age >= 18 else 0.15):
            loc = rng.choice(leisure)
            if loc == "bar" and age < 18:
                loc = "park"
            out[c.id] = (loc, "out for the evening")
        else:
            out[c.id] = (c.home, "at home")
    return out


def advance_time(store: Store, seed: int, hours: float, pop_range: tuple[int, int],
                 source: str = "rule") -> None:
    """Move the clock forward, running a daily tick at each midnight crossed."""
    w = store.world
    start = w.time
    end = start + timedelta(hours=hours)
    day = datetime(start.year, start.month, start.day) + timedelta(days=1)
    while day <= end:
        store.emit("clock_advanced", {"to": fmt_time(day)}, source=source)
        daily_tick(store, seed, day, pop_range)
        store.commit()
        day += timedelta(days=1)
    store.emit("clock_advanced", {"to": fmt_time(end)}, source=source)
    update_pressure(store)
    store.emit("positions", {"where": {k: list(v) for k, v in where_now(store.world, seed).items()}},
               source=source)
    store.commit()
