# Memory Palace — binding contract

Spatial memory protocol for agents. Python stdlib only. Deterministic.
Research toy: keyword overlap stands in for embeddings; the palace is a
metaphor with measurable consequences, not a claim about brains or LLMs.

## Core API (`palace/` package, Slice A)

- `Memory` dataclass: `id, text, keywords (frozenset), room, owner,
  created_tick, strength (float, starts 1.0), rehearsals`.
- `Room` dataclass: `name, keywords (frozenset), adjacent (tuple of names)`.
- `Palace(decay_half_life=100.0, forget_threshold=0.05)`:
  - `add_room(name, keywords=(), adjacent=())` — adjacency is symmetric;
    unknown adjacent names are created as empty rooms. Duplicate room name
    raises `ValueError`.
  - `place(text, keywords=None, room=None, owner="agent", tick=0) -> Memory`
    — keywords default to tokenised text (lowercase alphanumeric, stopwords
    removed). Explicit `room` must exist. Auto-placement picks the room with
    highest keyword overlap (ties: lexicographically smallest name); if no
    room overlaps, places in a lazily created `attic` room. IDs are
    deterministic: `m1, m2, ...` in placement order.
  - `walk(query, start=None, max_steps=3, top_k=5, agent="agent") ->
    WalkResult` — BFS from `start` (default: best-overlap room, else first
    room lexicographically) up to `max_steps` edges. Only rooms the agent may
    read are entered. Score per memory:
    `overlap_fraction * strength * 0.7**distance`, where overlap_fraction is
    |query ∩ memory.keywords| / |query| (0 if query empty). Zero-score
    memories are excluded. `WalkResult` has `hits` (list of
    `Hit(memory, score, distance, path)` sorted score desc, then id asc),
    `visited` (room names in BFS order), `examined` (count of memories
    scored). Walking does not mutate strength.
  - `rehearse(memory_id, amount=0.5)` — strength += amount, rehearsals += 1;
    unknown id raises `KeyError`.
  - `advance(ticks)` — every memory strength *= 0.5**(ticks/half_life);
    memories below `forget_threshold` are forgotten (removed) and their ids
    returned sorted. Negative ticks raise `ValueError`.
  - Permissions: owner of a room's memories... room-level: `share(room,
    agent, permission)` where permission in {"read","write"}; the palace
    owner (constructor arg `owner="agent"`) can do everything. `place` into
    a room requires write (owner or shared write); `walk` only enters rooms
    readable by the agent (owner, or shared read/write). `can_read(room,
    agent)`, `can_write(room, agent)` helpers. Sharing unknown room raises
    `KeyError`; bad permission raises `ValueError`.
  - `memories()` returns list sorted by id; `rooms()` sorted by name.
- `tokenize(text) -> frozenset` exported.

## Benchmark + CLI (Slice B)

- `bench/flatstore.py`: `FlatStore` — flat keyword store baseline:
  `place(text, keywords=None)`, `search(query, top_k=5)` scoring every
  memory (overlap_fraction, tie id asc), `examined` = all memories,
  `advance(ticks)` with same decay/forget rules, `rehearse(id)`.
- `bench/corpus.py`: deterministic synthetic corpus (seeded): topic rooms
  (e.g. kitchen, library, garden, workshop, harbour, observatory) each with
  topic keywords; memories generated per topic; queries with known relevant
  memory ids (ground truth). Labelled synthetic.
- `bench/benchmark.py`: compares Palace walk vs FlatStore on identical
  corpus: recall@5, mean examined (retrieval cost), and forgetting behaviour
  (after advancing ticks with some memories rehearsed: fraction of relevant
  memories still recallable). Writes `bench/results.json` when run.
  If `palace` core is unavailable, exits 2 with a clear message (integration
  runs it after Slice A merges; never fabricate results).
- `bin/palace` CLI: `demo|bench`, exit codes 0/2/1. `demo` runs a small
  scripted palace walk and prints rooms visited + hits + a forgetting event.
- `SPEC.md`: RFC-style (explicitly not IETF): palace structure, placement,
  walk retrieval, decay/forgetting, sharing/permissions, security
  considerations, honest limits (toy keyword embeddings, metaphor bounds).

## Demo (Slice C)

- `web/index.html`, `web/palace.js`, `web/style.css`: self-contained, zero
  external resources. Rooms as a floor plan, agent token walks BFS room to
  room for a chosen query, memories light up with scores, decay slider
  advances time and memories fade/forget, rehearse button. Loading state
  first, keyboard support, reduced-motion respected, status in words not
  colour alone, honestly labelled in-browser simulation mirroring core rules.
- Root `index.html` redirects to `web/`.
- `tests/test_demo.py`: files exist, no external URLs, simulation label and
  loading state present.

## Rules for all slices

- Python 3.10 + 3.12, stdlib only, `python3 -m unittest discover -s tests`.
- Tests must pass on the slice branch alone (Slice B benchmark main may exit 2
  without core; its tests must not require core).
- No fabricated benchmark numbers anywhere. No credentials. MIT.
