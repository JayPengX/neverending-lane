"""Pydantic schemas for every structured LLM output.

These double as the JSON schemas sent to the model (grammar-constrained output),
so keep them flat and simple: small models follow simple schemas best.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Emotion = Literal["neutral", "happy", "sad", "angry", "shocked", "crying", "smug", "loving",
                  "worried", "embarrassed"]
ShotType = Literal["establish", "line", "reaction", "narration", "action"]
ChangeType = Literal[
    "relationship",      # character -> target: trust/affection/attraction/rivalry/respect deltas
    "mood",              # character: mood delta
    "reputation",        # character: reputation delta
    "secret_learned",    # secret_id learned by `to` (privately)
    "secret_revealed",   # secret_id revealed by `character` to `to` (or to the whole town if public)
    "agenda_progress",   # character's agenda_id moves by delta
    "thread_opened",     # a new unresolved setup (text)
    "thread_closed",     # thread_id resolved (text = how)
    "fact",              # a new hard fact: character `predicate` target (text = predicate)
    "started_dating",    # character + target
    "broke_up",          # character + target
    "engaged",           # character + target
    "money",             # character: money delta
]


Aspect = Literal["", "affection", "trust", "attraction", "rivalry", "respect"]


class Shot(BaseModel):
    """Every field is required so the grammar makes the model fill them in this order."""

    type: ShotType
    speaker: str = Field(description="character id who speaks ('line' shots); '' otherwise")
    emotion: Emotion
    text: str = Field(max_length=220, description="the spoken words (or narration) in the dialogue "
                                                  "language; '' for establish/reaction/action")
    action: str = Field(max_length=60, description="very short English stage direction (max 6 words), "
                                                   "e.g. 'slams cup down'; may be ''")
    character: str = Field(default="", description="for reaction/action shots: who reacts")


class StateChange(BaseModel):
    type: ChangeType
    character: str = Field(description="character id this change is about (or the revealer)")
    target: str = Field(description="other character id, or ''")
    aspect: Aspect = Field(description="for relationship changes: which feeling changes; '' otherwise")
    delta: int = Field(ge=-30, le=30, description="size of the change; 0 if not applicable")
    secret_id: str = Field(description="secret id for secret changes, else ''")
    thread_id: str = Field(description="thread id for thread_closed, else ''")
    agenda_id: str = Field(description="agenda id for agenda_progress, else ''")
    to: list[str] = Field(max_length=6, description="who learns a secret; [] otherwise")
    public: bool = Field(description="true only if the whole town learns the secret")
    text: str = Field(max_length=160, description="thread text / fact predicate / how a thread closed; "
                                                  "English; '' otherwise")


class MemoryNote(BaseModel):
    character: str
    text: str = Field(max_length=200, description="what this character will remember, first person, English")
    importance: int = Field(ge=1, le=10)


class SceneDraft(BaseModel):
    title: str = Field(max_length=70, description="short scene title in English")
    mode: Literal["closeup", "map"]
    shots: list[Shot] = Field(min_length=4, max_length=22)
    state_changes: list[StateChange] = Field(max_length=8)
    memories: list[MemoryNote] = Field(max_length=4)
    summary: str = Field(max_length=300, description="one or two English sentences: what happened")
    ends_with_cliffhanger: bool


class ContinuityReport(BaseModel):
    ok: bool
    issues: list[str] = Field(default_factory=list, max_length=6)


class CatchUpEvent(BaseModel):
    kind: Literal["activity", "relationship", "mood", "money", "job", "agenda_progress", "memory",
                  "secret_learned"]
    text: str = Field(max_length=180, description="what happened, English, one sentence")
    target: str = Field(description="other character id or ''")
    delta: int = Field(ge=-50000, le=50000, description="change amount or 0")
    agenda_id: str = Field(description="agenda id or ''")
    secret_id: str = Field(description="secret id or ''")
    job: str = Field(max_length=40, description="new job or ''")
    importance: int = Field(ge=1, le=10)


class CatchUp(BaseModel):
    summary: str = Field(max_length=360, description="what this character has been up to, 1-3 sentences, English")
    current_activity: str = Field(max_length=80)
    location: str
    mood_delta: int = Field(ge=-20, le=20)
    events: list[CatchUpEvent] = Field(max_length=4)


class Translation(BaseModel):
    lines: list[str]


class Recap(BaseModel):
    narration: list[str] = Field(min_length=2, max_length=6,
                                 description="3-6 short narrator sentences, dialogue language")


class EpisodeMeta(BaseModel):
    title_en: str = Field(max_length=60)
    title_zh: str = Field(max_length=30)
    summary: str = Field(max_length=900, description="3-5 sentence summary, entirely in English (names in English too)")
    summary_zh: str = Field(max_length=500, description="the same summary entirely in Traditional Chinese (Taiwan)")


class Reflection(BaseModel):
    insights: list[str] = Field(min_length=1, max_length=3, description="1-3 first-person insights, English")
    importance: int = Field(ge=1, le=10)


class LifeSummary(BaseModel):
    text: str = Field(max_length=1000)


class StorylinePlan(BaseModel):
    title: str = Field(max_length=60)
    stakes: str = Field(max_length=200, description="what is at stake, one sentence")
    setup: str = Field(max_length=320, description="the inciting situation, one or two sentences")
    first_thread: str = Field(max_length=160, description="the first unresolved hook viewers will wonder about")


class NewcomerDraft(BaseModel):
    name_en: str
    name_zh: str
    gender: Literal["female", "male"]
    age: int = Field(ge=18, le=80)
    archetype: str
    job: str
    speech_style: str
    catchphrase: str
    hook_character: str = Field(description="id of the existing resident they are tied to")
    hook_relation: str = Field(description="e.g. 'estranged sister', 'ex-fiancé', 'old business partner'")
    agenda: str
    secret: str
    backstory: str
