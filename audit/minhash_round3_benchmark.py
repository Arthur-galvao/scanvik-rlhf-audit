"""Paired benchmark of actual frozen baseline vs production candidate modules."""
from importlib.util import spec_from_file_location,module_from_spec
from pathlib import Path
from time import perf_counter_ns
from statistics import median, quantiles
import json, random, subprocess, sys, types

ROOT=Path(__file__).resolve().parents[1]
def load(name,path):
    spec=spec_from_file_location(name,path)
    mod=module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.MinHashLSH
BASE = sys.argv[2] if len(sys.argv) > 2 else "cfa62eeebd27be7b4f33678dca2e3bf2d1e5c36e"
source = subprocess.check_output(
    ["git", "-C", str(ROOT), "show", f"{BASE}:curation/minhash_lsh.py"], text=True
)
baseline_module = types.ModuleType("base_lsh")
exec(compile(source, f"{BASE}:curation/minhash_lsh.py", "exec"), baseline_module.__dict__)
baseline = baseline_module.MinHashLSH
candidate = load("candidate_lsh", ROOT/"curation/minhash_lsh.py")

def setup(n,kind,seed=42):
    rng=random.Random(seed)
    query=[rng.randrange(1<<40,1<<60) for _ in range(128)]
    docs=[]
    for i in range(n):
        if kind=="sparse" and i>0:
            signature=[rng.randrange(1<<40,1<<60) for _ in query]
        else:
            matches=4+i%11 if kind=="low" else 104+i%20
            if (kind=="exact_first" and i==0) or (kind=="exact_last" and i==n-1):
                matches=128
            signature=[int(str(v)) if j<matches else rng.randrange(1<<40,1<<60) for j,v in enumerate(query)]
        docs.append((f"d{i:05d}",signature))
    return query,docs

def summary(values):
    q1,_,q3=quantiles(values,n=4)
    return dict(median=median(values),q1=q1,q3=q3,min=min(values),max=max(values),samples=values)

rows=[]
for n in (1,16,128,512):
    for kind in ("sparse","low","dense","exact_first","exact_last"):
        query,docs=setup(n,kind)
        objs=[baseline(),candidate()]
        for obj in objs:
            for doc_id,sig in docs:
                obj.index(doc_id,sig)
        a,b=objs
        assert a.query_candidates(query)==b.query_candidates(query)
        assert a.is_duplicate(query)==b.is_duplicate(query)
        count=len(a.query_candidates(query))
        batch=max(5,min(200,1024//max(1,count)))
        functions=[lambda: a.is_duplicate(query),lambda: b.is_duplicate(query)]
        for _ in range(2):
            for fn in functions:
                for _ in range(batch):fn()
        samples=[[],[]]
        for rep in range(15):
            for i in ([0,1] if rep%2==0 else [1,0]):
                start=perf_counter_ns()
                for _ in range(batch):functions[i]()
                samples[i].append((perf_counter_ns()-start)/1e6/batch)
        speed=[x/y for x,y in zip(*samples)]
        row=dict(n=n,kind=kind,candidates=count,calls_per_sample=batch,
                 result=a.is_duplicate(query),baseline_ms=summary(samples[0]),
                 candidate_ms=summary(samples[1]),paired_speedup=summary(speed))
        rows.append(row)
        print(f"{n:3} {kind:12} {count:3} baseline={row['baseline_ms']['median']:.5f}"
            f" [{row['baseline_ms']['q1']:.5f},{row['baseline_ms']['q3']:.5f}]"
            f" candidate={row['candidate_ms']['median']:.5f}"
            f" [{row['candidate_ms']['q1']:.5f},{row['candidate_ms']['q3']:.5f}]"
            f" paired_speed={row['paired_speedup']['median']:.3f}x"
            f" [{row['paired_speedup']['q1']:.3f},{row['paired_speedup']['q3']:.3f}]",flush=True)
# Optional output and baseline ref: python audit/minhash_round3_benchmark.py results.json BASE_REF
if len(sys.argv) > 1:
    Path(sys.argv[1]).write_text(json.dumps(dict(python=sys.version, samples=rows), indent=2))
