"""Lifecycle engine (rules + dice): aging, illness, death, dating, marriage,
divorce, pregnancy and birth, jobs, people moving out and newcomers arriving.

Big life events also write Lore Bible entries and open threads so the Director
can dramatize their fallout (funerals, wills, weddings, a baby on the way).
Probabilities are per sim day and deliberately small.
"""

from __future__ import annotations

import math
import random
from datetime import datetime, timedelta

from ..archive.store import Store
from .names import pick_voice, random_look
from .world import Character, World, fmt_time

ADULT = 18
VOICE_RECAST_AGES = (13, 18)


def _rng(seed: int, day: datetime, key: str) -> random.Random:
    return random.Random(f"{seed}:{day:%Y-%m-%d}:{key}")


def _protected(w: World) -> set[str]:
    """Leads of the A-plot get plot armor from random death (the Director decides)."""
    return {c for s in w.storylines.values() if s.status == "active" and s.slot == "A" for c in s.cast}


def annual_mortality(age: int, health: int) -> float:
    base = 0.0004 * math.exp(0.088 * max(0, age - 30))
    return min(0.5, base * (1 + max(0, 60 - health) / 30))


def _lore(store: Store, kind: str, text: str, chars: list[str], importance: int) -> None:
    w = store.world
    lid = w.next_id("l")
    store.emit("lore_added", {"entry": {"id": lid, "sim_time": w.now, "kind": kind, "text": text,
                                        "characters": chars, "importance": importance}},
               actors=chars, source="lifecycle")


def _thread(store: Store, text: str, chars: list[str]) -> None:
    w = store.world
    tid = w.next_id("t")
    store.emit("thread_opened", {"thread": {"id": tid, "text": text, "characters": chars,
                                            "opened_at": w.now}}, actors=chars, source="lifecycle")


def _family(w: World, a: str, b: str) -> bool:
    ra, rb = w.get_rel(a, b), w.get_rel(b, a)
    rel = (ra and ra.family_relation) or (rb and rb.family_relation)
    return bool(rel and rel not in ("ex-spouse", "spouse"))


def daily_lifecycle(store: Store, seed: int, day: datetime, pop_range: tuple[int, int]) -> None:
    w = store.world
    protected = _protected(w)
    people = sorted(w.alive(), key=lambda c: c.id)

    for c in people:
        rng = _rng(seed, day, c.id)
        age = c.age(day)
        # birthdays that cross voice thresholds: recast the voice (very soap-opera)
        if c.birth_date[5:10] == day.strftime("%m-%d") and age in VOICE_RECAST_AGES:
            taken = {x.voice.get("en") for x in w.alive() if x.id != c.id}
            store.emit("voice_changed", {"character": c.id, "voice": pick_voice(c.gender, rng, taken)},
                       actors=[c.id], source="lifecycle")
            if age == ADULT:
                _lore(store, "milestone", f"{c.name_en} turned 18.", [c.id], 5)
        # illness
        if age > 45 and rng.random() < 0.0004 * (age / 50):
            store.emit("stats_changed", {"character": c.id, "deltas": {"health": -25}},
                       actors=[c.id], source="lifecycle")
            _thread(store, f"{c.name_en} has been seriously ill.", [c.id])
        # death
        p = annual_mortality(age, c.health) / 365
        if c.id in protected:
            p *= 0.1
        if age >= 1 and rng.random() < p:
            store.emit("died", {"character": c.id}, actors=[c.id], source="lifecycle")
            _lore(store, "death", f"{c.name_en} died at {age}.", [c.id] + ([c.spouse] if c.spouse else []), 9)
            mourners = [x.id for x in w.alive() if (w.get_rel(x.id, c.id) and
                        (w.get_rel(x.id, c.id).family_relation or w.get_rel(x.id, c.id).affection > 40))]
            _thread(store, f"{c.name_en}'s funeral, and who inherits what.", [c.id] + mourners[:4])
            continue
        # birth
        if c.pregnancy and c.pregnancy["due"][:10] <= day.strftime("%Y-%m-%d"):
            _birth(store, seed, day, c)
            continue
        # job changes
        if ADULT <= age < 67 and c.job and rng.random() < 0.0003:
            if rng.random() < 0.5:
                store.emit("stats_changed", {"character": c.id, "deltas": {"reputation": 8, "money": 3000}},
                           actors=[c.id], source="lifecycle")
                _lore(store, "career", f"{c.name_en} was promoted.", [c.id], 4)
            else:
                store.emit("job_changed", {"character": c.id, "job": None, "workplace": None},
                           actors=[c.id], source="lifecycle")
                _thread(store, f"{c.name_en} lost their job as {c.job}.", [c.id])
        elif ADULT <= age < 67 and not c.job and rng.random() < 0.004:
            job, place = rng.choice([("waiter", "cafe"), ("shop assistant", "night_market"),
                                     ("fisherman", "harbor"), ("receptionist", "hotel"),
                                     ("teacher", "school"), ("nurse", "clinic"), ("clerk", "town_hall")])
            store.emit("job_changed", {"character": c.id, "job": job, "workplace": place},
                       actors=[c.id], source="lifecycle")
        # retirement
        if c.job and age >= 70 and rng.random() < 0.002:
            store.emit("job_changed", {"character": c.id, "job": None, "workplace": None},
                       actors=[c.id], source="lifecycle")
            _lore(store, "career", f"{c.name_en} retired.", [c.id], 5)

    _romance(store, seed, day)
    _population(store, seed, day, pop_range)


