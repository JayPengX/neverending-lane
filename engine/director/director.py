"""The Director: treats the town like a TV showrunner.

Keeps three storylines running (A drama, B secondary, C light), scores candidate
storylines from the world's pressure numbers, picks which storyline, beat, cast
and location go on camera next, injects complications when things are calm,
paces beats and lands every episode on a cliffhanger. It never watches
background activity: it works only from state.
"""

from __future__ import annotations

import logging
import random
import re
from dataclasses import dataclass, field
from datetime import timedelta

from ..archive.store import Store
from ..continuity.context import lore_text
from ..sim.world import Storyline, World, parse_time
from ..writer.schema import StorylinePlan
from .tropes import BEAT_GOALS, BEAT_SCENES, BEATS, INTERVENTIONS, SLOT_TONE, TROPES

log = logging.getLogger("show.director")

DRAMATIC_LOCATIONS = ["harbor", "lighthouse", "beach", "bar", "park", "temple"]
PUBLIC_LOCATIONS = ["cafe", "bakery", "bar", "park", "night_market", "harbor", "temple", "town_hall",
                    "clinic", "beach"]
SLOT_WEIGHT = {"A": 1.0, "B": 0.75, "C": 0.5}


@dataclass
class SceneBrief:
    storyline_id: str
    slot: str
    trope: str
    storyline_title: str
    beat: str
    beat_goal: str
    cast: list[str]
    location: str
    tone: str
    director_note: str
    cliffhanger: bool = False
    intervention: str | None = None
    reveal: dict | None = None  # {"secret": id, "by": cid, "to": [cids]}
    threads: list[str] = field(default_factory=list)
    hours_later: float = 4.0

    def as_dict(self) -> dict:
        return dict(self.__dict__)


@dataclass
class Candidate:
    score: float
    trope: str
    cast: list[str]
    secret_id: str | None = None
    seed: str = ""


