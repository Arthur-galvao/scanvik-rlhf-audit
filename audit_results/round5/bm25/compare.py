"""Compare public BM25 search, including result creation. Run outside subprocess guard."""
import argparse
import gc
import json
import platform
import random
import statistics
import subprocess
import time
from pathlib import Path

from retrieval.bm25 import BM25Index
from retrieval.schemas import RetrievalDocument


def baseline(ref):
    blob = subprocess.check_output(["git", "rev-parse", "--verify", "--end-of-options", f"{ref}:retrieval/bm25.py"], text=True).strip()
    if blob != "5338d2db68934b2b54dd5f592472656509c1e645":
        raise ValueError("This reference does not contain the reviewed BM25 baseline")
    source = subprocess.check_output(["git", "cat-file", "blob", blob], text=True)
    ns = {}
    exec(compile(source, "<pinned-baseline-bm25>", "exec"), ns)
    return ns["BM25Index"]


def corpus(n, seed):
    rng = random.Random(seed)
    docs = []
    for i in range(n):
        words = ["common"] * rng.randint(1, 5)
        words += ["item" + str(rng.randrange(36)) for _ in range(rng.randint(8, 30))]
        if i % 97 == 0:
            words.append("rare")
        docs.append(RetrievalDocument(f"id-{i}", " ".join(words), {"ordinal": i}, f"urn:doc:{i}"))
    return docs


def fingerprint(result):
    return [(r.doc_id, r.score.hex(), r.rank, r.text, tuple(r.metadata.items()),
             r.url, tuple((k, v.hex()) for k, v in r.sub_scores.items())) for r in result]


def timed(call, loops):
    start = time.perf_counter_ns()
    for _ in range(loops):
        call()
    return (time.perf_counter_ns() - start) / loops / 1000


def measure(old, new, n, query, k, loops):
    a = lambda: old.search(query, k)
    b = lambda: new.search(query, k)
    assert fingerprint(a()) == fingerprint(b())
    for _ in range(3):
        a(); b()
    samples = []
    for i in range(20):
        if i % 2 == 0:
            x = timed(a, loops); y = timed(b, loops)
        else:
            y = timed(b, loops); x = timed(a, loops)
        samples.append([x, y])
    xs, ys = zip(*samples)
    deltas = [100 * (1-y/x) for x, y in samples]
    return dict(n=n, query=query, k=k, loops=loops, baseline_us=statistics.median(xs),
                candidate_us=statistics.median(ys), improvement_pct=statistics.median(deltas),
                paired_quartiles_pct=statistics.quantiles(deltas,n=4,method="inclusive"),
                candidate_faster_pairs=sum(y < x for x,y in samples), pairs_us=samples)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--base", required=True)
    p.add_argument("--out", required=True)
    args=p.parse_args()
    oldcls = baseline(args.base)
    results = []
    checks = 0
    for n in (128, 2048, 8192):
        docs=corpus(n, 155)
        old=oldcls(); new=BM25Index()
        for idx in (old,new):
            idx.add_documents(docs)
        for q in ("common", "item1 item2", "rare", "unmatched", "common common item0", ""):
            for k in (0,1,5,10,n,n+1,-1):
                assert fingerprint(old.search(q,k)) == fingerprint(new.search(q,k)); checks += 1
        for q,k in (("common",10),("item1 item2",10),("rare",10),("unmatched",10),("common",n)):
            # Short enough for local reproduction, long enough to reduce clock quantization.
            loops = min(50, max(2, 12000 // n)) if q != "unmatched" else 100
            results.append(measure(old,new,n,q,k,loops))
    data=dict(python=platform.python_version(),baseline=args.base,
              differential_cases=checks,benchmark="whole BM25Index.search incl result objects; microseconds",
              gc_enabled=gc.isenabled(),cases=results)
    Path(args.out).write_text(json.dumps(data,indent=2)+"\n")
    for row in results:
        print(row["n"],row["query"],row["k"],*(round(row[f],2) for f in
              ("baseline_us","candidate_us","improvement_pct")),row["candidate_faster_pairs"])
    print("differential cases:",checks)


if __name__=="__main__":
    main()
