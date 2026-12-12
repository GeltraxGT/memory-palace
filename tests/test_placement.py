import unittest

from palace import Palace, tokenize


class TokenizeTests(unittest.TestCase):
    def test_lowercase_alphanumeric(self):
        self.assertEqual(tokenize("Hello, WORLD! foo-bar 42"),
                         frozenset({"hello", "world", "foo", "bar", "42"}))

    def test_stopwords_removed(self):
        self.assertEqual(tokenize("the cat and the hat"),
                         frozenset({"cat", "hat"}))

    def test_empty_and_punctuation_only(self):
        self.assertEqual(tokenize(""), frozenset())
        self.assertEqual(tokenize("... !!!"), frozenset())

    def test_duplicates_collapse(self):
        self.assertEqual(tokenize("echo echo echo"), frozenset({"echo"}))


class RoomTests(unittest.TestCase):
    def test_add_room_returns_room_with_normalised_keywords(self):
        p = Palace()
        room = p.add_room("kitchen", keywords=["Stove", " oven "])
        self.assertEqual(room.name, "kitchen")
        self.assertEqual(room.keywords, frozenset({"stove", "oven"}))

    def test_duplicate_room_raises(self):
        p = Palace()
        p.add_room("kitchen")
        with self.assertRaises(ValueError):
            p.add_room("kitchen")

    def test_adjacency_is_symmetric_and_creates_placeholders(self):
        p = Palace()
        p.add_room("kitchen", adjacent=["garden"])
        rooms = {r.name: r for r in p.rooms()}
        self.assertEqual(rooms["kitchen"].adjacent, ("garden",))
        self.assertEqual(rooms["garden"].adjacent, ("kitchen",))
        self.assertEqual(rooms["garden"].keywords, frozenset())

    def test_placeholder_room_can_be_filled_in_later(self):
        p = Palace()
        p.add_room("kitchen", adjacent=["garden"])
        garden = p.add_room("garden", keywords=["rose"], adjacent=["shed"])
        self.assertEqual(garden.keywords, frozenset({"rose"}))
        self.assertEqual(set(garden.adjacent), {"kitchen", "shed"})
        with self.assertRaises(ValueError):
            p.add_room("garden")

    def test_rooms_sorted_by_name(self):
        p = Palace()
        for name in ("zeta", "alpha", "mid"):
            p.add_room(name)
        self.assertEqual([r.name for r in p.rooms()],
                         ["alpha", "mid", "zeta"])

    def test_self_adjacency_ignored(self):
        p = Palace()
        room = p.add_room("loop", adjacent=["loop"])
        self.assertEqual(room.adjacent, ())


class PlacementTests(unittest.TestCase):
    def setUp(self):
        self.p = Palace()
        self.p.add_room("kitchen", keywords=["stove", "recipe", "oven"])
        self.p.add_room("library", keywords=["book", "recipe", "shelf"])

    def test_auto_placement_picks_highest_overlap(self):
        m = self.p.place("stove oven manual", keywords=["stove", "oven"])
        self.assertEqual(m.room, "kitchen")

    def test_auto_placement_tie_breaks_lexicographically(self):
        # "recipe" overlaps both rooms equally; kitchen < library.
        m = self.p.place("recipe", keywords=["recipe"])
        self.assertEqual(m.room, "kitchen")

    def test_no_overlap_goes_to_lazily_created_attic(self):
        self.assertNotIn("attic", [r.name for r in self.p.rooms()])
        m = self.p.place("quantum flux", keywords=["quantum", "flux"])
        self.assertEqual(m.room, "attic")
        self.assertIn("attic", [r.name for r in self.p.rooms()])
        m2 = self.p.place("more flux", keywords=["flux"])
        self.assertEqual(m2.room, "attic")

    def test_keywords_default_to_tokenised_text(self):
        m = self.p.place("The stove and the oven")
        self.assertEqual(m.keywords, frozenset({"stove", "oven"}))
        self.assertEqual(m.room, "kitchen")

    def test_explicit_room_and_fields(self):
        m = self.p.place("anything", room="library", owner="agent", tick=7)
        self.assertEqual(m.room, "library")
        self.assertEqual(m.created_tick, 7)
        self.assertEqual(m.owner, "agent")
        self.assertEqual(m.strength, 1.0)
        self.assertEqual(m.rehearsals, 0)

    def test_explicit_unknown_room_raises_keyerror(self):
        with self.assertRaises(KeyError):
            self.p.place("x", room="nowhere")

    def test_ids_are_deterministic_in_placement_order(self):
        ids = [self.p.place(f"t{i}", keywords=[f"k{i}"]).id
               for i in range(12)]
        self.assertEqual(ids, [f"m{i}" for i in range(1, 13)])
        # memories() sorted by id in placement (numeric) order, not m10 < m2.
        self.assertEqual([m.id for m in self.p.memories()], ids)

    def test_empty_text_lands_in_attic(self):
        m = self.p.place("")
        self.assertEqual(m.keywords, frozenset())
        self.assertEqual(m.room, "attic")

    def test_explicit_empty_keywords_land_in_attic(self):
        m = self.p.place("stove oven", keywords=[])
        self.assertEqual(m.room, "attic")


if __name__ == "__main__":
    unittest.main()