class Director:
    def __init__(self, store: Store, seed: int, llm=None, rating: str = "PG-13",
                 comic_every_n: int = 4) -> None:
        self.store = store
        self.seed = seed
        self.llm = llm
        self.rating = rating
        self.comic_every_n = comic_every_n
        self.history: list[str] = []  # slots of scenes this session
        self.dramatic_since_comic = 0
        self.nudges: list[str] = []

    @property
    def w(self) -> World:
        return self.store.world

    def rng(self, key: str) -> random.Random:
        return random.Random(f"{self.seed}:{self.w.now}:{key}:{self.w.last_event_id}")

    # ----------------------------------------------------------- storylines
    def active(self, slot: str | None = None) -> list[Storyline]:
        out = [s for s in self.w.storylines.values() if s.status == "active"]
        return [s for s in out if slot is None or s.slot == slot]

    def candidates(self, slot: str) -> list[Candidate]:
        w = self.w
        alive = {c.id for c in w.alive()}
        busy: dict[str, int] = {}
        for s in self.active():
            for c in s.cast:
                busy[c] = busy.get(c, 0) + 1
        running_tropes = {s.trope for s in self.active()}
        recent = w.recent_tropes[-6:]
        used_secrets = {s.secret_id for s in self.active() if s.secret_id}
        out: list[Candidate] = []

        def add(trope, cast, base, secret=None, seed=""):
            name, _desc, (lo, hi), slots, weight = TROPES[trope]
            cast = [c for c in dict.fromkeys(cast) if c in alive][:hi]
            if len(cast) < lo or slot not in slots or trope in running_tropes:
                return
            if any(busy.get(c, 0) >= 2 for c in cast):
                return
            score = base * weight / 10
            score *= 0.4 if trope in recent else 1.0
            fam = sum(min(w.characters[c].screen_count, 20) for c in cast) / (20 * len(cast))
            absent = sum(min(w.characters[c].pressure.get("absent_days", 30), 60) for c in cast) / (60 * len(cast))
            score *= 0.8 + 0.3 * fam + 0.4 * absent
            out.append(Candidate(score, trope, cast, secret, seed))

        for s in w.secrets.values():
            if s.revealed or s.id in used_secrets:
                continue
            t = s.text.lower()
            trope = ("secret_parentage" if "father" in t or "mother" in t else
                     "buried_crime" if any(k in t for k in ("fire", "crime", "accident", "report")) else
                     "debt_trouble" if any(k in t for k in ("money", "loan", "debt")) else
                     "love_triangle" if "love" in t else
                     "revenge_plot" if "revenge" in t else
                     "mysterious_newcomer" if any(k in t for k in ("estranged", "surname", "stranger")) else
                     "blackmail")
            cast = list(s.about) + [k for k in s.known_by if k not in s.about]
            add(trope, cast, s.reveal_pressure / 10 * s.damage / 5 + 2, s.id, s.text)
            if trope != "blackmail" and len(s.known_by) >= 2:
                add("blackmail", s.known_by + s.about, s.reveal_pressure / 15 * s.damage / 5 + 1, s.id, s.text)

        for c in w.alive():
            for a in c.agendas:
                if a.done:
                    continue
                t = a.text.lower()
                rival = max((r for (x, _y), r in w.relationships.items() if x == c.id and _y in alive),
                            key=lambda r: r.rivalry, default=None)
                rv = [rival.dst] if rival and rival.rivalry > 20 else []
                if any(k in t for k in ("bakery", "land", "resort", "harbor", "business", "café", "cafe")):
                    add("business_rivalry", [c.id, *rv], 3 + (100 - a.progress) / 40, seed=a.text)
                if any(k in t for k in ("election", "mayor", "chief")):
                    add("election", [c.id, *rv], 2.5, seed=a.text)
                if any(k in t for k in ("heir", "inherit")):
                    kin = [r.dst for (x, _y), r in w.relationships.items() if x == c.id and r.family_relation
                           and _y in alive][:2]
                    add("inheritance_war", [c.id, *kin], 3, seed=a.text)
                if any(k in t for k in ("prove", "make things right", "debts")):
                    add("redemption_arc", [c.id, *rv], 2.5, seed=a.text)
                m = re.search(r"win (\w+)'s heart", a.text)
                if m:
                    target = next((x.id for x in w.alive() if x.name_en.split()[0] == m.group(1)), None)
                    if target:
                        sp = w.characters[target].spouse
                        add("love_triangle", [c.id, target] + ([sp] if sp else []), 3.5, seed=a.text)

        for (a, b), r in w.relationships.items():
            if a not in alive or b not in alive:
                continue
            ca, cb = w.characters[a], w.characters[b]
            if (r.attraction > 45 and ca.spouse and ca.spouse != b and ca.age(w.time) >= 18
                    and cb.age(w.time) >= 18):
                add("affair", [a, b, ca.spouse], r.attraction / 15, seed=f"{ca.name_en} is drawn to {cb.name_en}")
            if r.rivalry > 55 and not r.family_relation:
                add("revenge_plot" if r.trust < -20 else "family_feud", [a, b], r.rivalry / 25,
                    seed=f"{ca.name_en} vs {cb.name_en}")

        if slot == "C":
            rng = self.rng("comic")
            pool = sorted(alive, key=lambda c: (w.characters[c].screen_count, c))
            for trope, (_n, _d, (lo, hi), slots, _weight) in TROPES.items():
                if "C" not in slots:
                    continue
                k = rng.randint(lo, hi)
                cast = rng.sample(pool[: max(k + 3, 6)], k=min(k, len(pool)))
                add(trope, cast, 2 + rng.random())
        out.sort(key=lambda c: (-c.score, c.trope))
        return out

    async def open_storyline(self, slot: str) -> Storyline | None:
        cands = self.candidates(slot)
        if not cands:
            return None
        rng = self.rng("pick:" + slot)
        top = cands[:4]
        weights = [c.score for c in top]
        pick = rng.choices(top, weights=weights, k=1)[0]
        name, desc, *_ = TROPES[pick.trope]
        w = self.w
        title = f"{name}: " + " & ".join(w.characters[c].name_en.split()[0] for c in pick.cast[:2])
        stakes, setup, first_thread = desc, pick.seed or desc, None
        if self.llm is not None:
            try:
                from ..continuity.context import secrets_text

                plan = await self.llm.structured("storyline_plan", {
                    "town": w.town.get("name_en", "the town"), "rating": self.rating,
                    "trope": name, "trope_description": desc, "slot": slot, "slot_tone": SLOT_TONE[slot],
                    "cast": ", ".join(f"{w.characters[c].name_en} [{c}] ({w.characters[c].archetype})"
                                      for c in pick.cast),
                    "secrets": secrets_text(w, pick.cast), "lore": lore_text(w, pick.cast),
                    "running": ", ".join(s.title for s in self.active()) or "none",
                }, StorylinePlan, priority="background", purpose="storyline_plan", max_tokens=400)
                title, stakes, setup, first_thread = plan.title, plan.stakes, plan.setup, plan.first_thread
            except Exception as exc:
                log.warning("storyline plan via LLM failed, using template: %s", exc)
        sid = w.next_id("st")
        store = self.store
        store.emit("storyline_opened", {"storyline": {
            "id": sid, "trope": pick.trope, "title": title, "cast": pick.cast, "stakes": stakes,
            "slot": slot, "beats": list(BEATS), "opened_at": w.now, "secret_id": pick.secret_id,
            "notes": [f"Setup: {setup}"]}}, actors=pick.cast, source="director")
        store.emit("director_decision", {"decision": "open_storyline", "storyline": sid, "trope": pick.trope,
                                         "slot": slot, "score": round(pick.score, 2),
                                         "alternatives": [(c.trope, round(c.score, 2)) for c in cands[1:5]]},
                   source="director")
        if first_thread:
            tid = w.next_id("t")
            store.emit("thread_opened", {"thread": {"id": tid, "text": first_thread, "characters": pick.cast,
                                                    "opened_at": w.now, "storyline_id": sid}},
                       actors=pick.cast, source="director")
        store.commit()
        return w.storylines[sid]

    async def ensure_storylines(self) -> None:
        for slot in ("A", "B", "C"):
            if not self.active(slot):
                await self.open_storyline(slot)

    # ---------------------------------------------------------- next scene
    def drama_score(self, s: Storyline) -> float:
        w = self.w
        now = w.time
        since = (now - parse_time(s.last_scene_at)).total_seconds() / 3600 if s.last_scene_at else 48
        conflict = 0.0
        for a in s.cast:
            for b in s.cast:
                r = w.get_rel(a, b)
                if r and a != b:
                    conflict = max(conflict, r.rivalry, -r.trust, -r.affection)
        secret = w.secrets.get(s.secret_id) if s.secret_id else None
        sp = secret.reveal_pressure if secret and not secret.revealed else 0
        beat_urgency = 1 + s.beat_index * 0.15
        return SLOT_WEIGHT[s.slot] * (1 + min(since, 72) / 24) * beat_urgency * (1 + conflict / 200 + sp / 300)

    async def next_scene(self, cliffhanger: bool = False, finale: bool = False) -> SceneBrief:
        await self.ensure_storylines()
        rng = self.rng("next")
        active = self.active()
        if not active:
            raise RuntimeError("no storylines could be opened")
        want_comic = self.dramatic_since_comic >= self.comic_every_n and not cliffhanger
        last = self.history[-1] if self.history else None
        scored = []
        for s in active:
            sc = self.drama_score(s)
            if s.id == last:
                sc *= 0.15
            if want_comic and s.slot == "C":
                sc *= 4
            if cliffhanger:
                sc *= {"A": 3, "B": 1.2, "C": 0.1}[s.slot] * (1 + s.beat_index * 0.3)
            scored.append((sc, s))
        scored.sort(key=lambda x: (-x[0], x[1].id))
        story = scored[0][1] if cliffhanger else rng.choices(
            [s for _, s in scored[:3]], weights=[sc for sc, _ in scored[:3]], k=1)[0]
        self.history.append(story.id)
        self.dramatic_since_comic = 0 if story.slot == "C" else self.dramatic_since_comic + 1
        if self.nudges:
            note = f"Viewer request (honor it if it fits the facts): {self.nudges.pop(0)}"
        else:
            note = (story.notes[-1] if story.notes else "") or story.stakes
        if finale:
            note = ("SEASON FINALE: this is the last scene of the season. Deliver the biggest shock of the year: "
                    "a reveal, a betrayal or a life-changing choice, and end on a cliffhanger that will hang over "
                    "the whole break. " + note)
            if story.beat_index < 3 and story.secret_id:  # push the A-plot towards its climax
                self.store.emit("storyline_beat", {"storyline": story.id, "beat_index": 4,
                                                   "note": "pushed to the climax for the season finale"},
                                source="director")
        return self._brief(story, rng, cliffhanger, note)

    def _brief(self, s: Storyline, rng: random.Random, cliffhanger: bool, note: str) -> SceneBrief:
        w = self.w
        beat = s.beat
        cast = self._pick_cast(s, beat, rng)
        location = self._pick_location(cast, beat, rng)
        reveal = None
        if beat == "climax" and s.secret_id:
            sec = w.secrets.get(s.secret_id)
            if sec and not sec.revealed:
                knowers = [c for c in cast if c in sec.known_by]
                unaware = [c for c in cast if c not in sec.known_by]
                if knowers and unaware:
                    reveal = {"secret": sec.id, "by": knowers[0], "to": unaware}
                elif not knowers and unaware:
                    holder = next((k for k in sec.known_by if w.characters.get(k) and w.characters[k].active), None)
                    if holder:
                        cast = [holder] + cast[:2]
                        reveal = {"secret": sec.id, "by": holder, "to": unaware[:2]}
        intervention = None
        calm = all(c.pressure.get("conflict", 0) < 25 for c in (w.characters[x] for x in cast))
        if beat in ("complication", "escalation") and calm and rng.random() < 0.5:
            intervention = rng.choice(INTERVENTIONS)
        threads = [t.id for t in sorted(w.threads.values(), key=lambda t: t.opened_at)
                   if t.status == "open" and set(t.characters) & set(cast)][:3]
        hours = rng.uniform(2, 14) if s.slot != "C" else rng.uniform(1, 8)
        target = w.time + timedelta(hours=hours)
        if target.hour < 8 or target.hour >= 23:  # scenes happen while the town is awake
            morning = (target if target.hour < 8 else target + timedelta(days=1)).replace(
                hour=rng.randint(8, 11), minute=rng.choice([0, 15, 30, 45]))
            hours = (morning - w.time).total_seconds() / 3600
        return SceneBrief(
            storyline_id=s.id, slot=s.slot, trope=s.trope, storyline_title=s.title, beat=beat,
            beat_goal=BEAT_GOALS[beat], cast=cast, location=location,
            tone=SLOT_TONE[s.slot], director_note=note, cliffhanger=cliffhanger,
            intervention=intervention, reveal=reveal, threads=threads, hours_later=round(hours, 2),
        )

    def _pick_cast(self, s: Storyline, beat: str, rng: random.Random) -> list[str]:
        w = self.w
        cast = [c for c in s.cast if w.characters.get(c) and w.characters[c].active]
        if len(cast) <= 2:
            return cast
        size = 3 if beat in ("crisis", "climax") else rng.choice([2, 2, 3])
        ranked = sorted(cast, key=lambda c: (-(w.characters[c].pressure.get("secret", 0)
                                                + w.characters[c].pressure.get("absent_days", 0) / 5
                                                + rng.random() * 5), c))
        lead = cast[0]
        picked = [lead] + [c for c in ranked if c != lead][: size - 1]
        return picked

    def _pick_location(self, cast: list[str], beat: str, rng: random.Random) -> str:
        w = self.w
        homes = [w.characters[c].home for c in cast if w.characters[c].home in w.locations]
        works = [w.characters[c].workplace for c in cast if w.characters[c].workplace in w.locations]
        kids = any(w.characters[c].age(w.time) < 18 for c in cast)
        if beat in ("crisis", "climax"):
            pool = DRAMATIC_LOCATIONS + homes
        elif beat == "fallout":
            pool = homes + ["temple", "beach", "cafe"]
        else:
            pool = works + PUBLIC_LOCATIONS
        pool = [p for p in pool if p in w.locations and not (kids and p == "bar")]
        return rng.choice(pool or list(w.locations))

    # ------------------------------------------------------------ pacing
    def after_scene(self, brief: SceneBrief, summary: str) -> None:
        """Advance beats and close finished storylines. Call after the scene is applied."""
        w = self.w
        s = w.storylines.get(brief.storyline_id)
        if s is None or s.status != "active":
            return
        store = self.store
        store.emit("storyline_scene", {"storyline": s.id, "note": summary}, actors=brief.cast, source="director")
        lo, hi = BEAT_SCENES[s.beat]
        rng = self.rng("beat:" + s.id)
        need = rng.randint(lo, hi)
        if s.beat_scenes >= need:
            if s.beat == "fallout":
                store.emit("storyline_closed", {"storyline": s.id, "note": summary}, actors=s.cast,
                           source="director")
                lid = w.next_id("l")
                store.emit("lore_added", {"entry": {"id": lid, "sim_time": w.now, "kind": "storyline",
                                                    "text": f"{s.title}: {summary}", "characters": s.cast,
                                                    "importance": 8 if s.slot == "A" else 6}},
                           actors=s.cast, source="director")
                for t in list(w.threads.values()):
                    if t.storyline_id == s.id and t.status == "open":
                        store.emit("thread_closed", {"thread": t.id, "resolution": "storyline ended"},
                                   source="director")
            else:
                store.emit("storyline_beat", {"storyline": s.id, "beat_index": s.beat_index + 1,
                                              "note": summary}, actors=s.cast, source="director")

    def nudge(self, text: str) -> None:
        self.nudges.append(text[:300])
