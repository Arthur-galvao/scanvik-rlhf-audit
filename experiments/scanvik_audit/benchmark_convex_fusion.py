"""A/B benchmark of the actual baseline and candidate convex fusion code.

Pass a local baseline ref; no network or models. Compare exact complete
SearchResult objects before timing. Report only fusion microbenchmark.
"""
import argparse
import json
import random
import statistics
import subprocess
import time
import types

from retrieval import HybridRetriever, RetrievalDocument, SearchResult


class DummyIndex:
    pass


def baseline_class(ref):
    text = subprocess.check_output(["git","show",f"{ref}:retrieval/hybrid.py"], text=True)
    module = types.ModuleType("baseline_hybrid")
    exec(compile(text,"<baseline_hybrid>","exec"),module.__dict__)
    return module.HybridRetriever


def build_case(base_class, sparse_size, dense_size, top_k, alpha, seed, spread=1.0):
    rng = random.Random(seed)
    overlap = min(sparse_size, dense_size)//2
    sparse_names = list(range(sparse_size))
    dense_names = list(range(sparse_size-overlap,sparse_size-overlap+dense_size))
    sparse = [SearchResult(str(i),rng.randint(0,100)/16*spread,"synthetic",rank=j+1) for j,i in enumerate(sparse_names)]
    dense = [SearchResult(str(i),rng.randint(-16,16)/16*spread,"synthetic",rank=j+1) for j,i in enumerate(dense_names)]
    # Fusion receives input ranked by each index; correct ranks make fixture representative.
    for results in (sparse,dense):
        results.sort(key=lambda res:res.score,reverse=True)
        for j,res in enumerate(results,1):
            res.rank=j
    documents={str(i):RetrievalDocument(str(i),"synthetic",metadata={"i":i},url=f"https://example.invalid/items/{i}")
               for i in set(sparse_names+dense_names)}
    a=base_class(bm25_index=DummyIndex(),dense_index=DummyIndex())
    b=HybridRetriever(bm25_index=DummyIndex(),dense_index=DummyIndex())
    a.documents=documents
    b.documents=documents
    return (
        lambda:a._fuse_convex(sparse,dense,top_k,alpha),
        lambda:b._fuse_convex(sparse,dense,top_k,alpha)
    )


def assert_same(a,b):
    lhs,rhs=a(),b()
    assert lhs==rhs
    # Check score bit representations including signed zero, and dictionary
    # key order as well as complete public dataclass field equality.
    signature=lambda hits:[(h.score.hex(),tuple((k,float(v).hex()) for k,v in h.sub_scores.items())) for h in hits]
    assert signature(lhs)==signature(rhs)


def run_timed(callback,loops):
    t=time.perf_counter_ns()
    for _ in range(loops):
        callback()
    return (time.perf_counter_ns()-t)/loops/1e3  # microseconds/call


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--base",required=True)
    args=parser.parse_args()
    base=baseline_class(args.base)
    rng=random.Random(51727)
    # Include explicit edge fixtures in addition to deterministic generated ones.
    cases=[
        (0,0,0,0.0,300,1.0),
        (0,20,40,1.0,301,1.0),
        (20,0,40,0.0,302,1.0),
        (0,20,40,0.0,303,1.0),
        (20,0,40,1.0,304,1.0),
        (4,4,10,-0.0,305,0.0),
        (4,4,10,0.5,306,0.0),
        (20,20,0,0.5,307,1.0),
        (20,20,5,0.5,308,1e-14),
        (20,20,5,0.5,309,1e-11),
    ]
    for i in range(240):
        n,m=rng.randint(0,160),rng.randint(0,160)
        top_k=rng.randint(0,30)
        alpha=rng.choice([0.0,2.0**-52,0.125,0.5,0.625,1.0-2.0**-52,1.0])
        cases.append((n,m,top_k,alpha,i,rng.choice([1.0,1.0,1e-14,1e-10])))
    for case in cases:
        a,b=build_case(base,*case)
        assert_same(a,b)
    print(json.dumps({"exact_full_result_parity_cases":len(cases),
                      "columns":["sparse_size","dense_size","top_k","alpha","seed","spread"],
                      "fixtures":cases}))
    for n,k,loops in [(20,5,1000),(80,20,500),(400,100,100)]:
        a,b=build_case(base,n,n,k,0.5,26)
        assert_same(a,b)
        for _ in range(100):
            a();b()
        samples_a=[];samples_b=[]
        for i in range(15):
            if i%2==0:
                x=run_timed(a,loops);y=run_timed(b,loops)
            else:
                y=run_timed(b,loops);x=run_timed(a,loops)
            samples_a.append(x);samples_b.append(y)
        median_a=statistics.median(samples_a);median_b=statistics.median(samples_b)
        ratio=[y/x for x,y in zip(samples_a,samples_b)]
        quartiles=lambda x:statistics.quantiles(x,n=4,method="inclusive")
        print(json.dumps({"pool_per_source":n,"top_k":k,"pairs":15,"loops_per_sample":loops,
                          "median_a_us":median_a,"median_b_us":median_b,
                          "a_q1_q3_us":[quartiles(samples_a)[0],quartiles(samples_a)[2]],
                          "b_q1_q3_us":[quartiles(samples_b)[0],quartiles(samples_b)[2]],
                          "median_paired_b_over_a":statistics.median(ratio),
                          "ratio_q1_q3":[quartiles(ratio)[0],quartiles(ratio)[2]],
                          "median_paired_pct_reduction":statistics.median([(1-r)*100 for r in ratio]),
                          "a_samples_us":samples_a,"b_samples_us":samples_b}))


if __name__=="__main__":
    main()
