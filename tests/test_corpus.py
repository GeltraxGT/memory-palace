"""Synthetic corpus tests: determinism and ground truth. No core required."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bench.corpus import (
    MEMORIES_PER_TOPIC,
    QUERIES_PER_TOPIC,
    RELEVANCE_MIN_OVERLAP,
    ROOM_ORDER,
    TOPIC_KEYWORDS,
    generate_corpus,
)


class TestCorpus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.corpus = generate_corpus()

    def test_labelled_synthetic(self):
        self.assertTrue(self.corpus.synthetic)
        self.assertIn("synthetic", self.corpus.label)

    def test_sizes(self):
        self.assertEqual(len(self.corpus.rooms), len(ROOM_ORDER))
        self.assertEqual(
            len(self.corpus.memories), MEMORIES_PER_TOPIC * len(ROOM_ORDER)
        )
        self.assertEqual(
            len(self.corpus.queries), QUERIES_PER_TOPIC * len(ROOM_ORDER)
        )

    def test_deterministic_same_seed(self):
        self.assertEqual(generate_corpus(7), generate_corpus(7))

    def test_different_seed_differs(self):
        self.assertNotEqual(
            generate_corpus(7).memories, generate_corpus(8).memories
        )

    def test_memory_ids_sequential(self):
        ids = [m.id for m in self.corpus.memories]
        self.assertEqual(ids, [f"m{i + 1}" for i in range(len(ids))])

    def test_topic_pools_disjoint_and_equal_size(self):
        pools = [set(v) for v in TOPIC_KEYWORDS.values()]
        self.assertEqual(len({len(p) for p in pools}), 1)
        union = set().union(*pools)
        self.assertEqual(len(union), sum(len(p) for p in pools))

    def test_room_adjacency_symmetric_chain(self):
        adjacency = {r.name: set(r.adjacent) for r in self.corpus.rooms}
        for name, neighbours in adjacency.items():
            self.assertIn(len(neighbours), (1, 2))  # chain ends have one
            for neighbour in neighbours:
                self.assertIn(name, adjacency[neighbour])

    def test_memory_keywords_mostly_in_topic(self):
        for memory in self.corpus.memories:
            in_topic = memory.keywords & set(TOPIC_KEYWORDS[memory.topic])
            self.assertEqual(len(in_topic), 4)
            self.assertEqual(len(memory.keywords), 5)  # +1 noise keyword

    def test_ground_truth_relevance_definition(self):
        by_id = {m.id: m for m in self.corpus.memories}
        for query in self.corpus.queries:
            self.assertIn(query.target_id, query.relevant_ids)
            self.assertGreaterEqual(len(query.relevant_ids), 1)
            for memory_id in query.relevant_ids:
                memory = by_id[memory_id]
                overlap = len(query.keywords & memory.keywords)
                self.assertGreaterEqual(overlap, RELEVANCE_MIN_OVERLAP)
                self.assertEqual(memory.topic, query.topic)
            # No relevant memory is missing from ground truth.
            for memory in self.corpus.memories:
                if len(query.keywords & memory.keywords) >= RELEVANCE_MIN_OVERLAP:
                    self.assertIn(memory.id, query.relevant_ids)

    def test_query_keywords_from_topic_pool(self):
        for query in self.corpus.queries:
            self.assertTrue(
                query.keywords <= set(TOPIC_KEYWORDS[query.topic])
            )
            self.assertEqual(len(query.keywords), 3)


if __name__ == "__main__":
    unittest.main()
