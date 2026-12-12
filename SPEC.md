# Memory Palace Protocol — Specification

Status: Informational, project-local. This document is written in the style
of an RFC for readability, but it is **not an IETF RFC**, has no RFC number,
and has not been through any standards process. The binding implementation
contract for this repository is `CONTRACT.md`; where this specification and
the contract disagree, the contract wins and this document is the bug.

The key words MUST, MUST NOT, SHOULD, and MAY are used in their ordinary
engineering sense (required / forbidden / recommended / optional), in the
spirit of RFC 2119, without claiming IETF authority.

## Abstract

Memory Palace is a spatial memory protocol for software agents. Memories
are placed in rooms of a notional palace; retrieval is a bounded walk
through adjacent rooms rather than a scan of everything stored; memories
decay with time and are forgotten below a strength threshold unless
rehearsed; rooms can be shared with other agents under read/write
permissions. The protocol is a research toy: keyword overlap stands in for
semantic embeddings, and the palace is a metaphor with measurable
consequences, not a claim about brains or language models.

## 1. Introduction

Flat memory stores answer every query by scoring every memory. That is
simple and, for recall, hard to beat — but its cost grows with everything
ever stored, it has no notion of locality, and it forgets nothing unless
told to. The method of loci, the ancient mnemonic of placing things to be
remembered in rooms of an imagined building and retrieving them by walking
through it, suggests an alternative shape: organise memories spatially,
retrieve by visiting a neighbourhood, and let unvisited memories fade.

This specification defines that shape precisely enough to implement and
measure: palace structure (§2), placement (§3), walk retrieval (§4),
decay and forgetting (§5), sharing and permissions (§6), how the design is
benchmarked against a flat baseline (§7), security considerations (§8),
and honest limits (§9).

## 2. Palace structure

A palace consists of:

- **Rooms.** Each room has a unique name, a set of keywords describing what
  belongs there, and a set of adjacent rooms. Adjacency is symmetric: if
  room A lists B as adjacent, B is adjacent to A whether or not it says so.
  Naming an unknown room as adjacent creates it as an empty room. Creating
  a room whose name already exists is an error.
- **Memories.** Each memory has a deterministic id (`m1`, `m2`, … in
  placement order), its text, a keyword set, the room it sits in, an
  owner, a creation tick, a strength (starting at 1.0), and a rehearsal
  count.
- **An owner.** The palace has one owner agent who may do everything.
  Other agents act only through room shares (§6).

Keywords are the only representation of meaning. When not supplied
explicitly, a memory's keywords are derived from its text by tokenisation:
lowercase alphanumeric tokens with stopwords removed. There are no
embeddings, no vectors, and no learned similarity anywhere in the
protocol; two texts are "similar" exactly to the extent that they share
words.

Time is logical, not wall-clock. It advances only when the caller advances
it (§5), in ticks whose real-world duration is the caller's business.

## 3. Placement

Placing a memory assigns it to exactly one room:

- An explicit room MAY be named; it MUST exist, and the placing agent MUST
  hold write permission for it (§6).
- Otherwise placement is automatic: the room whose keywords overlap the
  memory's keywords most wins, ties broken by lexicographically smallest
  room name, so placement is deterministic for a given palace state.
- If no room overlaps at all, the memory goes to a lazily created `attic`
  room. The attic has no adjacency unless the caller adds some, so attic
  memories are reachable only by starting a walk there. This is
  intentional: unclassifiable memories are stored, not dropped, but they
  do not pollute neighbourhoods they do not belong to.

Placement never moves existing memories. Reorganising a palace (splitting
a crowded room, re-homing the attic) is out of scope for this version.

## 4. Walk retrieval

Retrieval is a walk, not a scan:

1. The walk starts in a named room, or by default in the room whose
   keywords overlap the query most (ties: lexicographically smallest), or
   the lexicographically first room if nothing overlaps.
2. It expands breadth-first through adjacent rooms, up to `max_steps`
   edges from the start. Rooms the walking agent may not read are never
   entered, and therefore also block passage: a private room is a wall,
   not a window.
3. Every memory in every entered room is scored:

       score = overlap_fraction × strength × 0.7^distance

   where `overlap_fraction = |query ∩ memory.keywords| / |query|` (0 for
   an empty query) and `distance` is the BFS distance of the memory's room
   from the start room. Zero-score memories are excluded.
4. Results are the top `top_k` hits, ordered by score descending, then id
   ascending. Each hit reports its memory, score, distance, and the path
   of rooms walked to reach it. The result also reports the rooms visited
   (in BFS order) and how many memories were examined — the retrieval
   cost, which is the quantity the palace exists to bound.

Walking MUST NOT mutate strength. Retrieval is observation; only explicit
rehearsal (§5) strengthens a memory. (A variant where successful recall
rehearses automatically is plausible future work, but it would make
benchmarks order-dependent, so this version forbids it.)

The distance penalty `0.7^distance` means a perfect match two rooms away
scores below a perfect match in the start room, and a weak match nearby
can outrank a strong match far away. Locality is a ranking signal, not
just a cost bound. `max_steps` trades recall against examined count
directly: at `max_steps = 0` only the start room is searched; large
enough, the walk degenerates into a flat scan with a distance penalty.

## 5. Decay, rehearsal, and forgetting

- **Decay.** Advancing time by `t` ticks multiplies every memory's
  strength by `0.5^(t / half_life)`, with a default half-life of 100
  ticks. Negative advances are an error; time does not run backwards.
- **Forgetting.** After decay, any memory whose strength falls below the
  forget threshold (default 0.05) is removed, permanently. The ids of
  forgotten memories are returned, sorted, so callers can log or archive
  them; the protocol itself keeps no tombstones.
