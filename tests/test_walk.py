import unittest

from palace import Palace


def chain_palace():
    """a - b - c - d line, one 'apple' memory per room."""
    p = Palace()
    p.add_room("a", keywords=["apple"], adjacent=["b"])
    p.add_room("b", keywords=["banana"], adjacent=["c"])
    p.add_room("c", keywords=["cherry"], adjacent=["d"])
    p.add_room("d", keywords=["date"])
    for room in "abcd":
        p.place(f"apple in {room}", keywords=["apple"], room=room)
    return p


class WalkTests(unittest.TestCase):
    def test_bfs_visited_order_and_distance_decay(self):
        p = chain_palace()
        result = p.walk("apple", start="a", max_steps=3)
        self.assertEqual(result.visited, ["a", "b", "c", "d"])
        self.assertEqual(result.examined, 4)
        self.assertEqual([h.memory.room for h in result.hits],
                         ["a", "b", "c", "d"])
        for hit, dist in zip(result.hits, range(4)):
            self.assertEqual(hit.distance, dist)
            self.assertAlmostEqual(hit.score, 0.7 ** dist)

    def test_path_recorded(self):
        p = chain_palace()
        result = p.walk("apple", start="a")
        by_room = {h.memory.room: h for h in result.hits}
        self.assertEqual(by_room["a"].path, ("a",))
        self.assertEqual(by_room["c"].path, ("a", "b", "c"))

    def test_max_steps_limits_reach(self):
        p = chain_palace()
        result = p.walk("apple", start="a", max_steps=1)
        self.assertEqual(result.visited, ["a", "b"])
        self.assertEqual(result.examined, 2)
        result = p.walk("apple", start="a", max_steps=0)
        self.assertEqual(result.visited, ["a"])
        self.assertEqual(len(result.hits), 1)

    def test_default_start_is_best_overlap_room(self):
        p = chain_palace()
        result = p.walk("cherry", max_steps=0)
        self.assertEqual(result.visited, ["c"])

    def test_default_start_falls_back_to_first_room_lexicographically(self):
        p = chain_palace()
        result = p.walk("unrelated", max_steps=0)
        self.assertEqual(result.visited, ["a"])
        self.assertEqual(result.hits, [])

    def test_default_start_tie_breaks_lexicographically(self):
        p = Palace()
        p.add_room("beta", keywords=["apple"])
        p.add_room("alpha", keywords=["apple"])
        self.assertEqual(p.walk("apple", max_steps=0).visited, ["alpha"])

    def test_overlap_fraction_and_strength_in_score(self):
        p = Palace()
        p.add_room("r", keywords=["x"])
        m = p.place("t", keywords=["apple", "pear"], room="r")
        p.rehearse(m.id, amount=1.0)  # strength 2.0
        result = p.walk(["apple", "pear", "plum", "fig"], start="r")
        self.assertEqual(len(result.hits), 1)
        self.assertAlmostEqual(result.hits[0].score, 0.5 * 2.0)

    def test_zero_score_excluded_but_counted_as_examined(self):
        p = Palace()
        p.add_room("r")
        p.place("t", keywords=["apple"], room="r")
        p.place("t", keywords=["zebra"], room="r")
        result = p.walk("apple", start="r")
        self.assertEqual(result.examined, 2)
        self.assertEqual([h.memory.id for h in result.hits], ["m1"])

    def test_empty_query_scores_zero(self):
        p = chain_palace()
        result = p.walk("", start="a")
        self.assertEqual(result.hits, [])
        self.assertEqual(result.examined, 4)

    def test_hits_sorted_score_desc_then_id_asc_and_top_k(self):
        p = Palace()
        p.add_room("r")
        for i in range(5):
            p.place(f"t{i}", keywords=["apple"], room="r")
        p.rehearse("m3", amount=0.5)
        result = p.walk("apple", start="r", top_k=3)
        self.assertEqual([h.memory.id for h in result.hits],
                         ["m3", "m1", "m2"])
        self.assertEqual(p.walk("apple", start="r", top_k=0).hits, [])

    def test_walk_does_not_mutate_strength(self):
        p = chain_palace()
        before = [(m.id, m.strength, m.rehearsals) for m in p.memories()]
        p.walk("apple", start="a")
        after = [(m.id, m.strength, m.rehearsals) for m in p.memories()]
        self.assertEqual(before, after)

    def test_bfs_branching_order_is_deterministic(self):
        p = Palace()
        p.add_room("hub", adjacent=["zeta", "alpha", "mid"])
        p.add_room("alpha", adjacent=["leaf"])
        result = p.walk("nothing", start="hub", max_steps=2)
        self.assertEqual(result.visited,
                         ["hub", "alpha", "mid", "zeta", "leaf"])

    def test_unknown_start_raises_keyerror(self):
        with self.assertRaises(KeyError):
            chain_palace().walk("apple", start="nowhere")

    def test_negative_max_steps_and_top_k_raise(self):
        p = chain_palace()
        with self.assertRaises(ValueError):
            p.walk("apple", max_steps=-1)
        with self.assertRaises(ValueError):
            p.walk("apple", top_k=-1)

    def test_walk_empty_palace(self):
        result = Palace().walk("apple")
        self.assertEqual(result.hits, [])
        self.assertEqual(result.visited, [])
        self.assertEqual(result.examined, 0)

    def test_unreachable_rooms_not_visited(self):
        p = Palace()
        p.add_room("island", keywords=["apple"])
        p.add_room("mainland", keywords=["apple"])
        p.place("t", keywords=["apple"], room="island")
        result = p.walk("apple", start="mainland", max_steps=5)
        self.assertEqual(result.visited, ["mainland"])
        self.assertEqual(result.examined, 0)


if __name__ == "__main__":
    unittest.main()
