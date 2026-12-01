"""World state and the reducer that builds it from the event log.

The event log is the source of truth (event sourcing). ``World.apply(event)`` is
the only way state changes, so replaying the log always rebuilds exactly the same
world. Nothing in here may use randomness, the wall clock or I/O.
"""

from __future__ import annotations

import copy
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from typing import Any

STAT_RANGE = {"mood": (-100, 100), "health": (0, 100), "reputation": (-100, 100)}
REL_FIELDS = ("affection", "trust", "attraction", "rivalry", "respect")


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def parse_time(s: str) -> datetime:
    return datetime.fromisoformat(s)


def fmt_time(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M")


@dataclass
class Agenda:
    id: str
    text: str
    progress: int = 0  # 0..100
    done: bool = False


@dataclass
class Character:
    id: str
    name_en: str
    name_zh: str
    birth_date: str
    gender: str
    archetype: str
    big5: dict[str, int]
    speech_style: str
    appearance: dict[str, str]
    voice: dict[str, Any]
    home: str
    job: str | None = None
    workplace: str | None = None
    catchphrases: list[str] = field(default_factory=list)
    agendas: list[Agenda] = field(default_factory=list)
    mood: int = 0
    health: int = 80
    money: int = 1000
    reputation: int = 0
    location: str = ""
    activity: str = "at home"
    status: str = "alive"  # alive | dead | moved_away
    status_since: str | None = None
    parents: list[str] = field(default_factory=list)
    spouse: str | None = None
    partner: str | None = None  # dating
    pregnancy: dict | None = None  # {"with": id, "due": iso}
    life_summary: str = ""
    last_resolved_at: str | None = None
    last_on_screen_at: str | None = None
    screen_count: int = 0
    pressure: dict[str, float] = field(default_factory=dict)

    def age(self, now: datetime) -> int:
        b = parse_time(self.birth_date + "T00:00" if "T" not in self.birth_date else self.birth_date)
        years = now.year - b.year - ((now.month, now.day) < (b.month, b.day))
        return max(0, years)

    @property
    def active(self) -> bool:
        return self.status == "alive"


@dataclass
class Relationship:
    src: str
    dst: str
    affection: int = 0
    trust: int = 0
    attraction: int = 0
    rivalry: int = 0
    respect: int = 0
    family_relation: str | None = None
    history_notes: list[str] = field(default_factory=list)
    last_interaction: str | None = None


@dataclass
class Secret:
    id: str
    about: list[str]
    text: str
    known_by: list[str]
    damage: int = 5
    reveal_pressure: float = 10.0
    revealed: bool = False
    revealed_at: str | None = None


@dataclass
class Fact:
    id: str
    subject: str
    predicate: str
    object: str
    since: str
    until: str | None = None
    source_event: int | None = None


@dataclass
class Storyline:
    id: str
    trope: str
    title: str
    cast: list[str]
    stakes: str
    slot: str  # A | B | C
    beats: list[str]
    beat_index: int = 0
    status: str = "active"  # active | closed
    opened_at: str = ""
    closed_at: str | None = None
    last_scene_at: str | None = None
    scene_count: int = 0
    beat_scenes: int = 0
    notes: list[str] = field(default_factory=list)
    secret_id: str | None = None

    @property
    def beat(self) -> str:
        return self.beats[min(self.beat_index, len(self.beats) - 1)]


@dataclass
class Thread:
    id: str
    text: str
    characters: list[str]
    opened_at: str
    storyline_id: str | None = None
    status: str = "open"
    closed_at: str | None = None
    resolution: str | None = None


@dataclass
class Memory:
    id: str
    owner: str
    sim_time: str
    text: str
    importance: int
    participants: list[str]
    kind: str = "observation"  # observation | reflection | summary
    archived: bool = False


@dataclass
class LoreEntry:
    id: str
    sim_time: str
    kind: str
    text: str
    characters: list[str]
    importance: int = 5


@dataclass
class Location:
    id: str
    name_en: str
    name_zh: str
    kind: str
    capacity: int
    pos: tuple[int, int]
    background: str


class World:
    def __init__(self) -> None:
        self.town: dict[str, Any] = {}
        self.now: str = "2031-03-01T08:00"
        self.locations: dict[str, Location] = {}
        self.characters: dict[str, Character] = {}
        self.relationships: dict[tuple[str, str], Relationship] = {}
        self.secrets: dict[str, Secret] = {}
        self.facts: dict[str, Fact] = {}
        self.storylines: dict[str, Storyline] = {}
        self.threads: dict[str, Thread] = {}
        self.memories: dict[str, Memory] = {}
        self.lore: dict[str, LoreEntry] = {}
        self.recent_tropes: list[str] = []
        self.counters: dict[str, int] = {}
        self.episode: int = 0
        self.last_event_id: int = 0

    # ------------------------------------------------------------- helpers
    @property
    def time(self) -> datetime:
        return parse_time(self.now)

    def next_id(self, prefix: str) -> str:
        """Deterministic ids: derived from state, so replay produces the same ids."""
        n = self.counters.get(prefix, 0) + 1
        return f"{prefix}{n}"

    def rel(self, a: str, b: str) -> Relationship:
        key = (a, b)
        if key not in self.relationships:
            self.relationships[key] = Relationship(src=a, dst=b)
        return self.relationships[key]

    def get_rel(self, a: str, b: str) -> Relationship | None:
        return self.relationships.get((a, b))

    def alive(self) -> list[Character]:
        return [c for c in self.characters.values() if c.status == "alive"]

    def active_facts(self, subject: str | None = None) -> list[Fact]:
        return [f for f in self.facts.values() if f.until is None
                and (subject is None or f.subject == subject or f.object == subject)]

    def copy(self) -> World:
        return copy.deepcopy(self)

    def to_dict(self) -> dict:
        def d(obj):
            return {k: asdict(v) for k, v in sorted(obj.items(), key=lambda kv: str(kv[0]))}

        return {
            "town": self.town, "now": self.now, "episode": self.episode,
            "locations": d(self.locations), "characters": d(self.characters),
            "relationships": {f"{a}->{b}": asdict(r) for (a, b), r in sorted(self.relationships.items())},
            "secrets": d(self.secrets), "facts": d(self.facts), "storylines": d(self.storylines),
            "threads": d(self.threads), "memories": d(self.memories), "lore": d(self.lore),
            "recent_tropes": list(self.recent_tropes), "counters": dict(sorted(self.counters.items())),
            "last_event_id": self.last_event_id,
        }

    @classmethod
    def from_dict(cls, data: dict) -> World:
        w = cls()
        w.town, w.now, w.episode = data["town"], data["now"], data["episode"]
        w.locations = {k: Location(**{**v, "pos": tuple(v["pos"])}) for k, v in data["locations"].items()}
        w.characters = {}
        for k, v in data["characters"].items():
            v = dict(v)
            v["agendas"] = [Agenda(**a) for a in v["agendas"]]
            w.characters[k] = Character(**v)
        w.relationships = {(v["src"], v["dst"]): Relationship(**v) for v in data["relationships"].values()}
        w.secrets = {k: Secret(**v) for k, v in data["secrets"].items()}
        w.facts = {k: Fact(**v) for k, v in data["facts"].items()}
        w.storylines = {k: Storyline(**v) for k, v in data["storylines"].items()}
        w.threads = {k: Thread(**v) for k, v in data["threads"].items()}
        w.memories = {k: Memory(**v) for k, v in data["memories"].items()}
        w.lore = {k: LoreEntry(**v) for k, v in data["lore"].items()}
        w.recent_tropes = list(data["recent_tropes"])
        w.counters = dict(data["counters"])
        w.last_event_id = data["last_event_id"]
        return w

    # ------------------------------------------------------------- reducer
    def apply(self, event: dict) -> None:
        handler = HANDLERS.get(event["type"])
        if handler is None:
            raise ValueError(f"unknown event type {event['type']!r}")
        handler(self, event["payload"], event)
        if event.get("id"):
            self.last_event_id = event["id"]

    def _bump(self, prefix: str, used_id: str) -> None:
        if used_id.startswith(prefix) and used_id[len(prefix):].isdigit():
            n = int(used_id[len(prefix):])
            self.counters[prefix] = max(self.counters.get(prefix, 0), n)

    def _add_fact(self, subject: str, predicate: str, obj: str, ev: dict) -> None:
        fid = self.next_id("f")
        self._bump("f", fid)
        self.facts[fid] = Fact(fid, subject, predicate, obj, since=ev["sim_time"],
                               source_event=ev.get("id"))

    def _end_facts(self, ev: dict, subject: str, predicate: str, obj: str | None = None) -> None:
        for f in self.facts.values():
            if f.until is None and f.predicate == predicate and (
                    (f.subject == subject and (obj is None or f.object == obj))
                    or (f.object == subject and (obj is None or f.subject == obj))):
                f.until = ev["sim_time"]


# ---------------------------------------------------------------- handlers
def _town_founded(w: World, p: dict, ev: dict) -> None:
    w.town = dict(p["town"])
    w.now = p["start"]
    for loc in p["locations"]:
        w.locations[loc["id"]] = Location(**{**loc, "pos": tuple(loc["pos"])})


def _character_created(w: World, p: dict, ev: dict) -> None:
    c = dict(p["character"])
    c["agendas"] = [Agenda(**a) for a in c.get("agendas", [])]
    ch = Character(**c)
    if not ch.location:
        ch.location = ch.home
    ch.last_resolved_at = ch.last_resolved_at or ev["sim_time"]
    w.characters[ch.id] = ch
    w._bump("c", ch.id)
    w._add_fact(ch.id, "lives_at", ch.home, ev)
    if ch.job and ch.workplace:
        w._add_fact(ch.id, "works_at", ch.workplace, ev)
    for parent in ch.parents:
        w._add_fact(parent, "parent_of", ch.id, ev)


def _clock_advanced(w: World, p: dict, ev: dict) -> None:
    w.now = p["to"]


def _stats_changed(w: World, p: dict, ev: dict) -> None:
    c = w.characters[p["character"]]
    for stat, delta in p["deltas"].items():
        if stat == "money":
            c.money = int(c.money + delta)
        else:
            lo, hi = STAT_RANGE[stat]
            setattr(c, stat, int(clamp(getattr(c, stat) + delta, lo, hi)))


def _stats_batch(w: World, p: dict, ev: dict) -> None:
    for cid, deltas in p["changes"].items():
        if cid in w.characters:
            _stats_changed(w, {"character": cid, "deltas": deltas}, ev)


def _positions(w: World, p: dict, ev: dict) -> None:
    for cid, (loc, activity) in p["where"].items():
        if cid in w.characters:
            c = w.characters[cid]
            c.location, c.activity = loc, activity


def _voice_changed(w: World, p: dict, ev: dict) -> None:
    w.characters[p["character"]].voice = dict(p["voice"])


def _moved(w: World, p: dict, ev: dict) -> None:
    c = w.characters[p["character"]]
    c.location = p["location"]
    c.activity = p.get("activity", c.activity)


def _relationship_changed(w: World, p: dict, ev: dict) -> None:
    r = w.rel(p["from"], p["to"])
    for f in REL_FIELDS:
        if f in p:
            setattr(r, f, int(clamp(getattr(r, f) + p[f], -100, 100)))
    if p.get("note"):
        r.history_notes = (r.history_notes + [p["note"]])[-6:]
    r.last_interaction = ev["sim_time"]


def _relationship_set(w: World, p: dict, ev: dict) -> None:
    r = w.rel(p["from"], p["to"])
    for f in REL_FIELDS:
        if f in p:
            setattr(r, f, int(clamp(p[f], -100, 100)))
    if "family_relation" in p:
        r.family_relation = p["family_relation"]
    if p.get("note"):
        r.history_notes = (r.history_notes + [p["note"]])[-6:]


def _secret_created(w: World, p: dict, ev: dict) -> None:
    s = Secret(**p["secret"])
    w.secrets[s.id] = s
    w._bump("s", s.id)


def _secret_learned(w: World, p: dict, ev: dict) -> None:
    s = w.secrets[p["secret"]]
    for who in p["who"]:
        if who not in s.known_by:
            s.known_by.append(who)


def _secret_revealed(w: World, p: dict, ev: dict) -> None:
    s = w.secrets[p["secret"]]
    for who in p.get("to", []):
        if who not in s.known_by:
            s.known_by.append(who)
    if p.get("public"):
        s.revealed, s.revealed_at = True, ev["sim_time"]
        s.reveal_pressure = 0
        for c in w.alive():
            if c.id not in s.known_by:
                s.known_by.append(c.id)
    else:
        s.reveal_pressure = max(0.0, s.reveal_pressure - 25)


def _secret_pressure(w: World, p: dict, ev: dict) -> None:
    for sid, value in p["values"].items():
        if sid in w.secrets:
            w.secrets[sid].reveal_pressure = float(clamp(value, 0, 100))


def _pressure_updated(w: World, p: dict, ev: dict) -> None:
    for cid, values in p["values"].items():
        if cid in w.characters:
            w.characters[cid].pressure = dict(values)


def _agenda_set(w: World, p: dict, ev: dict) -> None:
    c = w.characters[p["character"]]
    c.agendas = [a for a in c.agendas if a.id != p["agenda"]["id"]] + [Agenda(**p["agenda"])]


def _agenda_progress(w: World, p: dict, ev: dict) -> None:
    c = w.characters[p["character"]]
    for a in c.agendas:
        if a.id == p["agenda"]:
            a.progress = int(clamp(a.progress + p.get("delta", 0), 0, 100))
            if p.get("done") or a.progress >= 100:
                a.done = True


def _job_changed(w: World, p: dict, ev: dict) -> None:
    c = w.characters[p["character"]]
    w._end_facts(ev, c.id, "works_at")
    c.job, c.workplace = p.get("job"), p.get("workplace")
    if c.job and c.workplace:
        w._add_fact(c.id, "works_at", c.workplace, ev)


def _home_changed(w: World, p: dict, ev: dict) -> None:
    c = w.characters[p["character"]]
    w._end_facts(ev, c.id, "lives_at")
    c.home = p["home"]
    w._add_fact(c.id, "lives_at", c.home, ev)


def _started_dating(w: World, p: dict, ev: dict) -> None:
    a, b = w.characters[p["a"]], w.characters[p["b"]]
    a.partner, b.partner = b.id, a.id
    w._add_fact(a.id, "dating", b.id, ev)


def _broke_up(w: World, p: dict, ev: dict) -> None:
    a, b = w.characters[p["a"]], w.characters[p["b"]]
    if a.partner == b.id:
        a.partner = None
    if b.partner == a.id:
        b.partner = None
    w._end_facts(ev, a.id, "dating", b.id)


def _engaged(w: World, p: dict, ev: dict) -> None:
    a, b = w.characters[p["a"]], w.characters[p["b"]]
    a.partner, b.partner = b.id, a.id
    w._add_fact(a.id, "engaged_to", b.id, ev)


def _married(w: World, p: dict, ev: dict) -> None:
    a, b = w.characters[p["a"]], w.characters[p["b"]]
    w._end_facts(ev, a.id, "dating", b.id)
    w._end_facts(ev, a.id, "engaged_to", b.id)
    a.partner = b.partner = None
    a.spouse, b.spouse = b.id, a.id
    w._add_fact(a.id, "married_to", b.id, ev)
    for x, y in ((a, b), (b, a)):
        w.rel(x.id, y.id).family_relation = "spouse"


def _divorced(w: World, p: dict, ev: dict) -> None:
    a, b = w.characters[p["a"]], w.characters[p["b"]]
    a.spouse = None if a.spouse == b.id else a.spouse
    b.spouse = None if b.spouse == a.id else b.spouse
    w._end_facts(ev, a.id, "married_to", b.id)
    w._add_fact(a.id, "divorced_from", b.id, ev)
    for x, y in ((a, b), (b, a)):
        w.rel(x.id, y.id).family_relation = "ex-spouse"


def _pregnancy(w: World, p: dict, ev: dict) -> None:
    c = w.characters[p["character"]]
    c.pregnancy = {"with": p["with"], "due": p["due"]} if not p.get("ended") else None


def _died(w: World, p: dict, ev: dict) -> None:
    c = w.characters[p["character"]]
    c.status, c.status_since = "dead", ev["sim_time"]
    c.activity = "deceased"
    w._add_fact(c.id, "status", "dead", ev)
    if c.spouse and c.spouse in w.characters:
        sp = w.characters[c.spouse]
        sp.spouse = None
        w._end_facts(ev, c.id, "married_to")
        w._add_fact(sp.id, "widowed_by", c.id, ev)
    if c.partner and c.partner in w.characters:
        w.characters[c.partner].partner = None
        w._end_facts(ev, c.id, "dating")
    c.spouse = c.partner = None


def _moved_away(w: World, p: dict, ev: dict) -> None:
    c = w.characters[p["character"]]
    c.status, c.status_since = "moved_away", ev["sim_time"]
    c.activity = "moved away"
    c.location = "away"
    w._end_facts(ev, c.id, "lives_at")
    w._end_facts(ev, c.id, "works_at")
    w._add_fact(c.id, "status", "moved_away", ev)
    if c.partner and c.partner in w.characters:
        w.characters[c.partner].partner = None
        w._end_facts(ev, c.id, "dating")
        c.partner = None


def _returned(w: World, p: dict, ev: dict) -> None:
    c = w.characters[p["character"]]
    c.status, c.status_since = "alive", ev["sim_time"]
    c.home = p.get("home", c.home)
    c.location = c.home
    w._end_facts(ev, c.id, "status")
    w._add_fact(c.id, "lives_at", c.home, ev)


def _fact_asserted(w: World, p: dict, ev: dict) -> None:
    w._add_fact(p["subject"], p["predicate"], p["object"], ev)


def _fact_retracted(w: World, p: dict, ev: dict) -> None:
    f = w.facts.get(p["fact"])
    if f and f.until is None:
        f.until = ev["sim_time"]


def _memory_added(w: World, p: dict, ev: dict) -> None:
    m = Memory(**p["memory"])
    w.memories[m.id] = m
    w._bump("m", m.id)


def _memories_archived(w: World, p: dict, ev: dict) -> None:
    for mid in p["ids"]:
        if mid in w.memories:
            w.memories[mid].archived = True


def _memories_forgotten(w: World, p: dict, ev: dict) -> None:
    """Trivial old memories leave the live state (they remain in the event log)."""
    for mid in p["ids"]:
        w.memories.pop(mid, None)


def _life_summary(w: World, p: dict, ev: dict) -> None:
    w.characters[p["character"]].life_summary = p["text"]


def _resolved(w: World, p: dict, ev: dict) -> None:
    w.characters[p["character"]].last_resolved_at = ev["sim_time"]


def _on_screen(w: World, p: dict, ev: dict) -> None:
    for cid in p["cast"]:
        if cid in w.characters:
            c = w.characters[cid]
            c.last_on_screen_at = ev["sim_time"]
            c.screen_count += 1
            c.last_resolved_at = ev["sim_time"]
            c.location = p.get("location", c.location)


def _storyline_opened(w: World, p: dict, ev: dict) -> None:
    s = Storyline(**p["storyline"])
    s.opened_at = s.opened_at or ev["sim_time"]
    w.storylines[s.id] = s
    w._bump("st", s.id)
    w.recent_tropes = (w.recent_tropes + [s.trope])[-12:]


def _storyline_beat(w: World, p: dict, ev: dict) -> None:
    s = w.storylines[p["storyline"]]
    s.beat_index = min(p["beat_index"], len(s.beats) - 1)
    s.beat_scenes = 0
    if p.get("note"):
        s.notes = (s.notes + [p["note"]])[-8:]


def _storyline_scene(w: World, p: dict, ev: dict) -> None:
    s = w.storylines[p["storyline"]]
    s.scene_count += 1
    s.beat_scenes += 1
    s.last_scene_at = ev["sim_time"]
    if p.get("note"):
        s.notes = (s.notes + [p["note"]])[-8:]


def _storyline_closed(w: World, p: dict, ev: dict) -> None:
    s = w.storylines[p["storyline"]]
    s.status, s.closed_at = "closed", ev["sim_time"]
    if p.get("note"):
        s.notes = (s.notes + [p["note"]])[-8:]


def _thread_opened(w: World, p: dict, ev: dict) -> None:
    t = Thread(**p["thread"])
    w.threads[t.id] = t
    w._bump("t", t.id)


def _thread_closed(w: World, p: dict, ev: dict) -> None:
    t = w.threads.get(p["thread"])
    if t:
        t.status, t.closed_at, t.resolution = "closed", ev["sim_time"], p.get("resolution")


def _lore_added(w: World, p: dict, ev: dict) -> None:
    e = LoreEntry(**p["entry"])
    w.lore[e.id] = e
    w._bump("l", e.id)


def _episode_started(w: World, p: dict, ev: dict) -> None:
    w.episode = p["episode"]


def _noop(w: World, p: dict, ev: dict) -> None:
    """Events that are recorded for the archive but don't change state."""


def _retcon(w: World, p: dict, ev: dict) -> None:
    for fid in p.get("retract", []):
        _fact_retracted(w, {"fact": fid}, ev)
    for f in p.get("assert", []):
        _fact_asserted(w, f, ev)


HANDLERS = {
    "town_founded": _town_founded,
    "character_created": _character_created,
    "clock_advanced": _clock_advanced,
    "stats_changed": _stats_changed,
    "stats_batch": _stats_batch,
    "positions": _positions,
    "voice_changed": _voice_changed,
    "moved": _moved,
    "relationship_changed": _relationship_changed,
    "relationship_set": _relationship_set,
    "secret_created": _secret_created,
    "secret_learned": _secret_learned,
    "secret_revealed": _secret_revealed,
    "secret_pressure": _secret_pressure,
    "pressure_updated": _pressure_updated,
    "agenda_set": _agenda_set,
    "agenda_progress": _agenda_progress,
    "job_changed": _job_changed,
    "home_changed": _home_changed,
    "started_dating": _started_dating,
    "broke_up": _broke_up,
    "engaged": _engaged,
    "married": _married,
    "divorced": _divorced,
    "pregnancy": _pregnancy,
    "died": _died,
    "moved_away": _moved_away,
    "returned": _returned,
    "fact_asserted": _fact_asserted,
    "fact_retracted": _fact_retracted,
    "memory_added": _memory_added,
    "memories_archived": _memories_archived,
    "memories_forgotten": _memories_forgotten,
    "life_summary": _life_summary,
    "character_resolved": _resolved,
    "on_screen": _on_screen,
    "storyline_opened": _storyline_opened,
    "storyline_beat": _storyline_beat,
    "storyline_scene": _storyline_scene,
    "storyline_closed": _storyline_closed,
    "thread_opened": _thread_opened,
    "thread_closed": _thread_closed,
    "lore_added": _lore_added,
    "episode_started": _episode_started,
    "director_decision": _noop,
    "scene_aired": _noop,
    "note": _noop,
    "retcon": _retcon,
}


def advance(now: str, **kw) -> str:
    return fmt_time(parse_time(now) + timedelta(**kw))
