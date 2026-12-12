"""Benchmark tests. Must pass without the palace core (Slice A).

The full-benchmark plumbing is exercised against a small in-test double
implementing the CONTRACT.md walk semantics; its numbers are asserted for
shape only and are never written to bench/results.json. Real results come
only from a run against the real core after Slice A merges.
"""

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from collections import deque
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bench import benchmark
from bench.benchmark import CoreUnavailable, recall_at_k, run_benchmark

CORE_PRESENT = importlib.util.find_spec("palace") is not None


class FakePalace:
    """Minimal contract-faithful double for plumbing tests only."""

    def __init__(self, decay_half_life=100.0, forget_threshold=0.05):
        self.half_life = decay_half_life
        self.threshold = forget_threshold
        self._rooms = {}  # name -> [keywords, set(adjacent)]
        self._memories = {}
        self._next = 1

    def add_room(self, name, keywords=(), adjacent=()):
        if name in self._rooms:
            raise ValueError(name)
        self._rooms[name] = [frozenset(keywords), set()]
        for other in adjacent:
            if other not in self._rooms:
                self._rooms[other] = [frozenset(), set()]
            self._rooms[name][1].add(other)
            self._rooms[other][1].add(name)

    def place(self, text, keywords=None, room=None, owner="agent", tick=0):
        keywords = frozenset(keywords or ())
        if room is None:
            overlaps = {
                name: len(keywords & kw) for name, (kw, _) in self._rooms.items()
            }
            best = max(overlaps.values(), default=0)
            if best == 0:
                if "attic" not in self._rooms:
                    self._rooms["attic"] = [frozenset(), set()]
                room = "attic"
            else:
                room = min(n for n, o in overlaps.items() if o == best)
        memory = SimpleNamespace(
            id=f"m{self._next}", text=text, keywords=keywords, room=room,
            strength=1.0, rehearsals=0,
        )
        self._next += 1
        self._memories[memory.id] = memory
        return memory

    def walk(self, query, start=None, max_steps=3, top_k=5, agent="agent"):
        query = frozenset(query)
        if start is None:
            overlaps = {
                name: len(query & kw) for name, (kw, _) in self._rooms.items()
            }
            best = max(overlaps.values(), default=0)
            start = (
                min(n for n, o in overlaps.items() if o == best)
                if best
                else min(self._rooms)
            )
        distance = {start: 0}
        queue = deque([start])
        visited = []
        while queue:
            room = queue.popleft()
            visited.append(room)
            if distance[room] < max_steps:
                for neighbour in sorted(self._rooms[room][1]):
                    if neighbour not in distance:
                        distance[neighbour] = distance[room] + 1
                        queue.append(neighbour)
        hits, examined = [], 0
        for memory in self._memories.values():
            if memory.room not in distance:
                continue
            examined += 1
            overlap = len(query & memory.keywords) / len(query) if query else 0
            score = overlap * memory.strength * 0.7 ** distance[memory.room]
            if score > 0:
                hits.append(SimpleNamespace(
                    memory=memory, score=score,
                    distance=distance[memory.room], path=(),
                ))
        hits.sort(key=lambda h: (-h.score, h.memory.id))
        return SimpleNamespace(
            hits=hits[:top_k], visited=visited, examined=examined
        )

    def rehearse(self, memory_id, amount=0.5):
        memory = self._memories[memory_id]
        memory.strength += amount
        memory.rehearsals += 1

    def advance(self, ticks):
        if ticks < 0:
            raise ValueError(ticks)
        factor = 0.5 ** (ticks / self.half_life)
        forgotten = []
        for memory in list(self._memories.values()):
            memory.strength *= factor
            if memory.strength < self.threshold:
                forgotten.append(memory.id)
                del self._memories[memory.id]
        return sorted(forgotten)


class TestRecallAtK(unittest.TestCase):
    def test_recall(self):
        self.assertEqual(recall_at_k(["m1", "m2"], {"m1", "m3"}), 0.5)
        self.assertEqual(recall_at_k([], {"m1"}), 0.0)
        self.assertEqual(recall_at_k(["m1"], set()), 0.0)


class TestBenchmarkWithoutCore(unittest.TestCase):
    def test_main_exits_2_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = Path(tmp) / "results.json"
            with mock.patch.object(
                benchmark, "load_palace_class",
                side_effect=CoreUnavailable("no core"),
            ):
                code = benchmark.main(results_path=results)
            self.assertEqual(code, 2)
            self.assertFalse(results.exists())

    @unittest.skipIf(CORE_PRESENT, "core merged; exit-2 path no longer applies")
    def test_script_exits_2_without_core(self):
        proc = subprocess.run(
            [sys.executable, "-m", "bench.benchmark"],
            cwd=ROOT, capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 2)
        self.assertIn("not available", proc.stderr)
        self.assertIn("refusing to fabricate", proc.stderr)


class TestBenchmarkPlumbing(unittest.TestCase):
    """Shape/mechanics only, against the test double — not real results."""

    @classmethod
    def setUpClass(cls):
        cls.results = run_benchmark(FakePalace)

    def test_structure_and_labelling(self):
        r = self.results
        self.assertTrue(r["synthetic"])
        self.assertEqual(r["corpus"]["memories"], 240)
        self.assertEqual(r["corpus"]["queries"], 60)
        for system in ("palace", "flatstore"):
            self.assertIn("recall_at_5", r[system])
            self.assertIn("mean_examined", r[system])
            self.assertIn("recallable_fraction_after_decay",
                          r[system]["forgetting"])

    def test_flat_examines_everything_walk_examines_less(self):
        self.assertEqual(self.results["flatstore"]["mean_examined"], 240)
        self.assertLess(self.results["palace"]["mean_examined"], 240)

    def test_recalls_are_fractions(self):
        for system in ("palace", "flatstore"):
            self.assertGreaterEqual(self.results[system]["recall_at_5"], 0.0)
            self.assertLessEqual(self.results[system]["recall_at_5"], 1.0)

    def test_forgetting_survival_matches_rehearsal_design(self):
        # Rehearsed third survives 450 ticks; the rest is forgotten, in
        # both systems, so survival of relevant memories is partial.
        for system in ("palace", "flatstore"):
            survival = self.results[system]["forgetting"][
                "relevant_survival_fraction"
            ]
            self.assertGreater(survival, 0.0)
            self.assertLess(survival, 1.0)

    def test_main_writes_results_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = Path(tmp) / "results.json"
            code = benchmark.main(palace_cls=FakePalace, results_path=results)
            self.assertEqual(code, 0)
            data = json.loads(results.read_text())
            self.assertTrue(data["synthetic"])


if __name__ == "__main__":
    unittest.main()
