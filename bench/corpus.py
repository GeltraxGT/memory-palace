"""Deterministic synthetic corpus for the Memory Palace benchmark.

SYNTHETIC DATA. Every memory, room, and query here is generated from a
seeded PRNG and fixed keyword pools; nothing is sampled from real agent
traces, real text, or real users. Results measured on this corpus say
something about the retrieval mechanics (walk vs flat scan) under these
stated conditions, and nothing about real-world memory quality.

Design
------
Six topic rooms in a chain (kitchen-library-garden-workshop-harbour-
observatory), each with a disjoint pool of 18 topic keywords. Each memory
carries 4 keywords from its topic pool plus 1 noise keyword from a random
other topic, so placement and retrieval have something to get wrong.
Queries are derived from a chosen target memory: 3 of its 4 topic
keywords. Ground-truth relevance is defined mechanically, not by opinion:
a memory is relevant to a query iff it shares at least 2 keywords with the
query. Because pools are disjoint and a foreign memory carries at most 1
keyword from the query's topic, relevant memories are always in-topic.

Generation is fully determined by ``seed``: same seed, byte-identical
corpus, on any Python 3.10/3.12. Memory ids are m1, m2, ... in generation
order, matching the id assignment of both Palace and FlatStore when the
corpus is inserted in order, so ground-truth ids line up with stored ids.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

SYNTHETIC_LABEL = (
    "synthetic corpus: seeded PRNG over fixed keyword pools; "
    "not sampled from real traces or text"
)

TOPIC_KEYWORDS = {
    "kitchen": (
        "oven stove kettle skillet recipe simmer garlic basil flour dough "
        "knife chopping pantry fridge baking sauce pepper onions"
    ).split(),
    "library": (
        "novel chapter author bookmark shelf catalogue manuscript poetry "
        "atlas footnote binding reading archive index volume essay printer "
        "margin"
    ).split(),
    "garden": (
        "seedling compost watering pruning tulip soil mulch greenhouse "
        "harvest weeds sunlight fence petals roots sprout trellis seedbed "
        "rainfall"
    ).split(),
    "workshop": (
        "hammer chisel workbench timber screws drill sandpaper varnish "
        "clamp sawdust nails wrench lathe plywood measure toolbox glue "
        "hinge"
    ).split(),
    "harbour": (
        "tide anchor sailboat lighthouse dock ferry waves gull quayside "
        "cargo pier ropes buoy current foghorn keel mooring saltwater"
    ).split(),
    "observatory": (
        "telescope comet orbit starlight nebula eclipse planet asteroid "
        "constellation lens meridian zenith meteor galaxy pulsar crater "
        "aurora solstice"
    ).split(),
}

# Chain adjacency: each room touches its neighbours in ROOM_ORDER (the two
# end rooms have one neighbour). A chain, not a ring, because the contract's
# add_room raises on duplicate names while auto-creating unknown adjacent
# rooms empty: a ring cannot be declared room-by-room without re-adding an
# auto-created room. A walk with max_steps=1 examines at most 3 of 6 rooms.
ROOM_ORDER = ["kitchen", "library", "garden", "workshop", "harbour", "observatory"]

MEMORIES_PER_TOPIC = 40
QUERIES_PER_TOPIC = 10
KEYWORDS_PER_MEMORY = 4
NOISE_KEYWORDS_PER_MEMORY = 1
KEYWORDS_PER_QUERY = 3
RELEVANCE_MIN_OVERLAP = 2
DEFAULT_SEED = 1234


@dataclass(frozen=True)
class CorpusRoom:
    name: str
    keywords: frozenset
    adjacent: tuple


@dataclass(frozen=True)
class CorpusMemory:
    id: str
    text: str
    keywords: frozenset
    topic: str  # room the memory belongs to by construction


@dataclass(frozen=True)
class CorpusQuery:
    keywords: frozenset
    topic: str
    target_id: str  # memory the query was derived from; always relevant
    relevant_ids: frozenset  # ground truth: share >= RELEVANCE_MIN_OVERLAP


@dataclass(frozen=True)
class Corpus:
    seed: int
    rooms: tuple
    memories: tuple
    queries: tuple
    synthetic: bool = True
    label: str = SYNTHETIC_LABEL


def generate_corpus(seed: int = DEFAULT_SEED) -> Corpus:
    """Build the corpus deterministically from *seed*."""
    rng = random.Random(seed)

    rooms = []
    for i, name in enumerate(ROOM_ORDER):
        adjacent = tuple(
            ROOM_ORDER[j]
            for j in (i - 1, i + 1)
            if 0 <= j < len(ROOM_ORDER)
        )
        rooms.append(
            CorpusRoom(
                name=name,
                keywords=frozenset(TOPIC_KEYWORDS[name]),
                adjacent=adjacent,
            )
        )

    memories = []
    by_topic = {name: [] for name in ROOM_ORDER}
    counter = 0
    for topic in ROOM_ORDER:
        pool = TOPIC_KEYWORDS[topic]
        other_pools = [TOPIC_KEYWORDS[t] for t in ROOM_ORDER if t != topic]
        for _ in range(MEMORIES_PER_TOPIC):
            counter += 1
            topic_kw = rng.sample(pool, KEYWORDS_PER_MEMORY)
            noise_kw = [
                rng.choice(rng.choice(other_pools))
                for _ in range(NOISE_KEYWORDS_PER_MEMORY)
            ]
            keywords = frozenset(topic_kw + noise_kw)
            memory = CorpusMemory(
                id=f"m{counter}",
                text=(
                    f"synthetic {topic} memory about "
                    + " ".join(sorted(keywords))
                ),
                keywords=keywords,
                topic=topic,
            )
            memories.append(memory)
            by_topic[topic].append(memory)

    queries = []
    for topic in ROOM_ORDER:
        pool = set(TOPIC_KEYWORDS[topic])
        targets = rng.sample(by_topic[topic], QUERIES_PER_TOPIC)
        for target in targets:
            target_topic_kw = sorted(target.keywords & pool)
            query_kw = frozenset(rng.sample(target_topic_kw, KEYWORDS_PER_QUERY))
            relevant = frozenset(
                m.id
                for m in memories
                if len(query_kw & m.keywords) >= RELEVANCE_MIN_OVERLAP
            )
            queries.append(
                CorpusQuery(
                    keywords=query_kw,
                    topic=topic,
                    target_id=target.id,
                    relevant_ids=relevant,
                )
            )

    return Corpus(
        seed=seed,
        rooms=tuple(rooms),
        memories=tuple(memories),
        queries=tuple(queries),
    )
