"""The show's own job queue and broadcast buffer.

Job priority (highest first), as in the plan:
  1. PRODUCE  - the next scene, when the buffer is below target  (arbiter priority "normal")
  2. VOICE    - TTS for a buffered scene (CPU, or a GPU lease)
  3. CATCH_UP - lazy catch-up for characters picked for upcoming scenes
  4. MAINTAIN - reflections, memory compression, lore (only when the buffer is full; "background")

The GPU only ever works on the production line; maintenance never runs while the
buffer is short.
"""

from __future__ import annotations

import enum
import heapq
import itertools
from collections import deque
from dataclasses import dataclass, field


class JobKind(enum.IntEnum):
    PRODUCE = 1
    VOICE = 2
    CATCH_UP = 3
    MAINTAIN = 4


@dataclass(order=True)
class Job:
    kind: JobKind
    seq: int
    name: str = field(compare=False)
    payload: dict = field(default_factory=dict, compare=False)


class JobQueue:
    def __init__(self) -> None:
        self._heap: list[Job] = []
        self._seq = itertools.count()
        self._names: set[str] = set()

    def push(self, kind: JobKind, name: str, **payload) -> bool:
        if name in self._names:
            return False
        self._names.add(name)
        heapq.heappush(self._heap, Job(kind, next(self._seq), name, payload))
        return True

    def pop(self, buffer_full: bool) -> Job | None:
        """Highest-priority job; maintenance only when the buffer is full."""
        skipped = []
        job = None
        while self._heap:
            j = heapq.heappop(self._heap)
            if j.kind == JobKind.MAINTAIN and not buffer_full:
                skipped.append(j)
                continue
            job = j
            break
        for j in skipped:
            heapq.heappush(self._heap, j)
        if job:
            self._names.discard(job.name)
        return job

    def __len__(self) -> int:
        return len(self._heap)

    def kinds(self) -> list[str]:
        return [j.kind.name for j in sorted(self._heap)]


class SceneBuffer:
    """Produced scenes waiting to air ("broadcast delay")."""

    def __init__(self, min_scenes: int, min_seconds: float) -> None:
        self.min_scenes = min_scenes
        self.min_seconds = min_seconds
        self._q: deque[dict] = deque()

    def push(self, scene: dict) -> None:
        self._q.append(scene)

    def pop(self) -> dict | None:
        return self._q.popleft() if self._q else None

    def peek(self) -> dict | None:
        return self._q[0] if self._q else None

    def clear(self) -> list[dict]:
        out = list(self._q)
        self._q.clear()
        return out

    @property
    def seconds(self) -> float:
        return sum(s.get("duration_s", 0) for s in self._q)

    def __len__(self) -> int:
        return len(self._q)

    def needs_more(self) -> bool:
        return len(self._q) < self.min_scenes or self.seconds < self.min_seconds

    def full(self) -> bool:
        return not self.needs_more()

    def urgency(self) -> str:
        """Arbiter priority for producing the next scene."""
        return "normal" if self.needs_more() else "background"
