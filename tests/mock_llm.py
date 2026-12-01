"""Canned LLM answers so tests (and CI) never need a GPU."""

from __future__ import annotations

import itertools

from engine.llm.client import MockLLM

_n = itertools.count(1)
WORDS_EN = ["harbor", "letter", "bakery", "storm", "promise", "lantern", "secret", "festival", "boat", "money",
            "ring", "photo", "debt", "temple", "rumor", "truth"]
WORDS_ZH = list("港信店風諾燈秘節船錢戒照債廟謠真")


def responder(template, variables, schema):
    if template == "scene_writer":
        cast = [c.strip() for c in variables["cast_ids"].split(",")]
        zh = "Chinese" in variables["language_name"]
        a, b = cast[0], cast[1] if len(cast) > 1 else cast[0]
        n = next(_n)
        w1 = (WORDS_ZH if zh else WORDS_EN)[n % 16]
        w2 = (WORDS_ZH if zh else WORDS_EN)[(n * 7 + 3) % 16]
        line = f"我們得談談{w1}的事，第{n}次了。" if zh else f"We need to talk about the {w1}, time {n}."
        reply = f"{w2}？現在不是時候。" if zh else f"The {w2}? Not now, scene {n}."
        shots = [{"type": "establish", "speaker": "", "emotion": "neutral", "text": "", "action": ""}]
        for i in range(10):
            spk = a if i % 2 == 0 else b
            text = (line if i % 2 == 0 else reply) + (f"（{i}）" if zh else f" ({i})")
            shots.append({"type": "line", "speaker": spk, "emotion": "worried" if i % 3 else "angry",
                          "text": text, "action": "looks away" if i == 3 else ""})
        changes = [{"type": "relationship", "character": a, "target": b, "aspect": "trust", "delta": -10,
                    "secret_id": "", "thread_id": "", "agenda_id": "", "to": [], "public": False, "text": ""},
                   {"type": "mood", "character": b, "target": "", "aspect": "", "delta": -5,
                    "secret_id": "", "thread_id": "", "agenda_id": "", "to": [], "public": False, "text": ""},
                   {"type": "thread_opened", "character": a, "target": b, "aspect": "", "delta": 0,
                    "secret_id": "", "thread_id": "", "agenda_id": "", "to": [], "public": False,
                    "text": f"What is {a} hiding from {b}?"}]
        if "THIS IS THE REVEAL" in variables["director_note"]:
            import re

            m = re.search(r"secret \[(\w+)\].*character (\w+), to \[(.*?)\]", variables["director_note"])
            if m:
                to = [x.strip(" '\"") for x in m.group(3).split(",") if x.strip(" '\"")]
                changes.append({"type": "secret_revealed", "character": m.group(2), "target": "",
                                "aspect": "", "delta": 0, "secret_id": m.group(1), "thread_id": "",
                                "agenda_id": "", "to": to, "public": False, "text": ""})
        return {"title": "A tense talk", "mode": "closeup", "shots": shots, "state_changes": changes,
                "memories": [{"character": a, "text": f"I confronted {b}.", "importance": 6}],
                "summary": (f"Scene {n}: {a} confronts {b} about the {WORDS_EN[n % 16]} "
                            f"and the {WORDS_EN[(n * 7 + 3) % 16]}."),
                "ends_with_cliffhanger": False}
    if template == "continuity_check":
        return {"ok": True, "issues": []}
    if template == "catch_up":
        return {"summary": "Kept busy with work and worries.", "current_activity": "working",
                "location": "cafe", "mood_delta": -2,
                "events": [{"kind": "memory", "text": "Had a sleepless night thinking.", "target": "",
                            "delta": 0, "agenda_id": "", "secret_id": "", "job": "", "importance": 3}]}
    if template == "storyline_plan":
        return {"title": "Storm Over the Harbor", "stakes": "Everything they built.",
                "setup": "A letter arrives.", "first_thread": "Who wrote the letter?"}
    if template == "translate":
        return {"lines": [f"[sub] {i}" for i in range(variables["count"])]}
    if template == "recap":
        return {"narration": ["Previously...", "Things got tense."]}
    if template == "episode_meta":
        return {"title_en": "The Letter", "title_zh": "那封信", "summary": "A letter changed things."}
    if template == "reflection":
        return {"insights": ["I can't trust everyone."], "importance": 6}
    if template == "life_summary":
        return {"text": "Lived a busy life in Lantern Bay."}
    if template == "newcomer":
        return {"name_en": "June Walsh", "name_zh": "沃爾許茱恩", "gender": "female", "age": 34,
                "archetype": "mysterious stranger", "job": "journalist", "speech_style": "curious",
                "catchphrase": "Off the record?", "hook_character": "ana", "hook_relation": "old rival",
                "agenda": "write the story of the harbor fire", "secret": "She was paid to dig up dirt.",
                "backstory": "Grew up two towns over."}
    raise KeyError(template)


def mock_llm(store=None) -> MockLLM:
    return MockLLM(responder, store)
