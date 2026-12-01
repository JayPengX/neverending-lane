"""Code-enforced continuity: reject or repair scene scripts that break hard rules,
before anything is applied to the world."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..sim.world import World
from ..writer.schema import SceneDraft, Shot
from .zh import to_traditional

MAX_DELTA = 30
CJK = re.compile(r"[㐀-鿿]")
QUOTED = re.compile(r"[「“\"](.+?)[」”\"]")


LATIN_WORD = re.compile(r"[A-Za-z]{3,}")
SPEAKER_PREFIX = re.compile(r"^\s*[^\s：:「」，,。！？!?]{1,10}\s*[：:]\s*")


def _zh_names(w: World, text: str) -> str:
    """Replace English names inside Chinese dialogue with the characters' Chinese names."""
    if not LATIN_WORD.search(text):
        return text
    for c in w.characters.values():
        parts = c.name_en.split()
        first = parts[0] if parts[0] not in ("Grandma", "Uncle", "Aunt") else c.name_en
        zh_short = c.name_zh[-2:] if len(c.name_zh) >= 3 and c.name_zh[:2] in ("海斯",) else c.name_zh
        for en, zh in ((c.name_en, c.name_zh), (first, zh_short)):
            text = re.sub(rf"\b{re.escape(en)}\b", zh, text)
    for en, zh in (("Hayes", "海斯"), ("Lin", "林"), ("Song", "宋"), ("Lantern Bay", "燈灣鎮")):
        text = re.sub(rf"\b{en}\b", zh, text)
    # no spaces next to Chinese characters ("海斯 家" -> "海斯家")
    return re.sub(r"\s+(?=[㐀-鿿，。！？])|(?<=[㐀-鿿，。！？])\s+", "", text)


def similar(a: str, b: str) -> float:
    """Character-bigram Jaccard similarity (works for Chinese and English)."""
    def grams(s: str) -> set[str]:
        s = re.sub(r"\s+", " ", s.lower())
        return {s[i:i + 2] for i in range(len(s) - 1)}
    ga, gb = grams(a), grams(b)
    return len(ga & gb) / max(1, len(ga | gb))


def _third_person(text: str, c) -> bool:
    """A 'line' that narrates its own speaker ('Mei kneels down...')."""
    t = text.strip()
    first_en = c.name_en.split()[0]
    zh_given = c.name_zh[-2:] if len(c.name_zh) >= 3 else c.name_zh
    starts = t.startswith((c.name_zh, zh_given, first_en + " ", c.name_en))
    # people (kids especially) do refer to themselves by name; prose has no first person
    return starts and not re.search(r"我|\b(I|me|my|I'm)\b", t)


