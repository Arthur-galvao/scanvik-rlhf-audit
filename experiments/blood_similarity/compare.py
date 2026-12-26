"""Isolated adapter and paired benchmark; no change to deployed scorer or index."""
import argparse
from array import array
from ctypes import PyDLL, c_void_p, c_size_t, c_uint64, c_int32
from itertools import product
import json
from pathlib import Path
from random import Random
from statistics import median
import sys
from time import perf_counter_ns

from curation.minhash_lsh import MinHashLSH

BASE = MinHashLSH.jaccard_similarity

def bench(a, b, calls, pairs=15):
    fns = [a, b]
    assert a() == b()
    for f in fns:
        for _ in range(min(calls, 16)):
            f()
    samples = [[], []]
    for r in range(pairs):
        for side in ((0, 1) if r % 2 == 0 else (1, 0)):
            f = fns[side]
            t = perf_counter_ns()
            for _ in range(calls): f()
            samples[side].append((perf_counter_ns() - t) / calls)
    return {"calls_per_arm": calls, "paired_repetitions": pairs,
            "python_ns": samples[0], "blood_ns": samples[1],
            "python_median_ns": median(samples[0]), "blood_median_ns": median(samples[1]),
            "median_paired_speedup": median(x/y for x,y in zip(*samples))}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("library", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--seed", type=int, default=321)
    args = ap.parse_args()
    rng = Random(args.seed)
    lib = PyDLL(str(args.library.resolve()))  # GIL retained for these short calls
    eq = lib.similarity_equal_count
    eq.argtypes = [c_void_p, c_size_t, c_void_p, c_size_t]
    eq.restype = c_uint64
    trap = lib.blood_last_trap_code
    trap.argtypes, trap.restype = [], c_int32
    lib.blood_thread_enter.argtypes, lib.blood_thread_enter.restype = [], c_int32
    lib.blood_thread_leave.argtypes, lib.blood_thread_leave.restype = [], None
    if lib.blood_thread_enter() != 0: raise RuntimeError("Blood thread registration failed")
    assert array('Q').itemsize == 8

    def score_packed(a, b):
        if len(a) != len(b) or not a: return 0.0
        aptr, an = a.buffer_info()
        bptr, bn = b.buffer_info()
        v = eq(aptr, an, bptr, bn)
        if trap() != 0: raise RuntimeError("Blood scorer returned trap")
        return v / float(an)

    def score_lists(a, b):
        if len(a) != len(b) or not a: return 0.0
        try: ap, bp = array('Q', a), array('Q', b)
        except (OverflowError, TypeError): return BASE(a, b)
        return score_packed(ap, bp)

    cases = []
    for n in range(1, 6):
        rows = list(product(range(2), repeat=n))
        cases.extend((a, b) for a in rows for b in rows)
    for _ in range(300):
        n = rng.choice([1, 2, 32, 128, 512])
        a = [rng.getrandbits(64) for _ in range(n)]
        b = [x if rng.randrange(2) else rng.getrandbits(64) for x in a]
        cases.append((a, b))
    cases += [([], []), ([0], []), ([], [1]), ([0], [0, 1]),
              ([0, 2**64-1], [0, 2**64-1]), ([-1], [-1]), ([2**120], [2**120])]
    for a, b in cases:
        assert score_lists(a,b).hex() == BASE(a,b).hex()
    # Exercise native early exits directly, not just through adapter guards.
    empty, one = array('Q'), array('Q',[1])
    assert eq(*empty.buffer_info(),*empty.buffer_info()) == 0 and trap() == 0
    assert eq(*one.buffer_info(),*empty.buffer_info()) == 0 and trap() == 0

    results = {}
    for n in [32, 128, 512, 4096]:
        a = [rng.getrandbits(61) for _ in range(n)]
        b = [int(str(x)) if i % 4 else rng.getrandbits(61) for i,x in enumerate(a)]
        pa, pb = array('Q', a), array('Q', b)
        calls = max(64, int(130000/n))
        results[f"lists_n{n}"] = bench(lambda:BASE(a,b), lambda:score_lists(a,b), calls)
        results[f"prepacked_n{n}"] = bench(lambda:BASE(a,b), lambda:score_packed(pa,pb), calls)

    class PilotIndex(MinHashLSH):
        jaccard_similarity = staticmethod(score_lists)
    for num, kind in [(1, "sparse"), (128, "sparse"), (128, "dense"),(512,"dense"), (512, "exact-first")]:
        query = [rng.getrandbits(61) for _ in range(128)]
        base, pilot = MinHashLSH(), PilotIndex()
        for i in range(num):
            k = 128 if kind == "exact-first" and i == 0 else (0 if kind == "sparse" and i else 96 + (i%30))
            doc = [int(str(v)) if j<k else rng.getrandbits(61) for j,v in enumerate(query)]
            for idx in (base,pilot): idx.index(f'd{i:05d}', doc)
        assert base.query_candidates(query) == pilot.query_candidates(query)
        key = f"is_duplicate_{kind}_{num}"
        results[key] = bench(lambda:base.is_duplicate(query),lambda:pilot.is_duplicate(query),max(4,512//num))
        results[key]["candidate_count"] = len(base.query_candidates(query))
        results[key]["decision_score_id"] = base.is_duplicate(query)
    payload = {"seed":args.seed, "python": sys.version.split()[0],
               "float_hex_parity_cases":len(cases), "native_guard_cases":2, "cases":results}
    args.output.write_text(json.dumps(payload,indent=2)+'\n')
    print(f"exact={len(cases)}, native guards=2")
    for key,d in results.items():
        print(key, f"python={d['python_median_ns']:.1f}ns blood={d['blood_median_ns']:.1f}ns paired={d['median_paired_speedup']:.3f}x")
    lib.blood_thread_leave()

if __name__=="__main__": main()
