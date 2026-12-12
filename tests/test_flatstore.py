"""FlatStore baseline tests. No palace core required."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bench.flatstore import FlatStore, tokenize


class TestTokenize(unittest.TestCase):
    def test_lowercase_alphanumeric_stopwords_removed(self):
        self.assertEqual(
            tokenize("The Quick, brown FOX! 42 times"),
            frozenset({"quick", "brown", "fox", "42", "times"}),
        )

    def test_empty_text(self):
        self.assertEqual(tokenize(""), frozenset())


class TestFlatStore(unittest.TestCase):
    def setUp(self):
        self.store = FlatStore()
        self.store.place("garlic oven recipe", keywords={"garlic", "oven", "recipe"})
        self.store.place("novel chapter", keywords={"novel", "chapter"})
        self.store.place("oven bread", keywords={"oven", "bread"})

    def test_deterministic_ids(self):
        self.assertEqual([m.id for m in self.store.memories()], ["m1", "m2", "m3"])

    def test_default_keywords_from_text(self):
        store = FlatStore()
        memory = store.place("The garlic and the oven")
        self.assertEqual(memory.keywords, frozenset({"garlic", "oven"}))

    def test_search_scores_every_memory(self):
        hits = self.store.search({"oven"})
        self.assertEqual(self.store.examined, 3)
        self.assertEqual([h.memory.id for h in hits], ["m1", "m3"])

    def test_search_ranking_overlap_then_id(self):
        hits = self.store.search({"garlic", "oven"})
        self.assertEqual(hits[0].memory.id, "m1")
        self.assertEqual(hits[0].score, 1.0)
        self.assertEqual(hits[1].memory.id, "m3")
        self.assertEqual(hits[1].score, 0.5)

    def test_zero_overlap_excluded(self):
        self.assertEqual(self.store.search({"telescope"}), [])
        self.assertEqual(self.store.examined, 3)

    def test_empty_query_no_hits_but_examines_all(self):
        self.assertEqual(self.store.search(set()), [])
        self.assertEqual(self.store.examined, 3)

    def test_top_k_limits_hits_not_examined(self):
        hits = self.store.search({"oven"}, top_k=1)
        self.assertEqual(len(hits), 1)
        self.assertEqual(self.store.examined, 3)

    def test_search_accepts_raw_text_query(self):
        hits = self.store.search("garlic oven")
        self.assertEqual(hits[0].memory.id, "m1")

    def test_rehearse_strengthens_and_counts(self):
        self.store.rehearse("m2")
        memory = self.store.memories()[1]
        self.assertEqual(memory.strength, 1.5)
        self.assertEqual(memory.rehearsals, 1)

    def test_rehearse_unknown_id_raises_keyerror(self):
        with self.assertRaises(KeyError):
            self.store.rehearse("m99")

    def test_advance_decays_and_forgets(self):
        self.store.rehearse("m1")  # 1.5 survives 450 ticks; 1.0 does not
        forgotten = self.store.advance(450)
        self.assertEqual(forgotten, ["m2", "m3"])
        self.assertEqual([m.id for m in self.store.memories()], ["m1"])
        self.assertEqual(len(self.store), 1)

    def test_advance_half_life(self):
        self.store.advance(100)
        for memory in self.store.memories():
            self.assertAlmostEqual(memory.strength, 0.5)

    def test_advance_negative_ticks_raises(self):
        with self.assertRaises(ValueError):
            self.store.advance(-1)

    def test_forgotten_ids_sorted(self):
        store = FlatStore()
        for i in range(12):
            store.place(f"memory {i}", keywords={f"k{i}"})
        forgotten = store.advance(1000)
        self.assertEqual(len(forgotten), 12)
        self.assertEqual(forgotten, sorted(forgotten))


if __name__ == "__main__":
    unittest.main()