@dataclass
class ValidationResult:
    errors: list[str] = field(default_factory=list)
    repairs: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def validate_scene(w: World, draft: SceneDraft, cast: list[str], location: str, language: str,
                   line_range: tuple[int, int] = (6, 20)) -> ValidationResult:
    """Validate in place; may repair small problems (clamping, Simplified->Traditional)."""
    res = ValidationResult()
    now = w.time
    if location not in w.locations:
        res.errors.append(f"unknown location {location!r}")
    for cid in cast:
        c = w.characters.get(cid)
        if c is None:
            res.errors.append(f"unknown character {cid!r} in cast")
        elif c.status != "alive":
            res.errors.append(f"{c.name_en} is {c.status} and cannot appear")
    castset = set(cast)

    if not draft.shots or draft.shots[0].type != "establish":
        draft.shots.insert(0, Shot(type="establish", speaker="", emotion="neutral", text="", action=""))
        res.repairs.append("added establishing shot")
    wrong_lang = 0
    latin_lines = 0
    seen_lines: set[str] = set()
    kept = []
    for s in draft.shots:  # repairs first: script-style "Name: ..." prefixes and looping duplicates
        if s.character.lower() in ("none", "null", "n/a", "-"):
            s.character = ""
        if s.type in ("line", "narration") and s.text:
            stripped = SPEAKER_PREFIX.sub("", s.text, count=1).strip()
            if stripped and stripped != s.text:
                s.text = stripped
                res.repairs.append("removed a 'Name:' prefix")
            key = re.sub(r"\W", "", s.text)
            if key in seen_lines:
                res.repairs.append("dropped a repeated line")
                continue
            seen_lines.add(key)
        kept.append(s)
    draft.shots = kept
    # Someone walking in is a soap staple: let ONE living resident join a small cast.
    extra = {s.speaker for s in draft.shots if s.type == "line" and s.speaker not in castset}
    if len(extra) == 1 and len(castset) <= 3:
        who = next(iter(extra))
        c = w.characters.get(who)
        if c and c.status == "alive":
            cast.append(who)
            castset.add(who)
            res.repairs.append(f"{who} walks into the scene")
    lines = [s for s in draft.shots if s.type == "line"]
    if not (line_range[0] <= len(lines) <= line_range[1] + 6):
        res.errors.append(f"scene has {len(lines)} spoken lines; need {line_range[0]}-{line_range[1]}")
    for i, s in enumerate(draft.shots):
        if s.type == "line":
            if s.speaker not in castset:
                res.errors.append(f"shot {i}: speaker {s.speaker!r} is not in the cast {sorted(castset)}")
            quoted = QUOTED.findall(s.text)
            if quoted:  # prose with the words in quotes: keep only what is said out loud
                s.text = " ".join(q.strip() for q in quoted if q.strip())
                res.repairs.append(f"shot {i}: kept only the quoted words")
            if not s.text.strip():
                res.errors.append(f"shot {i}: empty line")
            c = w.characters.get(s.speaker)
            if c and not quoted and _third_person(s.text, c):
                res.errors.append(f"shot {i}: {s.speaker}'s line describes them in the third person; "
                                  "text must be only the words they say")
            has_cjk = bool(CJK.search(s.text))
            if s.text and has_cjk != (language == "zh-TW"):
                wrong_lang += 1
        if s.type in ("reaction", "action") and s.character and s.character not in castset:
            res.errors.append(f"shot {i}: {s.character!r} is not in the cast")
        if language == "zh-TW" and s.text:
            fixed = to_traditional(_zh_names(w, s.text))
            if fixed != s.text:
                s.text = fixed
                res.repairs.append(f"shot {i}: converted Simplified characters / English names")
            if LATIN_WORD.search(s.text):
                latin_lines += 1
        if s.action and CJK.search(s.action):
            s.action = to_traditional(s.action)
    if language == "zh-TW" and lines and latin_lines > max(2, len(lines) // 4):
        res.errors.append(f"{latin_lines} Chinese lines contain English words; write them fully in Chinese")
    if lines and wrong_lang > max(1, len(lines) // 5):
        res.errors.append(f"{wrong_lang} spoken lines are not in "
                          f"{'Traditional Chinese' if language == 'zh-TW' else 'English'}; "
                          "write every line in the dialogue language")

    for i, ch in enumerate(draft.state_changes):
        where = f"state_change {i} ({ch.type})"
        if ch.type != "money" and abs(ch.delta) > MAX_DELTA:
            ch.delta = max(-MAX_DELTA, min(MAX_DELTA, ch.delta))
            res.repairs.append(f"{where}: clamped delta")
        if ch.type == "thread_opened" and not ch.text.strip():
            res.repairs.append(f"{where}: dropped (no text)")
            ch.type = "mood"
            ch.delta = 0
            continue
        if ch.type in ("relationship", "started_dating", "broke_up", "engaged"):
            for who in (ch.character, ch.target):
                if who not in w.characters:
                    res.errors.append(f"{where}: unknown character {who!r}")
            if ch.character not in castset:
                res.errors.append(f"{where}: {ch.character!r} is not in the scene")
            if ch.type in ("started_dating", "engaged") or (ch.aspect == "attraction" and ch.delta > 0):
                a, b = w.characters.get(ch.character), w.characters.get(ch.target)
                if a and b and (a.age(now) < 18 or b.age(now) < 18):
                    if ch.type == "relationship":
                        ch.delta = 0
                        res.repairs.append(f"{where}: removed attraction involving a minor")
                    else:
                        res.errors.append(f"{where}: romance involving a minor is not allowed")
                if ch.type in ("started_dating", "engaged") and a and b:
                    fam = w.get_rel(a.id, b.id)
                    if fam and fam.family_relation and fam.family_relation not in ("ex-spouse",):
                        res.errors.append(f"{where}: {a.name_en} and {b.name_en} are family")
        elif ch.type in ("mood", "reputation", "money", "agenda_progress"):
            if ch.character not in castset:
                res.errors.append(f"{where}: {ch.character!r} is not in the scene")
            if ch.type == "agenda_progress":
                c = w.characters.get(ch.character)
                if c and ch.agenda_id not in {a.id for a in c.agendas}:
                    res.errors.append(f"{where}: {ch.character} has no agenda {ch.agenda_id!r}")
        elif ch.type in ("secret_revealed", "secret_learned"):
            s = w.secrets.get(ch.secret_id)
            if s is None:
                res.errors.append(f"{where}: unknown secret {ch.secret_id!r}")
                continue
            if ch.type == "secret_revealed":
                if ch.character not in castset:
                    res.errors.append(f"{where}: revealer {ch.character!r} is not in the scene")
                elif ch.character not in s.known_by and not s.revealed:
                    res.errors.append(f"{where}: {ch.character} cannot reveal {s.id}: they don't know it")
            for who in ch.to:
                if who not in w.characters:
                    res.errors.append(f"{where}: unknown character {who!r}")
                elif not ch.public and who not in castset:
                    res.errors.append(f"{where}: {who!r} can't learn it, they are not in the scene")
        elif ch.type == "thread_closed":
            t = w.threads.get(ch.thread_id)
            if t is None or t.status != "open":
                res.errors.append(f"{where}: no open thread {ch.thread_id!r}")
        elif ch.type == "fact":
            if ch.character not in w.characters or not ch.text.strip():
                res.errors.append(f"{where}: facts need a known character and a predicate")
        elif ch.type == "thread_opened" and not ch.text.strip():
            res.errors.append(f"{where}: thread needs text")

    for m in draft.memories:
        if m.character not in castset:
            res.repairs.append(f"dropped memory for {m.character!r} (not in scene)")
    draft.memories = [m for m in draft.memories if m.character in castset]
    return res
