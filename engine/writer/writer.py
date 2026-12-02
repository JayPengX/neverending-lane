"""Scene Writer: brief -> prompt -> validated SceneDraft -> world events.

Flow per scene: build compact context (facts, knowledge, relationships, memories,
threads, recent scenes) -> LLM writes the scene (schema-constrained) -> code
validator (hard rules, repairs) -> cheap LLM continuity check -> apply.
"""

from __future__ import annotations

import logging
import re

from ..agents.memory import MemoryIndex, heuristic_importance
from ..archive.store import Store
from ..continuity.context import (
    describe_character,
    facts_for,
    family_titles,
    relationships_text,
    secrets_text,
    threads_text,
)
from ..continuity.validator import similar, validate_scene
from ..director.director import SceneBrief
from ..sim.world import World
from .schema import ContinuityReport, SceneDraft

log = logging.getLogger("show.writer")

LANG_NAME = {"en": "English", "zh-TW": "Traditional Chinese (Taiwan)"}
LANG_RULES = {
    "en": "Natural, modern spoken English.",
    "zh-TW": "Use Traditional characters only (never Simplified) and natural Taiwanese Mandarin phrasing "
             "and vocabulary (e.g. 軟體, 網路, 計程車, 便當, 阿嬤). Names may be written in Chinese as given.",
}


class SceneRejected(Exception):
    pass


def recent_scenes_text(store: Store, limit: int = 4, cast: list[str] | None = None) -> str:
    rows = store.db.execute(
        "SELECT script FROM scenes WHERE status != 'rejected' ORDER BY created_at DESC LIMIT 30").fetchall()
    import json

    out = []
    for (script,) in rows:
        s = json.loads(script)
        if s.get("kind", "scene") != "scene" or not s.get("location"):
            continue  # recaps and cards are narration, not story
        ids = {c["id"] for c in s.get("cast", [])}
        if cast and not ids & set(cast) and len(out) >= 2:
            continue
        out.append(f"- ({s['sim_time'][:16]}, {s['location']['name_en']}) {s.get('summary', '')}")
        if len(out) >= limit:
            break
    return "\n".join(reversed(out)) or "- (this is the first scene)"


