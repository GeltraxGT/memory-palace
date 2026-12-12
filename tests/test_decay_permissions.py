import unittest

from palace import Palace


class DecayTests(unittest.TestCase):
    def test_half_life_decay(self):
        p = Palace(decay_half_life=100.0)
        m = p.place("t", keywords=["apple"])
        self.assertEqual(p.advance(100), [])
        self.assertAlmostEqual(m.strength, 0.5)
        p.advance(100)
        self.assertAlmostEqual(m.strength, 0.25)

    def test_forgetting_below_threshold_returns_sorted_ids(self):
        p = Palace(decay_half_life=10.0, forget_threshold=0.05)
        for i in range(12):
            p.place(f"t{i}", keywords=["apple"])
        p.rehearse("m5", amount=100.0)  # survives
        forgotten = p.advance(50)  # factor 0.5**5 = 0.03125 < 0.05
        self.assertEqual(forgotten,
                         [f"m{i}" for i in range(1, 13) if i != 5])
        self.assertEqual([m.id for m in p.memories()], ["m5"])

    def test_exactly_at_threshold_is_kept(self):
        p = Palace(decay_half_life=1.0, forget_threshold=0.5)
        p.place("t", keywords=["apple"])
        self.assertEqual(p.advance(1), [])  # strength exactly 0.5
        self.assertEqual(p.advance(1), ["m1"])

    def test_advance_zero_is_noop_for_healthy_memories(self):
        p = Palace()
        m = p.place("t", keywords=["apple"])
        self.assertEqual(p.advance(0), [])
        self.assertEqual(m.strength, 1.0)

    def test_negative_ticks_raise(self):
        with self.assertRaises(ValueError):
            Palace().advance(-1)

    def test_bad_constructor_args_raise(self):
        with self.assertRaises(ValueError):
            Palace(decay_half_life=0)
        with self.assertRaises(ValueError):
            Palace(forget_threshold=-0.1)

    def test_forgotten_memory_no_longer_walkable_or_rehearsable(self):
        p = Palace(decay_half_life=1.0)
        p.add_room("r", keywords=["apple"])
        p.place("t", keywords=["apple"], room="r")
        p.advance(10)
        self.assertEqual(p.walk("apple", start="r").hits, [])
        with self.assertRaises(KeyError):
            p.rehearse("m1")


class RehearseTests(unittest.TestCase):
    def test_rehearse_strengthens_and_counts(self):
        p = Palace()
        m = p.place("t", keywords=["apple"])
        p.rehearse(m.id)
        p.rehearse(m.id, amount=0.25)
        self.assertAlmostEqual(m.strength, 1.75)
        self.assertEqual(m.rehearsals, 2)

    def test_rehearse_unknown_id_raises_keyerror(self):
        with self.assertRaises(KeyError):
            Palace().rehearse("m99")

    def test_rehearse_negative_amount_raises(self):
        p = Palace()
        m = p.place("t", keywords=["apple"])
        with self.assertRaises(ValueError):
            p.rehearse(m.id, amount=-1)

    def test_rehearsed_memory_survives_longer(self):
        p = Palace(decay_half_life=10.0, forget_threshold=0.05)
        p.place("plain", keywords=["apple"])
        p.place("drilled", keywords=["apple"])
        for _ in range(10):
            p.rehearse("m2")
        self.assertEqual(p.advance(50), ["m1"])


class PermissionTests(unittest.TestCase):
    def setUp(self):
        self.p = Palace(owner="alice")
        self.p.add_room("vault", keywords=["gold"], adjacent=["hall"])
        self.p.add_room("hall", keywords=["door"])
        self.p.place("gold bars", keywords=["gold"], room="vault",
                     owner="alice")
        self.p.place("front door", keywords=["door"], room="hall",
                     owner="alice")

    def test_owner_can_read_and_write_everything(self):
        self.assertTrue(self.p.can_read("vault", "alice"))
        self.assertTrue(self.p.can_write("vault", "alice"))

    def test_stranger_has_no_access_by_default(self):
        self.assertFalse(self.p.can_read("vault", "bob"))
        self.assertFalse(self.p.can_write("vault", "bob"))

    def test_share_read_allows_walk_but_not_place(self):
        self.p.share("vault", "bob", "read")
        self.assertTrue(self.p.can_read("vault", "bob"))
        self.assertFalse(self.p.can_write("vault", "bob"))
        result = self.p.walk("gold", start="vault", agent="bob",
                             max_steps=0)
        self.assertEqual(len(result.hits), 1)
        with self.assertRaises(PermissionError):
            self.p.place("more gold", keywords=["gold"], room="vault",
                         owner="bob")

    def test_share_write_implies_read_and_allows_place(self):
        self.p.share("vault", "bob", "write")
        self.assertTrue(self.p.can_read("vault", "bob"))
        self.assertTrue(self.p.can_write("vault", "bob"))
        m = self.p.place("more gold", keywords=["gold"], room="vault",
                         owner="bob")
        self.assertEqual(m.owner, "bob")

    def test_walk_does_not_enter_unreadable_rooms(self):
        self.p.share("hall", "bob", "read")
        result = self.p.walk("gold door", start="hall", agent="bob",
                             max_steps=3)
        self.assertEqual(result.visited, ["hall"])
        self.assertEqual([h.memory.room for h in result.hits], ["hall"])

    def test_walk_from_unreadable_start_returns_empty(self):
        result = self.p.walk("gold", start="vault", agent="bob")
        self.assertEqual(result.visited, [])
        self.assertEqual(result.hits, [])
        self.assertEqual(result.examined, 0)

    def test_default_start_skips_unreadable_rooms(self):
        # "gold" best-overlaps vault, but bob cannot read it; hall is the
        # only readable room once shared.
        self.p.share("hall", "bob", "read")
        result = self.p.walk("gold", agent="bob", max_steps=0)
        self.assertEqual(result.visited, ["hall"])

    def test_auto_placement_skips_unwritable_rooms(self):
        # bob has write on hall only; a "gold" memory auto-places by
        # overlap among writable rooms -> no overlap -> attic, which bob
        # cannot write either, so placement is refused.
        self.p.share("hall", "bob", "write")
        with self.assertRaises(PermissionError):
            self.p.place("gold", keywords=["gold"], owner="bob")
        m = self.p.place("door", keywords=["door"], owner="bob")
        self.assertEqual(m.room, "hall")

    def test_share_unknown_room_raises_keyerror(self):
        with self.assertRaises(KeyError):
            self.p.share("nowhere", "bob", "read")

    def test_share_bad_permission_raises_valueerror(self):
        with self.assertRaises(ValueError):
            self.p.share("vault", "bob", "admin")

    def test_can_read_write_unknown_room_raises_keyerror(self):
        with self.assertRaises(KeyError):
            self.p.can_read("nowhere", "bob")
        with self.assertRaises(KeyError):
            self.p.can_write("nowhere", "bob")

    def test_resharing_updates_permission(self):
        self.p.share("vault", "bob", "write")
        self.p.share("vault", "bob", "read")
        self.assertFalse(self.p.can_write("vault", "bob"))
        self.assertTrue(self.p.can_read("vault", "bob"))


if __name__ == "__main__":
    unittest.main()
