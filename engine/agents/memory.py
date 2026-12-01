"""Memory stream retrieval (Generative Agents style):
score = recency x importance x relevance, top-k into prompts.

Embeddings run on the CPU (fastembed, small English model; canon memories are
English). Without fastembed, a deterministic hashing embedding is used, which is
also what tests use.
"""

from __future__ import annotations

import hashlib
import logging
import math
import re
from collections.abc import Iterable

import numpy as np

from ..sim.world import Memory, World, parse_time

log = logging.getLogger("show.memory")

DIM_HASH = 256
TOKEN = re.compile(r"[a-z0-9']+")
STOP = set("the a an and or of to in on at for with is was were be been it this that i my me you your "
           "he she his her they them we our us as by from but not so if then than".split())


class HashEmbedder:
    name = "hash-256"

    def embed(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), DIM_HASH), dtype=np.float32)
        for i, t in enumerate(texts):
            for tok in TOKEN.findall(t.lower()):
                if tok in STOP:
                    continue
                h = int(hashlib.md5(tok.encode()).hexdigest()[:8], 16)
                out[i, h % DIM_HASH] += 1.0 if (h >> 9) & 1 else -1.0
            n = np.linalg.norm(out[i])
            if n:
                out[i] /= n
        return out


class FastEmbedder:
    def __init__(self, model: str = "BAAI/bge-small-en-v1.5", cache_dir: str | None = None) -> None:
        from fastembed import TextEmbedding  # optional dependency

        self.name = model
        self._m = TextEmbedding(model_name=model, cache_dir=cache_dir)

    def embed(self, texts: list[str]) -> np.ndarray:
        vecs = np.array(list(self._m.embed(texts)), dtype=np.float32)
        norms = np.linalg.norm(vecs, axis=1, keepdims=True)
        norms[norms == 0] = 1
        return vecs / norms


def make_embedder(prefer: str = "fastembed", cache_dir: str | None = None):
    if prefer == "fastembed":
        try:
            return FastEmbedder(cache_dir=cache_dir)
        except Exception as exc:  # not installed or no model download
            log.warning("fastembed unavailable (%s); using hashing embeddings", exc)
    return HashEmbedder()


class MemoryIndex:
    """Embedding cache backed by the store's ``embeddings`` table."""

    def __init__(self, store, embedder) -> None:
        self.store = store
        self.embedder = embedder
        self._cache: dict[str, np.ndarray] = {}

    def vectors(self, memories: Iterable[Memory]) -> dict[str, np.ndarray]:
        mems = list(memories)
        missing = [m for m in mems if m.id not in self._cache]
        if missing and self.store is not None:
            ids = [m.id for m in missing]
            q = f"SELECT memory_id, vector FROM embeddings WHERE model = ? AND memory_id IN ({','.join('?' * len(ids))})"
            for row in self.store.db.execute(q, [self.embedder.name, *ids]):
                self._cache[row[0]] = np.frombuffer(row[1], dtype=np.float32)
            missing = [m for m in missing if m.id not in self._cache]
        if missing:
            vecs = self.embedder.embed([m.text for m in missing])
            for m, v in zip(missing, vecs, strict=True):
                self._cache[m.id] = v
                if self.store is not None:
                    with self.store.lock:
                        self.store.db.execute(
                            "INSERT OR REPLACE INTO embeddings (memory_id, model, vector) VALUES (?,?,?)",
                            (m.id, self.embedder.name, v.astype(np.float32).tobytes()))
        return {m.id: self._cache[m.id] for m in mems}

    def retrieve(self, world: World, owner: str, query: str, k: int = 6,
                 decay_per_day: float = 0.97, min_importance_archived: int = 9) -> list[Memory]:
        now = world.time
        mems = [m for m in world.memories.values() if m.owner == owner
                and (not m.archived or m.importance >= min_importance_archived)]
        if not mems:
            return []
        vecs = self.vectors(mems)
        qv = self.embedder.embed([query])[0]
        scored = []
        for m in mems:
            days = max(0.0, (now - parse_time(m.sim_time)).total_seconds() / 86400)
            recency = decay_per_day ** days
            importance = m.importance / 10
            relevance = (float(np.dot(vecs[m.id], qv)) + 1) / 2
            bonus = 0.1 if m.kind in ("reflection", "summary") else 0.0
            scored.append((recency + importance + relevance + bonus, m))
        scored.sort(key=lambda x: (-x[0], x[1].id))
        return [m for _, m in scored[:k]]


def heuristic_importance(text: str) -> int:
    """Cheap importance score for memories written without an LLM."""
    t = text.lower()
    score = 3
    for words, pts in ((("dead", "died", "funeral", "pregnant", "married", "divorce", "affair",
                         "secret", "father", "engaged", "fired", "arrest"), 4),
                       (("love", "kiss", "betray", "lie", "lied", "slap", "fight", "threat", "money",
                         "debt", "fire"), 2),
                       (("argue", "angry", "cry", "worried", "promise", "letter"), 1)):
        if any(w in t for w in words):
            score += pts
    return max(1, min(10, score))


def recency_weight(days: float, half_life_days: float = 30) -> float:
    return math.pow(0.5, days / half_life_days)