class SceneWriter:
    def __init__(self, store: Store, llm, memory: MemoryIndex, language: str = "zh-TW",
                 rating: str = "PG-13", line_range: tuple[int, int] = (8, 16),
                 continuity_check: bool = True) -> None:
        self.store = store
        self.llm = llm
        self.memory = memory
        self.language = language
        self.rating = rating
        self.line_range = line_range
        self.continuity_check = continuity_check
        self._recent_drafts: dict[str, dict] = {}

    @property
    def w(self) -> World:
        return self.store.world

    def variables(self, brief: SceneBrief, feedback: str = "") -> dict:
        w = self.w
        cast = brief.cast
        loc = w.locations[brief.location]
        mem_lines = []
        query = f"{brief.storyline_title} {brief.beat} {brief.director_note} " + " ".join(
            w.characters[c].name_en for c in cast)
        for c in cast:
            for m in self.memory.retrieve(w, c, query, k=4):
                mem_lines.append(f"- {w.characters[c].name_en}: {m.text}")
        note = brief.director_note
        if brief.intervention:
            note += f" Complication to introduce: {brief.intervention}"
        first = [w.characters[c] for c in cast if w.characters[c].screen_count == 0]
        if first:
            names = ", ".join(c.name_en for c in first)
            note += (f" First time on the show for {names}: the audience does not know them yet, so let the "
                     f"dialogue make clear who they are (name, job, how they know the others) naturally, "
                     f"without speeches.")
        if brief.reveal:
            sec = w.secrets[brief.reveal["secret"]]
            by = w.characters[brief.reveal["by"]].name_en
            to = ", ".join(w.characters[x].name_en for x in brief.reveal["to"])
            note += (f" THIS IS THE REVEAL: {by} reveals secret [{sec.id}] to {to}. Include a state_change "
                     f"of type secret_revealed with secret_id {sec.id}, character {brief.reveal['by']}, "
                     f"to {brief.reveal['to']}.")
        cliff = ("END ON A CLIFFHANGER. Build calmly, then in the LAST THREE shots deliver a shock: a secret "
                 "blurted out, an unexpected person in the doorway, an ultimatum, a slap, a positive test, a "
                 "letter read aloud. The very last spoken line is a shocking statement or question, followed by "
                 "one 'reaction' shot with emotion 'shocked'. Do NOT resolve it or end on reassurance. "
                 "Set ends_with_cliffhanger true."
                 if brief.cliffhanger else "")
        fam = family_titles(w, cast)
        lo, hi = self.line_range
        return {
            "town": f"{w.town.get('name_en')} ({w.town.get('name_zh')})",
            "rating": self.rating,
            "language_name": LANG_NAME[self.language],
            "language_rules": LANG_RULES[self.language],
            "cast_ids": ", ".join(cast),
            "names": "; ".join(
                f"{c.name_zh} ({c.name_en})" if self.language == "zh-TW" else c.name_en
                for c in sorted(w.characters.values(), key=lambda c: (c.id not in cast, c.id))
                if c.status == "alive" or c.id in cast)[:1500],
            "line_target": f"{lo}-{hi}",
            "storyline_title": brief.storyline_title,
            "trope": brief.trope.replace("_", " "),
            "slot": brief.slot,
            "beat": brief.beat,
            "beat_goal": brief.beat_goal,
            "director_note": note,
            "location": f"{loc.name_en} / {loc.name_zh} ({loc.kind})",
            "location_id": loc.id,
            "sim_time": w.time.strftime("%A %d %B %Y, %H:%M"),
            "tone": brief.tone,
            "cliffhanger_instruction": cliff,
            "cast": "\n".join(describe_character(w, w.characters[c], self.language) for c in cast),
            "relationships": relationships_text(w, cast) + ("\nFamily: \n" + fam if fam else ""),
            "secrets": secrets_text(w, cast),
            "facts": facts_for(w, cast),
            "memories": "\n".join(mem_lines) or "- (none)",
            "threads": threads_text(w, cast),
            "recent": recent_scenes_text(self.store, 4, cast),
            "feedback": feedback,
        }

    async def write(self, brief: SceneBrief, priority: str = "normal", stop_event=None) -> SceneDraft:
        feedback = ""
        last_errors: list[str] = []
        for attempt in range(3):
            vars_ = self.variables(brief, feedback)
            draft = await self.llm.structured("scene_writer", vars_, SceneDraft, priority=priority,
                                              purpose=f"scene:{brief.storyline_id}:{brief.beat}",
                                              max_tokens=4000, stop_event=stop_event)
            res = validate_scene(self.w, draft, brief.cast, brief.location, self.language,
                                 (max(4, self.line_range[0] - 2), self.line_range[1]))
            prev = self._last_scene_of(brief.storyline_id)
            if prev:
                said = " ".join(s.text for s in draft.shots if s.text)
                if similar(draft.summary, prev["summary"]) > 0.8 or similar(said, prev["said"]) > 0.75:
                    res.errors.append("this scene repeats the previous scene of the storyline; "
                                      "move the story forward to the new beat")
            if brief.reveal and not any(ch.type == "secret_revealed" for ch in draft.state_changes):
                res.errors.append(f"the brief requires the reveal of secret {brief.reveal['secret']} "
                                  "as a secret_revealed state change")
            if not res.ok:
                last_errors = res.errors
                log.info("scene draft rejected by validator (attempt %d): %s", attempt + 1, res.errors)
                feedback = ("YOUR PREVIOUS DRAFT WAS REJECTED. Fix these problems:\n- "
                            + "\n- ".join(res.errors[:8]))
                continue
            if self.continuity_check and attempt < 2:
                report = await self.check(brief, draft, priority, stop_event)
                if not report.ok and report.issues:
                    last_errors = report.issues
                    log.info("continuity check flagged (attempt %d): %s", attempt + 1, report.issues)
                    feedback = ("YOUR PREVIOUS DRAFT HAD CONTINUITY ERRORS. Fix these:\n- "
                                + "\n- ".join(report.issues[:6]))
                    continue
            self.remember(brief.storyline_id, draft)
            return draft
        raise SceneRejected("; ".join(last_errors[:5]))

    def _last_scene_of(self, storyline_id: str) -> dict | None:
        import json

        if not storyline_id:
            return None
        row = self.store.db.execute("SELECT script FROM scenes WHERE storyline_id = ? ORDER BY created_at DESC "
                                    "LIMIT 1", (storyline_id,)).fetchone()
        if row:
            s = json.loads(row[0])
            return {"summary": s.get("summary", ""),
                    "said": " ".join(v for sh in s["shots"] for v in sh.get("text", {}).values())}
        return self._recent_drafts.get(storyline_id)

    def remember(self, storyline_id: str, draft: SceneDraft) -> None:
        """For runs that don't archive scenes (CLI): keep the last draft per storyline."""
        self._recent_drafts[storyline_id] = {"summary": draft.summary,
                                             "said": " ".join(s.text for s in draft.shots if s.text)}

    async def check(self, brief: SceneBrief, draft: SceneDraft, priority: str, stop_event=None
                    ) -> ContinuityReport:
        w = self.w
        lines = []
        for s in draft.shots:
            if s.type == "line":
                lines.append(f"{s.speaker}: {s.text}")
            elif s.type == "narration" and s.text:
                lines.append(f"(narrator) {s.text}")
        changes = [f"{c.type} {c.character}->{c.target or ','.join(c.to)} {c.secret_id}".strip()
                   for c in draft.state_changes]
        try:
            return await self.llm.structured("continuity_check", {
                "facts": facts_for(w, brief.cast), "secrets": secrets_text(w, brief.cast),
                "recent": recent_scenes_text(self.store, 3, brief.cast), "cast_ids": ", ".join(brief.cast),
                "scene": "\n".join(lines) + "\nState changes: " + "; ".join(changes),
            }, ContinuityReport, priority=priority, purpose="continuity_check", temperature=0.1,
                max_tokens=400, stop_event=stop_event)
        except Exception as exc:  # the check is advisory
            log.warning("continuity check failed: %s", exc)
            return ContinuityReport(ok=True)


