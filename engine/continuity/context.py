"""Builds the compact, structured context every prompt gets: hard facts from the
ledger, who knows which secret, relationships, open threads and recent scenes.
Prompts never get raw history, only these summaries, so they stay under ~6k tokens.
"""

from __future__ import annotations

from ..sim.world import Character, World, parse_time

PREDICATE_TEXT = {
    "lives_at": "lives at", "works_at": "works at", "parent_of": "is a parent of",
    "married_to": "is married to", "dating": "is dating", "divorced_from": "is divorced from",
    "widowed_by": "was widowed by the death of", "status": "status:",
    "believed_father_of": "is believed (by the town) to be the father of",
    "biological_father_of": "is secretly the biological father of",
    "engaged_to": "is engaged to",
}

SECRET_PREDICATES = {"biological_father_of"}


def name(w: World, cid: str) -> str:
    c = w.characters.get(cid)
    if c:
        return f"{c.name_en} [{cid}]"
    loc = w.locations.get(cid)
    return loc.name_en if loc else cid


def describe_character(w: World, c: Character, lang: str = "en") -> str:
    now = w.time
    agendas = "; ".join(f"[{a.id}] {a.text} ({a.progress}%)" for a in c.agendas if not a.done) or "none"
    zh = f" / {c.name_zh}" if lang == "zh-TW" else ""
    bits = [
        f"- {c.name_en}{zh} (id {c.id}), {c.age(now)}, {c.gender}, {c.archetype}; {c.job or 'no job'}",
        f"  Speech: {c.speech_style}. Catchphrase: {', '.join(c.catchphrases) or '-'}",
        f"  Mood {c.mood:+d}, reputation {c.reputation:+d}, money {c.money}. Agendas: {agendas}",
    ]
    if c.life_summary:
        bits.append(f"  Background: {c.life_summary}")
    return "\n".join(bits)


def facts_for(w: World, ids: list[str], limit: int = 40) -> str:
    """Hard facts about these characters, excluding secret facts (those come via knowledge)."""
    lines = []
    for f in w.facts.values():
        if f.until is not None or f.predicate in SECRET_PREDICATES:
            continue
        if f.subject in ids or f.object in ids:
            pred = PREDICATE_TEXT.get(f.predicate, f.predicate.replace("_", " "))
            lines.append(f"- {name(w, f.subject)} {pred} {name(w, f.object)} (since {f.since[:10]})")
    for cid in ids:
        c = w.characters.get(cid)
        if c:
            lines.append(f"- {name(w, cid)} is {c.age(w.time)} years old, born {c.birth_date[:10]}")
            if c.parents:
                lines.append(f"- {name(w, cid)}'s parents (on record): "
                             + ", ".join(name(w, p) for p in c.parents))
    gone = [c for c in w.characters.values() if c.status != "alive"]
    for c in gone[-10:]:
        lines.append(f"- {name(w, c.id)} is {'dead' if c.status == 'dead' else 'moved away'} "
                     f"(since {(c.status_since or '')[:10]}) and cannot appear in person")
    return "\n".join(dict.fromkeys(lines[:limit])) or "- (none)"


def family_titles(w: World, ids: list[str]) -> str:
    lines = []
    for a in ids:
        for b in ids:
            if a == b:
                continue
            r = w.get_rel(a, b)  # family_relation = what a is to b
            if r and r.family_relation:
                lines.append(f"- {name(w, a)} is {name(w, b)}'s {r.family_relation}")
    return "\n".join(lines)


def relationships_text(w: World, ids: list[str]) -> str:
    lines = []
    for a in ids:
        for b in ids:
            if a == b:
                continue
            r = w.get_rel(a, b)
            if not r:
                continue
            fam = f" ({r.family_relation} of {name(w, b)})" if r.family_relation else ""
            note = f" — {r.history_notes[-1]}" if r.history_notes else ""
            lines.append(f"- {name(w, a)}{fam} -> {name(w, b)}: affection {r.affection:+d}, "
                         f"trust {r.trust:+d}, attraction {r.attraction:+d}, rivalry {r.rivalry:+d}{note}")
    return "\n".join(lines) or "- (strangers)"


def secrets_text(w: World, ids: list[str], viewer: str | None = None) -> str:
    """Each secret relevant to these characters, with exactly who knows it."""
    lines = []
    for s in w.secrets.values():
        relevant = set(s.about) & set(ids) or set(s.known_by) & set(ids)
        if not relevant:
            continue
        if viewer and viewer not in s.known_by:
            continue
        knowers = [k for k in s.known_by if k in w.characters]
        status = "PUBLIC KNOWLEDGE" if s.revealed else "secret"
        present = [k for k in knowers if k in ids]
        unaware = [i for i in ids if i not in s.known_by]
        lines.append(f"- [{s.id}] ({status}, damage {s.damage}/10) {s.text}\n"
                     f"  Known by: {', '.join(name(w, k) for k in knowers)}. "
                     f"In this scene, knows it: {', '.join(present) or 'nobody'}; "
                     f"does NOT know: {', '.join(unaware) or 'nobody'}.")
    return "\n".join(lines) or "- (no secrets involve this cast)"


def threads_text(w: World, ids: list[str] | None = None, limit: int = 6) -> str:
    open_threads = [t for t in w.threads.values() if t.status == "open"
                    and (ids is None or set(t.characters) & set(ids))]
    open_threads.sort(key=lambda t: t.opened_at)
    now = w.time
    lines = [f"- [{t.id}] {t.text} (open {(now - parse_time(t.opened_at)).days} days)"
             for t in open_threads[:limit]]
    return "\n".join(lines) or "- (none)"


def lore_text(w: World, ids: list[str] | None = None, limit: int = 6, min_importance: int = 5) -> str:
    entries = [e for e in w.lore.values() if e.importance >= min_importance
               and (ids is None or set(e.characters) & set(ids))]
    entries.sort(key=lambda e: (-e.importance, e.sim_time))
    return "\n".join(f"- ({e.sim_time[:10]}) {e.text}" for e in entries[:limit]) or "- (none)"


def knows(w: World, cid: str, secret_id: str) -> bool:
    s = w.secrets.get(secret_id)
    return bool(s and (cid in s.known_by or s.revealed))
