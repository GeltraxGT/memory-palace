"""Memory Palace core: spatial memory protocol for agents.

Memories live in rooms; retrieval walks the room graph (BFS) from a start
room, scoring memories by keyword overlap, strength, and distance.
Strength decays exponentially with time; memories that fall below the
forget threshold are forgotten. Rooms can be shared read/write with other
agents.

Research toy: keyword overlap stands in for embeddings; the palace is a
metaphor with measurable consequences, not a claim about brains or LLMs.
Stdlib only, deterministic (all tie-breaks are lexicographic or by id).
"""

from __future__ import annotations

import re
from collections import deque
from dataclasses import dataclass, field

__all__ = [
    "STOPWORDS",
    "ATTIC",
    "Memory",
    "Room",
    "Hit",
    "WalkResult",
    "Palace",
    "tokenize",
]

ATTIC = "attic"

STOPWORDS = frozenset(
    """
    a an and are as at be but by for from has have he her his i in into is it
    its me my of on or our she so than that the their them they this to was
    we were will with you your
    """.split()
)

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> frozenset:
    """Lowercase alphanumeric tokens of *text*, stopwords removed."""
    return frozenset(
        tok for tok in _TOKEN_RE.findall(text.lower()) if tok not in STOPWORDS
    )


def _normalise_keywords(keywords) -> frozenset:
    """Explicit keywords: lowercased, stripped, empties dropped."""
    return frozenset(k.strip().lower() for k in keywords if k and k.strip())


@dataclass
class Memory:
    id: str
    text: str
    keywords: frozenset
    room: str
    owner: str
    created_tick: int
    strength: float = 1.0
    rehearsals: int = 0


@dataclass
class Room:
    name: str
    keywords: frozenset = frozenset()
    adjacent: tuple = ()


@dataclass
class Hit:
    memory: Memory
    score: float
    distance: int
    path: tuple  # room names from start room to the memory's room, inclusive


@dataclass
class WalkResult:
    hits: list = field(default_factory=list)
    visited: list = field(default_factory=list)
    examined: int = 0