- **Rehearsal.** Rehearsing a memory adds to its strength (default +0.5)
  and increments its rehearsal count. Rehearsal is the only defence
  against forgetting, and it is deliberately manual: what an agent
  bothers to rehearse is what it keeps.

With the defaults, an unrehearsed memory survives roughly 430 ticks
(1.0 → below 0.05); one rehearsal extends that by about 58 ticks. These
are consequences of the constants, stated so implementers can sanity-check
their arithmetic, not tuned values with empirical backing.

## 6. Sharing and permissions

Permissions are room-level. The palace owner can do everything. Any other
agent's access comes from shares: `share(room, agent, permission)` with
permission `read` or `write`.

- **Write** permits placing memories into the room, and implies read.
- **Read** permits a walk to enter the room and score its memories.
- An agent with neither cannot enter the room during a walk, cannot place
  into it, and — because unreadable rooms block BFS passage — cannot reach
  rooms beyond it either.
- Sharing an unknown room is an error; an unknown permission string is an
  error. There is no unshare operation in this version, no per-memory
  permissions, and no delegation: a share grants exactly what it says, to
  exactly the named agent.

Memory ownership is recorded but, in this version, confers no rights
beyond the room rules above. Two agents sharing a room see each other's
memories there.

## 7. Benchmark methodology

Claims about the palace are measured against a flat baseline, never
asserted from the metaphor. The benchmark (`bench/`) compares:

- **FlatStore**, a baseline with the same placement ids, decay, rehearsal,
  and forgetting rules, but no rooms: search scores every memory by
  overlap fraction alone, so examined always equals the number stored.
- **A synthetic corpus**: six topic rooms in a chain, memories generated
  from disjoint per-topic keyword pools with one noise keyword each, and
  queries derived from target memories with mechanically defined
  ground-truth relevance (share ≥ 2 keywords with the query). The corpus
  is seeded and deterministic, and is labelled synthetic wherever it is
  used. It is not sampled from real agent traces or real text.
- **Metrics**: recall@5 against ground truth; mean examined per query
  (retrieval cost); and forgetting behaviour — after rehearsing a fixed
  subset and advancing time past the unrehearsed survival horizon, the
  fraction of relevant memories still recallable in the top 5.

The palace is placed automatically (no explicit rooms) and walked with a
bounded `max_steps`, because placement quality and bounded cost are the
things being measured. Results are written to `bench/results.json` only
by a run against a real palace implementation; if the core is unavailable
the benchmark exits with a distinct code and writes nothing. No number in
this specification comes from a benchmark run, and no benchmark number
should be quoted without its corpus parameters.

## 8. Security considerations

This is an in-process data structure, not a network protocol; it has no
authentication, encryption, or transport. The permission model assumes
agent identities are established by the embedding system and cannot be
forged by callers. Within that assumption:

- **Confidentiality is room-granular.** Anything placed in a shared room
  is readable by every agent with read access to that room, including its
  text. Do not place secrets in shared rooms.
- **Existence leaks through structure.** An agent that cannot read a room
  still learns that the room exists if it is adjacent to a readable room,
  and can infer crowding from examined counts in neighbouring walks.
  Deployments that care should treat room names and topology as
  non-secret, or keep private palaces per agent.
- **Placement is a write primitive.** An agent with write access to a room
  can flood it with keyword-stuffed memories to dominate walks through
  that room. The protocol has no rate limits, quotas, or provenance
  checks; the embedding system must supply them if agents are adversarial.
- **Forgetting is destruction.** Decay deletes memories with no recovery.
  Callers that need audit trails must record forgotten ids (returned by
  advance) and archive content themselves before it decays.
- **Determinism cuts both ways.** Identical inputs give identical ids,
  placement, and rankings, which aids testing and reproducibility — and
  means an attacker who knows the corpus can predict exactly what a walk
  will surface.

## 9. Honest limits

- **Keyword overlap is not semantics.** Synonyms do not match ("sofa" ≠
  "couch"), negation is invisible, and word order is discarded. Real
  embedding retrieval would change every quantitative result; this
  protocol measures spatial organisation, not understanding.
- **The metaphor bounds the design.** Rooms, adjacency, and walking are
  borrowed from a mnemonic technique for humans. Nothing here models
  hippocampal indexing, consolidation, sleep, or any other neuroscience,
  and no claim about brains or LLM internals is made or implied.
- **Locality helps only if topics cluster.** If relevant memories are
  uniformly scattered, a bounded walk misses most of them and the flat
  store wins on recall at equal cost. The synthetic corpus has clean
  topic clusters by construction; real agent memory may not.
- **Decay is uniform and dumb.** All memories decay at the same rate
  regardless of importance, recency of use, or emotional salience —
  because the protocol has no signal for any of those. Rehearsal is
  manual, so an agent that never rehearses forgets everything on the
  same schedule.
- **Scale is untested.** The reference design is in-memory, single-process,
  and deterministic. Persistence, concurrency, indexing for very large
  rooms, and multi-palace federation are all out of scope.
- **Permissions are coarse.** Room-level read/write with no revocation,
  no per-memory ACLs, and no delegation is enough to demonstrate sharing,
  not enough to run a multi-tenant service on.

## 10. References

- `CONTRACT.md` in this repository — the binding implementation contract.
- `bench/corpus.py`, `bench/flatstore.py`, `bench/benchmark.py` — corpus,
  baseline, and benchmark described in §7.
- RFC 2119, "Key words for use in RFCs to Indicate Requirement Levels" —
  cited for terminology spirit only; this document is not an IETF RFC.
