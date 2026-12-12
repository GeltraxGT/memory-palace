"""Flat keyword store: the baseline Memory Palace is measured against.

A FlatStore keeps every memory in one undifferentiated list. Search scores
*every* stored memory, so retrieval cost (``examined``) always equals the
number of memories held. There are no rooms, no adjacency, and no
permissions; decay, rehearsal, and forgetting mirror the palace rules in
CONTRACT.md so the benchmark compares like with like.

Scoring is keyword overlap only: ``|query & memory.keywords| / |query|``
(0 when the query is empty), ties broken by memory id ascending. Strength
does not affect ranking here; it only decides survival under ``advance``.
That asymmetry with the palace walk (which multiplies by strength) is
deliberate and documented in SPEC.md: the baseline is the simplest thing
that could work.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Small, fixed stopword set for default keyword extraction. The palace core
# tokenises the same way (lowercase alphanumeric, stopwords removed); the
# benchmark always passes explicit keywords, so tokenisation differences
# cannot skew the comparison.
STOPWORDS = frozenset(
    """
    a an and are as at be by for from in into is it its of on or that the
    this to was were with
    """.split()
)

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> frozenset:
    """Lowercase alphanumeric tokens of *text*, minus stopwords."""
    return frozenset(
        tok for tok in _TOKEN_RE.findall(text.lower()) if tok not in STOPWORDS
    )


def _as_keywords(query) -> frozenset:
    """Accept a query as raw text or as an iterable of keywords."""
    if isinstance(query, str):
        return tokenize(query)
    return frozenset(query)


@dataclass
class FlatMemory:
    id: str
    text: str
    keywords: frozenset
    strength: float = 1.0
    rehearsals: int = 0


@dataclass
class FlatHit:
    memory: FlatMemory
    score: float


@dataclass
class FlatStore:
    decay_half_life: float = 100.0
    forget_threshold: float = 0.05
    _memories: dict = field(default_factory=dict)
    _next_id: int = 1
    examined: int = 0  # memories scored by the most recent search

    def place(self, text: str, keywords=None) -> FlatMemory:
        """Store a memory. Ids are deterministic: m1, m2, ... in order."""
        if keywords is None:
            keywords = tokenize(text)
        memory = FlatMemory(
            id=f"m{self._next_id}", text=text, keywords=frozenset(keywords)
        )
        self._next_id += 1
        self._memories[memory.id] = memory
        return memory

    def search(self, query, top_k: int = 5) -> list:
        """Score every memory; return the best ``top_k`` nonzero hits.

        Sets ``self.examined`` to the number of memories scored, which for
        a flat store is always all of them.
        """
        query_kw = _as_keywords(query)
        self.examined = len(self._memories)
        hits = []
        for memory in self._memories.values():
            if query_kw:
                score = len(query_kw & memory.keywords) / len(query_kw)
            else:
                score = 0.0
            if score > 0:
                hits.append(FlatHit(memory=memory, score=score))
        hits.sort(key=lambda h: (-h.score, h.memory.id))
        return hits[:top_k]

    def rehearse(self, memory_id: str, amount: float = 0.5) -> None:
        """Strengthen a memory. Unknown id raises KeyError."""
        memory = self._memories[memory_id]  # KeyError propagates, per contract
        memory.strength += amount
        memory.rehearsals += 1

    def advance(self, ticks: float) -> list:
        """Decay every memory; forget those below the threshold.

        Returns the forgotten ids, sorted. Negative ticks raise ValueError.
        """
        if ticks < 0:
            raise ValueError("ticks must be non-negative")
        factor = 0.5 ** (ticks / self.decay_half_life)
        forgotten = []
        for memory in list(self._memories.values()):
            memory.strength *= factor
            if memory.strength < self.forget_threshold:
                forgotten.append(memory.id)
                del self._memories[memory.id]
        return sorted(forgotten)

    def memories(self) -> list:
        """All surviving memories, sorted by id (numeric placement order)."""
        return [self._memories[k] for k in sorted(self._memories, key=_id_key)]

    def __len__(self) -> int:
        return len(self._memories)


def _id_key(memory_id: str):
    """Sort m2 before m10: numeric suffix when present, else the string."""
    suffix = memory_id[1:]
    return (0, int(suffix)) if suffix.isdigit() else (1, memory_id)