def _romance(store: Store, seed: int, day: datetime) -> None:
    w = store.world
    adults = [c for c in sorted(w.alive(), key=lambda c: c.id) if c.age(day) >= ADULT]
    for a in adults:
        rng = _rng(seed, day, "romance:" + a.id)
        if a.spouse:
            sp = w.characters.get(a.spouse)
            if sp and a.id < sp.id:
                ra, rb = w.get_rel(a.id, sp.id), w.get_rel(sp.id, a.id)
                if ra and rb and (ra.affection + rb.affection) / 2 < -15 and rng.random() < 0.002:
                    store.emit("divorced", {"a": a.id, "b": sp.id}, actors=[a.id, sp.id], source="lifecycle")
                    _lore(store, "divorce", f"{a.name_en} and {sp.name_en} divorced.", [a.id, sp.id], 8)
                    continue
                _maybe_pregnant(store, seed, day, a, sp, rng)
            continue
        if a.partner:
            p = w.characters.get(a.partner)
            if p and a.id < p.id:
                ra, rb = w.get_rel(a.id, p.id), w.get_rel(p.id, a.id)
                avg = ((ra.affection if ra else 0) + (rb.affection if rb else 0)) / 2
                if avg < 0 and rng.random() < 0.01:
                    store.emit("broke_up", {"a": a.id, "b": p.id}, actors=[a.id, p.id], source="lifecycle")
                    _lore(store, "breakup", f"{a.name_en} and {p.name_en} broke up.", [a.id, p.id], 6)
                elif avg > 60 and rng.random() < 0.003:
                    store.emit("married", {"a": a.id, "b": p.id}, actors=[a.id, p.id], source="lifecycle")
                    _lore(store, "wedding", f"{a.name_en} and {p.name_en} got married.", [a.id, p.id], 8)
                else:
                    _maybe_pregnant(store, seed, day, a, p, rng, chance=0.0003)
            continue
        # single: someone they're mutually into?
        for b in adults:
            if b.id <= a.id or b.spouse or b.partner or _family(w, a.id, b.id):
                continue
            ra, rb = w.get_rel(a.id, b.id), w.get_rel(b.id, a.id)
            if not ra or not rb:
                continue
            if min(ra.attraction, rb.attraction) > 45 and min(ra.affection, rb.affection) > 30:
                if rng.random() < 0.01:
                    store.emit("started_dating", {"a": a.id, "b": b.id}, actors=[a.id, b.id],
                               source="lifecycle")
                    _lore(store, "romance", f"{a.name_en} and {b.name_en} started dating.", [a.id, b.id], 6)
                    break


