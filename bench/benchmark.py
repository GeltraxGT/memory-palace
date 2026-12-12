"""Palace walk vs FlatStore benchmark on the synthetic corpus.

Compares, on identical corpus content inserted in identical order:

- recall@5: fraction of ground-truth relevant memories in the top 5 hits,
  averaged over queries;
- mean examined: memories scored per query (retrieval cost). FlatStore
  always examines everything; the palace walk examines only the rooms it
  enters (bounded by ``max_steps``);
- forgetting behaviour: a deterministic subset of memories is rehearsed
  once, time advances far enough that unrehearsed memories fall below the
  forget threshold while rehearsed ones survive, and queries are re-run.
  Reported as the fraction of relevant memories still recallable (in the
  top 5 after decay), plus the relevant-memory survival fraction.

The corpus is synthetic (see bench/corpus.py); numbers produced here
describe retrieval mechanics under those stated conditions only.

If the palace core (Slice A) is not importable, this module exits 2 with a
clear message and writes nothing. It never fabricates results: results.json
is written only from a run against a real palace implementation.

Run:  python3 -m bench.benchmark   (or: bin/palace bench)
Exit codes: 0 success, 2 palace core unavailable, 1 other error.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

if __package__ in (None, ""):  # run as a plain script: bench/benchmark.py
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from bench.corpus import DEFAULT_SEED, generate_corpus
    from bench.flatstore import FlatStore
else:
    from .corpus import DEFAULT_SEED, generate_corpus
    from .flatstore import FlatStore

TOP_K = 5
MAX_STEPS = 1  # bounded walk: start room + immediate neighbours
DECAY_TICKS = 450.0  # half-life 100: unrehearsed 1.0 -> ~0.044 (forgotten,
# threshold 0.05); rehearsed once 1.5 -> ~0.066 (survives)
REHEARSE_EVERY = 3  # rehearse memories whose numeric id is a multiple of 3
RESULTS_PATH = Path(__file__).resolve().parent / "results.json"


class CoreUnavailable(Exception):
    """Raised when the palace core package cannot be imported."""


def load_palace_class():
    """Import Palace from the core package, or raise CoreUnavailable."""
    try:
        from palace import Palace

        return Palace
    except ImportError:
        pass
    for module_name in ("palace.palace", "palace.core"):
        try:
            module = __import__(module_name, fromlist=["Palace"])
            return module.Palace
        except (ImportError, AttributeError):
            continue
    raise CoreUnavailable(
        "palace core is not available (no importable `palace` package with "
        "a Palace class). The benchmark runs after Slice A merges; "
        "refusing to fabricate results."
    )


def recall_at_k(hit_ids, relevant_ids) -> float:
    """|hits & relevant| / |relevant|; 0.0 when nothing is relevant."""
    if not relevant_ids:
        return 0.0
    return len(set(hit_ids) & set(relevant_ids)) / len(relevant_ids)


def _build_palace(palace_cls, corpus):
    palace = palace_cls()
    added = set()
    for room in corpus.rooms:
        # Only name already-added rooms as adjacent: naming an unknown room
        # auto-creates it empty, and re-adding it later would raise
        # ValueError (duplicate) before its keywords could be set. Adjacency
        # is symmetric, so naming the previous neighbour builds the chain.
        palace.add_room(
            room.name,
            keywords=room.keywords,
            adjacent=tuple(n for n in room.adjacent if n in added),
        )
        added.add(room.name)
    for memory in corpus.memories:
        # Auto-placement (room=None): placement is part of what is measured.
        palace.place(memory.text, keywords=memory.keywords)
    return palace


def _build_flat(corpus):
    flat = FlatStore()
    for memory in corpus.memories:
        flat.place(memory.text, keywords=memory.keywords)
    return flat


def _palace_query(palace, query):
    """Walk for one query; returns (hit_ids, examined).

    The contract defines overlap over a query keyword set, so a frozenset
    is passed first; a core that tokenises raw text instead raises
    TypeError/AttributeError on a frozenset and is retried with text.
    """
    try:
        result = palace.walk(query.keywords, max_steps=MAX_STEPS, top_k=TOP_K)
    except (TypeError, AttributeError):
        result = palace.walk(
            " ".join(sorted(query.keywords)), max_steps=MAX_STEPS, top_k=TOP_K
        )
    return [hit.memory.id for hit in result.hits], result.examined


def _flat_query(flat, query):
    hits = flat.search(query.keywords, top_k=TOP_K)
    return [hit.memory.id for hit in hits], flat.examined


def _retrieval_metrics(corpus, query_fn, store) -> dict:
    recalls, examined = [], []
    for query in corpus.queries:
        hit_ids, count = query_fn(store, query)
        recalls.append(recall_at_k(hit_ids, query.relevant_ids))
        examined.append(count)
    return {
        "recall_at_5": sum(recalls) / len(recalls),
        "mean_examined": sum(examined) / len(examined),
    }


def _forgetting_metrics(corpus, query_fn, store, surviving_ids) -> dict:
    """Re-run queries after decay; how much relevance is still recallable?"""
    recalls = []
    relevant_total = 0
    relevant_survived = 0
    for query in corpus.queries:
        hit_ids, _ = query_fn(store, query)
        recalls.append(recall_at_k(hit_ids, query.relevant_ids))
        relevant_total += len(query.relevant_ids)
        relevant_survived += len(set(query.relevant_ids) & surviving_ids)
    return {
        "recallable_fraction_after_decay": sum(recalls) / len(recalls),
        "relevant_survival_fraction": (
            relevant_survived / relevant_total if relevant_total else 0.0
        ),
    }


def _rehearsed_ids(corpus):
    return [
        m.id for m in corpus.memories if int(m.id[1:]) % REHEARSE_EVERY == 0
    ]


def run_benchmark(palace_cls, seed: int = DEFAULT_SEED) -> dict:
    """Run the full comparison against a real Palace class. Pure: no I/O."""
    corpus = generate_corpus(seed)

    palace = _build_palace(palace_cls, corpus)
    flat = _build_flat(corpus)
    palace_retrieval = _retrieval_metrics(corpus, _palace_query, palace)
    flat_retrieval = _retrieval_metrics(corpus, _flat_query, flat)

    # Forgetting: fresh stores, rehearse a fixed subset, advance time.
    palace = _build_palace(palace_cls, corpus)
    flat = _build_flat(corpus)
    for memory_id in _rehearsed_ids(corpus):
        palace.rehearse(memory_id)
        flat.rehearse(memory_id)
    palace_forgotten = palace.advance(DECAY_TICKS)
    flat_forgotten = flat.advance(DECAY_TICKS)
    all_ids = {m.id for m in corpus.memories}
    palace_forgetting = _forgetting_metrics(
        corpus, _palace_query, palace, all_ids - set(palace_forgotten)
    )
    flat_forgetting = _forgetting_metrics(
        corpus, _flat_query, flat, all_ids - set(flat_forgotten)
    )

    return {
        "synthetic": True,
        "corpus": {
            "label": corpus.label,
            "seed": corpus.seed,
            "rooms": len(corpus.rooms),
            "memories": len(corpus.memories),
            "queries": len(corpus.queries),
        },
        "parameters": {
            "top_k": TOP_K,
            "walk_max_steps": MAX_STEPS,
            "decay_ticks": DECAY_TICKS,
            "rehearsed_every_nth_memory": REHEARSE_EVERY,
        },
        "palace": {**palace_retrieval, "forgetting": palace_forgetting},
        "flatstore": {**flat_retrieval, "forgetting": flat_forgetting},
    }


def main(argv=None, palace_cls=None, results_path=RESULTS_PATH) -> int:
    if palace_cls is None:
        try:
            palace_cls = load_palace_class()
        except CoreUnavailable as exc:
            print(f"benchmark: {exc}", file=sys.stderr)
            return 2
    try:
        results = run_benchmark(palace_cls)
    except Exception as exc:  # core present but misbehaving: report, exit 1
        print(f"benchmark: error while running against palace core: {exc}",
              file=sys.stderr)
        return 1
    Path(results_path).write_text(json.dumps(results, indent=2) + "\n")
    palace, flat = results["palace"], results["flatstore"]
    print("Memory Palace benchmark (synthetic corpus, "
          f"seed {results['corpus']['seed']})")
    print(f"  corpus: {results['corpus']['memories']} memories, "
          f"{results['corpus']['queries']} queries, "
          f"{results['corpus']['rooms']} rooms")
    print(f"  palace walk : recall@5={palace['recall_at_5']:.3f} "
          f"mean_examined={palace['mean_examined']:.1f} "
          f"recallable_after_decay="
          f"{palace['forgetting']['recallable_fraction_after_decay']:.3f}")
    print(f"  flat store  : recall@5={flat['recall_at_5']:.3f} "
          f"mean_examined={flat['mean_examined']:.1f} "
          f"recallable_after_decay="
          f"{flat['forgetting']['recallable_fraction_after_decay']:.3f}")
    print(f"  wrote {results_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