def _predicate(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:40] or "related_to"


def apply_scene(store: Store, brief: SceneBrief, draft: SceneDraft, scene_id: str) -> None:
    """Write everything the scene changed back to the world (as events)."""
    w = store.world
    origin = f"scene:{scene_id}"
    emit = store.emit
    emit("on_screen", {"cast": brief.cast, "location": brief.location}, actors=brief.cast,
         source="scene", origin=origin)
    for ch in draft.state_changes:
        a, b = ch.character, ch.target
        if ch.type == "relationship" and a in w.characters and b in w.characters and a != b:
            p = {"from": a, "to": b, "note": draft.summary[:160]}
            if ch.aspect and ch.delta:
                p[ch.aspect] = ch.delta
            emit("relationship_changed", p, actors=[a, b], source="scene", origin=origin)
        elif ch.type in ("mood", "reputation", "money") and a in w.characters and ch.delta:
            emit("stats_changed", {"character": a, "deltas": {ch.type: ch.delta}}, actors=[a],
                 source="scene", origin=origin)
        elif ch.type == "secret_learned" and ch.secret_id in w.secrets:
            who = [x for x in ch.to or [a] if x in w.characters]
            emit("secret_learned", {"secret": ch.secret_id, "who": who}, actors=who, source="scene",
                 origin=origin)
        elif ch.type == "secret_revealed" and ch.secret_id in w.secrets:
            sec = w.secrets[ch.secret_id]
            to = [x for x in ch.to if x in w.characters]
            emit("secret_revealed", {"secret": sec.id, "by": a, "to": to, "public": ch.public},
                 actors=[a, *to], source="scene", origin=origin)
            lid = w.next_id("l")
            emit("lore_added", {"entry": {"id": lid, "sim_time": w.now, "kind": "reveal",
                                          "text": f"{w.characters[a].name_en if a in w.characters else 'Someone'}"
                                                  f" revealed: {sec.text}" + (" (now public)" if ch.public else
                                                  f" (told {', '.join(to)})"),
                                          "characters": sorted(set(sec.about) | set(to)),
                                          "importance": max(6, sec.damage)}},
                 actors=sec.about, source="scene", origin=origin)
        elif ch.type == "agenda_progress" and a in w.characters:
            emit("agenda_progress", {"character": a, "agenda": ch.agenda_id, "delta": ch.delta},
                 actors=[a], source="scene", origin=origin)
        elif ch.type == "thread_opened" and ch.text:
            tid = w.next_id("t")
            chars = [x for x in [a, b, *ch.to] if x in w.characters] or brief.cast
            emit("thread_opened", {"thread": {"id": tid, "text": ch.text, "characters": chars,
                                              "opened_at": w.now, "storyline_id": brief.storyline_id}},
                 actors=chars, source="scene", origin=origin)
        elif ch.type == "thread_closed" and ch.thread_id in w.threads:
            emit("thread_closed", {"thread": ch.thread_id, "resolution": ch.text or draft.summary},
                 source="scene", origin=origin)
        elif ch.type == "fact" and a in w.characters:
            emit("fact_asserted", {"subject": a, "predicate": _predicate(ch.text), "object": b or ""},
                 actors=[a] + ([b] if b else []), source="scene", origin=origin)
        elif ch.type in ("started_dating", "engaged", "broke_up") and a in w.characters and b in w.characters:
            ca, cb = w.characters[a], w.characters[b]
            if ch.type == "broke_up":
                if ca.partner == b:
                    emit("broke_up", {"a": a, "b": b}, actors=[a, b], source="scene", origin=origin)
            elif ca.spouse or cb.spouse:  # married: it's an affair, not dating
                emit("fact_asserted", {"subject": a, "predicate": "having_an_affair_with", "object": b},
                     actors=[a, b], source="scene", origin=origin)
            elif not ca.partner and not cb.partner or ca.partner == b:
                emit("engaged" if ch.type == "engaged" else "started_dating", {"a": a, "b": b},
                     actors=[a, b], source="scene", origin=origin)
    remembered = set()
    for m in draft.memories:
        if m.character in w.characters:
            mid = w.next_id("m")
            emit("memory_added", {"memory": {"id": mid, "owner": m.character, "sim_time": w.now,
                                             "text": m.text, "importance": m.importance,
                                             "participants": [c for c in brief.cast if c != m.character]}},
                 actors=[m.character], source="scene", origin=origin)
            remembered.add(m.character)
    for c in brief.cast:
        if c not in remembered:
            mid = w.next_id("m")
            emit("memory_added", {"memory": {"id": mid, "owner": c, "sim_time": w.now,
                                             "text": draft.summary,
                                             "importance": heuristic_importance(draft.summary),
                                             "participants": [x for x in brief.cast if x != c]}},
                 actors=[c], source="scene", origin=origin)