class Palace:
    """A palace of rooms holding memories, with decay and permissions.

    ``owner`` is the palace owner: it can read and write every room.
    Other agents can only enter rooms shared with them (see ``share``).
    """

    def __init__(self, decay_half_life=100.0, forget_threshold=0.05,
                 owner="agent"):
        if decay_half_life <= 0:
            raise ValueError("decay_half_life must be positive")
        if forget_threshold < 0:
            raise ValueError("forget_threshold must be non-negative")
        self.decay_half_life = float(decay_half_life)
        self.forget_threshold = float(forget_threshold)
        self.owner = owner
        self._rooms = {}        # name -> Room
        self._explicit = set()  # rooms defined via add_room (not placeholders)
        self._memories = {}     # id -> Memory
        self._next_id = 1
        self._shared = {}       # room name -> {agent: "read"|"write"}

    # -- rooms ---------------------------------------------------------

    def add_room(self, name, keywords=(), adjacent=()) -> Room:
        """Add a room. Adjacency is symmetric; unknown adjacent names are
        created as empty placeholder rooms (a later ``add_room`` for such a
        placeholder fills it in rather than raising). Re-adding a room that
        was already explicitly added raises ``ValueError``."""
        if name in self._explicit:
            raise ValueError(f"room already exists: {name!r}")
        room = self._rooms.get(name)
        if room is None:
            room = Room(name=name)
            self._rooms[name] = room
        room.keywords = _normalise_keywords(keywords)
        self._explicit.add(name)
        for other in adjacent:
            if other == name:
                continue
            if other not in self._rooms:
                self._rooms[other] = Room(name=other)
            self._link(name, other)
        return room

    def _link(self, a, b):
        for src, dst in ((a, b), (b, a)):
            room = self._rooms[src]
            if dst not in room.adjacent:
                room.adjacent = tuple(sorted(room.adjacent + (dst,)))

    def rooms(self) -> list:
        """All rooms, sorted by name."""
        return [self._rooms[name] for name in sorted(self._rooms)]

    def _room_or_raise(self, name) -> Room:
        try:
            return self._rooms[name]
        except KeyError:
            raise KeyError(f"unknown room: {name!r}") from None

    # -- permissions ---------------------------------------------------

    def share(self, room, agent, permission):
        """Share *room* with *agent* at ``"read"`` or ``"write"`` level
        (write implies read). Unknown room raises ``KeyError``; a bad
        permission raises ``ValueError``."""
        self._room_or_raise(room)
        if permission not in ("read", "write"):
            raise ValueError(f"bad permission: {permission!r}")
        self._shared.setdefault(room, {})[agent] = permission

    def can_read(self, room, agent) -> bool:
        self._room_or_raise(room)
        if agent == self.owner:
            return True
        return self._shared.get(room, {}).get(agent) in ("read", "write")

    def can_write(self, room, agent) -> bool:
        self._room_or_raise(room)
        if agent == self.owner:
            return True
        return self._shared.get(room, {}).get(agent) == "write"

    # -- placement -----------------------------------------------------

    def place(self, text, keywords=None, room=None, owner="agent",
              tick=0) -> Memory:
        """Place a memory. Keywords default to ``tokenize(text)``.

        An explicit *room* must exist (``KeyError``) and be writable by
        *owner* (``PermissionError``). Without a room, the writable room
        with the highest keyword overlap wins (ties: lexicographically
        smallest name); if no writable room overlaps, the memory goes to a
        lazily created ``attic`` room (which likewise requires write
        access). IDs are ``m1, m2, ...`` in placement order.
        """
        kw = tokenize(text) if keywords is None else _normalise_keywords(keywords)
        if room is not None:
            self._room_or_raise(room)
            if not self.can_write(room, owner):
                raise PermissionError(
                    f"{owner!r} may not write to room {room!r}")
            target = room
        else:
            target = self._auto_room(kw, owner)
        memory = Memory(
            id=f"m{self._next_id}",
            text=text,
            keywords=kw,
            room=target,
            owner=owner,
            created_tick=tick,
        )
        self._next_id += 1
        self._memories[memory.id] = memory
        return memory

    def _auto_room(self, keywords, owner) -> str:
        best_name, best_overlap = None, 0
        for name in sorted(self._rooms):
            if not self.can_write(name, owner):
                continue
            overlap = len(keywords & self._rooms[name].keywords)
            if overlap > best_overlap:
                best_name, best_overlap = name, overlap
        if best_name is not None:
            return best_name
        if ATTIC not in self._rooms:
            self._rooms[ATTIC] = Room(name=ATTIC)
        if not self.can_write(ATTIC, owner):
            raise PermissionError(
                f"{owner!r} may not write to room {ATTIC!r}")
        return ATTIC

    # -- retrieval -----------------------------------------------------

    def walk(self, query, start=None, max_steps=3, top_k=5,
             agent="agent") -> WalkResult:
        """BFS from *start* (default: best-overlap readable room, else the
        first readable room lexicographically) up to *max_steps* edges,
        entering only rooms *agent* may read.

        Score per memory: ``overlap_fraction * strength * 0.7**distance``
        where overlap_fraction is ``|query ∩ memory.keywords| / |query|``
        (0 for an empty query). Zero-score memories are excluded; hits are
        sorted by score descending, then id ascending. *query* may be a
        string (tokenised) or an iterable of keywords. Walking does not
        mutate strength.
        """
        if max_steps < 0:
            raise ValueError("max_steps must be non-negative")
        if top_k < 0:
            raise ValueError("top_k must be non-negative")
        q = tokenize(query) if isinstance(query, str) \
            else _normalise_keywords(query)
        if start is not None:
            self._room_or_raise(start)
            if not self.can_read(start, agent):
                return WalkResult()
            start_room = start
        else:
            start_room = self._default_start(q, agent)
            if start_room is None:
                return WalkResult()

        visited, distance, path = [], {}, {}
        queue = deque([start_room])
        distance[start_room] = 0
        path[start_room] = (start_room,)
        while queue:
            name = queue.popleft()
            visited.append(name)
            if distance[name] >= max_steps:
                continue
            for nxt in sorted(self._rooms[name].adjacent):
                if nxt in distance or not self.can_read(nxt, agent):
                    continue
                distance[nxt] = distance[name] + 1
                path[nxt] = path[name] + (nxt,)
                queue.append(nxt)

        by_room = {}
        for memory in self._memories.values():
            by_room.setdefault(memory.room, []).append(memory)

        hits, examined = [], 0
        for name in visited:
            for memory in by_room.get(name, ()):
                examined += 1
                overlap = len(q & memory.keywords) / len(q) if q else 0.0
                score = overlap * memory.strength * 0.7 ** distance[name]
                if score > 0:
                    hits.append(Hit(memory=memory, score=score,
                                    distance=distance[name], path=path[name]))
        hits.sort(key=lambda h: (-h.score, int(h.memory.id[1:])))
        return WalkResult(hits=hits[:top_k], visited=visited,
                          examined=examined)

    def _default_start(self, query, agent):
        readable = [n for n in sorted(self._rooms) if self.can_read(n, agent)]
        if not readable:
            return None
        best_name, best_overlap = None, 0
        for name in readable:  # sorted: first max wins => lexicographic tie
            overlap = len(query & self._rooms[name].keywords)
            if overlap > best_overlap:
                best_name, best_overlap = name, overlap
        return best_name if best_name is not None else readable[0]

    # -- decay / rehearsal ---------------------------------------------

    def rehearse(self, memory_id, amount=0.5) -> Memory:
        """Strengthen a memory: ``strength += amount``, ``rehearsals += 1``.
        Unknown id raises ``KeyError``; negative amount ``ValueError``."""
        if amount < 0:
            raise ValueError("amount must be non-negative")
        try:
            memory = self._memories[memory_id]
        except KeyError:
            raise KeyError(f"unknown memory: {memory_id!r}") from None
        memory.strength += amount
        memory.rehearsals += 1
        return memory

    def advance(self, ticks) -> list:
        """Advance time: every memory's strength is multiplied by
        ``0.5 ** (ticks / half_life)``; memories below the forget
        threshold are removed and their ids returned sorted (by numeric
        id). Negative ticks raise ``ValueError``."""
        if ticks < 0:
            raise ValueError("ticks must be non-negative")
        factor = 0.5 ** (ticks / self.decay_half_life)
        forgotten = []
        for memory in list(self._memories.values()):
            memory.strength *= factor
            if memory.strength < self.forget_threshold:
                forgotten.append(memory.id)
                del self._memories[memory.id]
        return sorted(forgotten, key=lambda mid: int(mid[1:]))

    # -- introspection ---------------------------------------------------

    def memories(self) -> list:
        """All live memories, sorted by id (placement order)."""
        return sorted(self._memories.values(),
                      key=lambda m: int(m.id[1:]))
