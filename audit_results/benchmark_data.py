"""Local synthetic measurements: equivalent full char vocabulary construction and required LSH argmax."""
from importlib.util import spec_from_file_location, module_from_spec
from pathlib import Path
from time import perf_counter_ns
from statistics import median, quantiles
import gc
import itertools
import json
import random
import sys
import tracemalloc

ROOT=Path(__file__).parent
def load(name,path):
    spec=spec_from_file_location(name,path)
    mod=module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
CharTokenizer=load("tokenizer",ROOT/"repo/training/m1_bigram/tokenizer.py").CharTokenizer
OldLSH=load("base_lsh",ROOT/"baseline-native/curation/minhash_lsh.py").MinHashLSH
NewLSH=load("new_lsh",ROOT/"repo/curation/minhash_lsh.py").MinHashLSH

def measure(fns,repeats=11,batch=1):
    # Two unmeasured warmups; AB/BA alternation controls first/second order.
    for _ in range(2):
        for f in fns.values():
            f()
    samples={name:[] for name in fns}
    for rep in range(repeats):
        keys=list(fns) if rep%2==0 else list(reversed(fns))
        for key in keys:
            start=perf_counter_ns()
            for _ in range(batch):
                fns[key]()
            samples[key].append((perf_counter_ns()-start)/1e6/batch)
    return {key:dict(median_ms=median(v),q1_ms=quantiles(v,n=4)[0],q3_ms=quantiles(v,n=4)[2],min_ms=min(v),max_ms=max(v),samples_ms=v) for key,v in samples.items()}

def memory(fn):
    gc.collect()
    tracemalloc.start()
    result=fn()
    current,peak=tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return peak

results={"vocabulary":[],"minhash":[]}
rng=random.Random(20261226)
for n,width in [(100,512),(400,2048),(1000,4096)]:
    alphabet="abcde FGHIJ klmnop 0123456789 çáβΩ."
    docs=["".join(rng.choices(alphabet,k=width)) for i in range(n)]
    def join():
        return CharTokenizer(" ".join(docs))
    def incremental():
        chars={" "}
        for doc in itertools.chain(docs[:n//2],docs[n//2:]):
            chars.update(doc)
        return CharTokenizer(sorted(chars))
    assert join().stoi==incremental().stoi
    fns={"join_full":join,"incremental":incremental}
    results["vocabulary"].append(dict(docs=n,width=width,characters=n*width,output_equal=True,peak_bytes={k:memory(v) for k,v in fns.items()},timing=measure(fns,repeats=11)))
    print("vocabulary",n,width,flush=True)
for n in (64,512):
    for kind in ("none_above_threshold","many_near_duplicates","one_exact_match"):
        base=OldLSH(num_perm=128,num_bands=32,threshold=.8)
        cand=NewLSH(num_perm=128,num_bands=32,threshold=.8)
        query=list(range(128))
        for j in range(n):
            # All candidates share the first LSH band; vary known exact match count.
            matches=4+j%10 if kind=="none_above_threshold" else 104+j%20
            if kind=="one_exact_match" and j==n-1:
                matches=128
            signature=query[:matches]+[v+10_000+j*128 for v in query[matches:]]
            base.index(f"d{j:04d}",signature)
            cand.index(f"d{j:04d}",signature)
        old_candidates=base.query_candidates(query)
        new_candidates=cand.query_candidates(query)
        assert old_candidates==new_candidates and len(old_candidates)==n
        actual_max=max(cand.jaccard_similarity(query,cand.signatures[d]) for d in new_candidates)
        old_result=base.is_duplicate(query)
        new_result=cand.is_duplicate(query)
        assert new_result[1]==actual_max
        assert old_result[0]==new_result[0]
        fns={"baseline":lambda:base.is_duplicate(query),"candidate":lambda:cand.is_duplicate(query)}
        results["minhash"].append(dict(docs=n,case=kind,old=old_result,new=new_result,oracle_max=actual_max,timing=measure(fns,repeats=11,batch=5)))
        print("minhash",n,kind,flush=True)
(ROOT/"benchmark_data.json").write_text(json.dumps(results,indent=2))
for family,rows in results.items():
    print("\n"+family)
    for row in rows:
        label={k:v for k,v in row.items() if k!="timing"}
        compact={k:{m:round(t[m],4) for m in ("median_ms","q1_ms","q3_ms")} for k,t in row["timing"].items()}
        print(label,compact)
