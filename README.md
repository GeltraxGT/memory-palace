# Memory Palace

Spatial memory protocol for agents: memories placed in rooms of a palace,
retrieval by walking room to room, forgetting by decay, shared palaces with
read/write permissions.

**Live demo:** https://geltraxgt.github.io/memory-palace/ — walk the palace,
advance time, watch memories fade and be forgotten.
**Spec:** [SPEC.md](SPEC.md) (RFC-style, explicitly not an IETF document).
**Contract:** [CONTRACT.md](CONTRACT.md) is the binding implementation contract.

![Palace walk](docs/screenshots/demo.png)
![Walking and decay](docs/screenshots/palace-walk.gif)

> Research toy. Keyword overlap stands in for semantic embeddings; the
> palace is a metaphor with measurable consequences, not a claim about
> brains or language models.

## How it works

- **Placement.** A memory goes to the room whose keywords overlap it most
  (ties: lexicographically smallest room name). No overlap anywhere sends
  it to a lazily created `attic`. IDs are deterministic: `m1, m2, …`.
- **Walk retrieval.** Recall is a breadth-first walk from the best-overlap
  room, at most `max_steps` doors. Each memory found scores
  `overlap_fraction × strength × 0.7**distance`, so nearby, strong,
  on-topic memories win. Only rooms the agent may read are entered —
  permission walls are real walls. The walk reports rooms visited and how
  many memories were examined: retrieval cost is a first-class number.
- **Decay and forgetting.** Strength halves every `decay_half_life` ticks
  (default 100). Below `forget_threshold` (default 0.05) a memory is
  forgotten and removed. Rehearsing a memory strengthens it (+0.5), so
  what gets used survives and what doesn't, doesn't.
- **Sharing.** Rooms can be shared with other agents as `read` or `write`
  (write implies read). The palace owner can do everything. Placing into a
  room requires write; walking only enters readable rooms.

## Benchmark (real run, synthetic corpus)

`python3 bench/benchmark.py` — deterministic synthetic corpus (seed 1234,
labelled synthetic): 6 topic rooms, 240 memories, 60 queries with
ground-truth relevant ids. Palace walk (`max_steps=1`) vs a flat keyword
store scoring every memory, identical content and order. Full results in
[bench/results.json](bench/results.json).

| metric | palace walk | flat store |
|---|---:|---:|
| recall@5 | 0.921 | 0.921 |
| mean examined per query | **106.7** | 240.0 |
| recallable after decay* | 0.263 | 0.263 |
| relevant survival after decay* | 0.278 | 0.278 |

\* Every 3rd memory rehearsed once, then 450 ticks advanced: unrehearsed
memories decay 1.0 → ~0.044 and are forgotten; rehearsed ones
1.5 → ~0.066 and survive.

Honest reading: **the palace does not beat the flat store on recall — it
ties it while examining 2.25× fewer memories.** That is the actual claim:
locality buys retrieval cost, not accuracy, on a corpus where topics are
cleanly separable. Forgetting behaviour is identical by construction (same
decay rules both sides); what differs is that the palace's cost stays
bounded by neighbourhood size as the store grows, while the flat store
scores everything, forever. Messier corpora — overlapping topics, memories
that belong in two rooms, queries that start in the wrong wing — are where
the palace would pay for its walls, and this benchmark does not test that.

## Quickstart

```bash
git clone https://github.com/GeltraxGT/memory-palace.git
cd memory-palace
./bin/palace demo     # scripted walk + rehearsal + forgetting event
./bin/palace bench    # palace vs flat store, writes bench/results.json
python3 -m unittest discover -s tests
```

```python
from palace import Palace

p = Palace()
p.add_room("kitchen", keywords={"oven", "recipe", "garlic"}, adjacent=("library",))
p.add_room("library", keywords={"book", "shelf"})
p.place("garlic recipe for the oven")      # auto-placed in kitchen
result = p.walk("garlic oven")             # BFS from kitchen
print(result.visited, result.examined)     # rooms walked, memories scored
print([(h.memory.id, round(h.score, 3)) for h in result.hits])
p.rehearse("m1")
print(p.advance(450))                      # ids forgotten after decay
```

Python 3.10+, standard library only.

## Demo

`web/` is a self-contained in-browser simulation (labelled as such — it
re-implements the core rules in JavaScript, it is not the Python library
running live): 8-room floor plan, agent token walks BFS door to door,
memories light up with scores, a decay slider advances time until memories
are forgotten, rehearse and place-your-own-memory controls, keyboard
support and reduced-motion respected.

## Honest limits

- Keyword overlap is not semantics: synonyms don't match, polysemy
  misplaces, and placement quality is only as good as the room keywords.
- One room per memory. Real memories belong to several places at once;
  the attic collects everything the palace has no room for.
- The walk can miss: `max_steps` bounds cost by bounding reach, and a
  query that starts in the wrong wing never finds the right room.
- Decay is a single global half-life; importance, emotion and context
  don't modulate it. Rehearsal is manual.
- Permissions are room-level and cooperative — no authentication, no
  encryption, no defence against an agent that simply reads the store.
- Benchmark corpus is synthetic with cleanly separable topics; recall
  parity there does not promise parity on real traces.

## Future work

Multi-room placement with fractional membership, learned room keywords,
embedding-backed overlap behind the same walk protocol, per-memory
half-lives, palace merging between agents, and a messier benchmark corpus
with overlapping topics where the walls actually cost something.

MIT licence. Part of the crazy-concepts series: spec, working
implementation, honest benchmark — including the ties.