def _maybe_pregnant(store: Store, seed: int, day: datetime, a: Character, b: Character,
                    rng: random.Random, chance: float = 0.0006) -> None:
    w = store.world
    mother = a if a.gender == "female" else b if b.gender == "female" else None
    father = b if mother is a else a
    if mother is None or father.gender != "male" or mother.pregnancy:
        return
    if not (20 <= mother.age(day) <= 42):
        return
    kids = sum(1 for c in w.characters.values() if mother.id in c.parents)
    if kids >= 3 or rng.random() >= chance / (1 + kids):
        return
    due = fmt_time(day + timedelta(days=270))
    store.emit("pregnancy", {"character": mother.id, "with": father.id, "due": due},
               actors=[mother.id, father.id], source="lifecycle")
    _thread(store, f"{mother.name_en} is pregnant.", [mother.id, father.id])


def _birth(store: Store, seed: int, day: datetime, mother: Character) -> None:
    from .names import full_name

    w = store.world
    rng = _rng(seed, day, "birth:" + mother.id)
    father = w.characters.get(mother.pregnancy["with"]) if mother.pregnancy else None
    surname_src = father or mother
    surname = surname_src.name_en.split()[-1] if " " in surname_src.name_en else surname_src.name_en
    gender = rng.choice(["female", "male"])
    used = {c.name_en for c in w.characters.values()}
    name_en, name_zh = full_name(surname, gender, rng, used)
    parents = [mother.id] + ([father.id] if father else [])
    big5 = {}
    for k in ("O", "C", "E", "A", "N"):
        vals = [w.characters[p].big5.get(k, 50) for p in parents]
        big5[k] = int(max(5, min(95, sum(vals) / len(vals) + rng.gauss(0, 12))))
    cid = w.next_id("c")
    taken = {x.voice.get("en") for x in w.alive()}
    child = dict(id=cid, name_en=name_en, name_zh=name_zh, birth_date=day.strftime("%Y-%m-%d"),
                 gender=gender, archetype="innocent kid", big5=big5,
                 speech_style="a baby; later a curious kid", appearance=random_look(
                     gender, rng, [w.characters[p].appearance for p in parents]),
                 voice=pick_voice(gender, rng, taken), home=mother.home, job=None, workplace=None,
                 mood=40, health=90, money=0, reputation=0, parents=parents)
    store.emit("pregnancy", {"character": mother.id, "with": "", "due": "", "ended": True},
               actors=[mother.id], source="lifecycle")
    store.emit("character_created", {"character": child}, actors=[cid, *parents], source="lifecycle")
    for p in parents:
        rel = "mother" if w.characters[p].gender == "female" else "father"
        store.emit("relationship_set", {"from": p, "to": cid, "family_relation": rel, "affection": 80,
                                        "trust": 60}, actors=[p, cid], source="lifecycle")
        store.emit("relationship_set", {"from": cid, "to": p, "family_relation":
                                        "daughter" if gender == "female" else "son", "affection": 70,
                                        "trust": 70}, actors=[p, cid], source="lifecycle")
    _lore(store, "birth", f"{name_en} was born to {' and '.join(w.characters[p].name_en for p in parents)}.",
          [cid, *parents], 8)


def _population(store: Store, seed: int, day: datetime, pop_range: tuple[int, int]) -> None:
    w = store.world
    rng = _rng(seed, day, "population")
    alive = sorted(w.alive(), key=lambda c: c.id)
    lo, hi = pop_range
    if len(alive) > hi or (len(alive) > lo + 2 and rng.random() < 0.0015):
        busy = {c for s in w.storylines.values() if s.status == "active" for c in s.cast}
        candidates = [c for c in alive if c.age(day) >= ADULT and c.id not in busy and not c.spouse]
        if candidates:
            c = min(candidates, key=lambda c: (c.screen_count, rng.random()))
            store.emit("moved_away", {"character": c.id}, actors=[c.id], source="lifecycle")
            _lore(store, "departure", f"{c.name_en} moved away from town.", [c.id], 6)
    if len(alive) < lo:
        # the Director's newcomer generator fills this in (LLM); flag it for the next session
        if not store.kv_get("newcomer_wanted"):
            store.kv_set("newcomer_wanted", True)
