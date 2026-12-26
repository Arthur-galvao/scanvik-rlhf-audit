"""Non-deployed feasibility experiment. No index may change after snapshot."""
import argparse, gc, json, sys, tracemalloc
from array import array
from ctypes import PyDLL, c_void_p, c_size_t, c_uint64, c_int32
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter_ns
from curation.minhash_lsh import MinHashLSH

class Runtime:
    def __init__(self, library):
        self.lib = lib = PyDLL(str(library.resolve()))
        self.eq = lib.similarity_equal_count
        self.eq.argtypes = [c_void_p, c_size_t, c_void_p, c_size_t]
        self.eq.restype = c_uint64
        self.trap = lib.blood_last_trap_code
        self.trap.argtypes, self.trap.restype = [], c_int32
        lib.blood_thread_enter.argtypes, lib.blood_thread_enter.restype = [], c_int32
        lib.blood_thread_leave.argtypes, lib.blood_thread_leave.restype = [], None
        assert array("Q").itemsize == 8
        if lib.blood_thread_enter() != 0: raise RuntimeError("thread registration failed")
    def score(self, a, b):
        if not a or len(a)!=len(b): return 0.0
        v=self.eq(*a.buffer_info(),*b.buffer_info())
        if self.trap(): raise RuntimeError("native scorer trapped")
        return v / float(len(a))

class Snapshot:
    """Private view of an unmodified index; not a mutable drop-in replacement."""
    def __init__(self, index, runtime):
        self.threshold = index.threshold
        self.query_candidates = index.query_candidates
        self.signatures = {key: array("Q", vec) for key,vec in index.signatures.items()}
        self.jaccard_similarity = runtime.score
    def is_duplicate(self, query, threshold=None):
        # Costs included: packing query; same real band hashing, candidate set, sorting,
        # ranking and tie/early exit semantics; FFI including current-trap check.
        return MinHashLSH.is_duplicate(self, array("Q",query), threshold)

def data(n,kind,rng):
    center = [rng.getrandbits(61) for _ in range(128)]
    docs=[]
    for i in range(n):
        prefix = (128 if kind=="exact-first" and i==0 else
                  0 if kind=="sparse" and i else 96+i%30)
        v = [int(str(x)) if j<prefix else rng.getrandbits(61) for j,x in enumerate(center)]
        docs.append((f"d{i:05d}",v))
    qs=[center[:]]
    for i in range(15):
        q = center[:]
        if kind != "exact-first": q[-i-1] = rng.getrandbits(61)
        qs.append(q)
    return docs,qs

def build(docs):
    idx=MinHashLSH()
    for key,src in docs: idx.index(key,src)
    return idx

def timed(fn,calls=1):
    start=perf_counter_ns()
    for _ in range(calls): fn()
    return (perf_counter_ns()-start)/calls

def paired(a,b,pairs=11):
    samples=[[],[]]
    for r in range(pairs):
        for k in ((0,1) if r%2==0 else (1,0)):
            t=timed((a,b)[k]);samples[k].append(t)
    return {'python_ns':samples[0], 'snapshot_ns':samples[1], 'median_paired_speedup':median(x/y for x,y in zip(*samples))}

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("library",type=Path);ap.add_argument("output",type=Path)
    ap.add_argument("--seed",type=int,default=404);args=ap.parse_args()
    rng=Random(args.seed);runtime=Runtime(args.library)
    result={'seed':args.seed,'cases':{}}
    for n,kind in [(1,"sparse"),(128,"sparse"),(128,"dense"),(512,"dense"),(512,"exact-first")]:
        docs,qs=data(n,kind,rng)
        idx=build(docs); view=Snapshot(idx,runtime)
        parity=0
        for q in qs:
            for thresh in [0.0, 0.5, 0.8, 0.999, 1.0]:
                x = idx.is_duplicate(q,thresh);y=view.is_duplicate(q,thresh)
                assert x == y and x[1].hex() == y[1].hex()
                parity+=1
        # Incremental Python+array heap retaining new packed snapshot (buckets/keys
        # and existing Python lists shared; no deallocation or external mutation).
        gc.collect();tracemalloc.start()
        before,_=tracemalloc.get_traced_memory(); measured_view=Snapshot(idx,runtime)
        after,peak=tracemalloc.get_traced_memory();tracemalloc.stop();del measured_view
        # Same source corpus and query list. Repeat long enough to stabilize.
        repetitions=15
        def ask(obj): return [obj.is_duplicate(q) for q in qs]
        ask(view); ask(idx)
        warm=paired(lambda:ask(idx),lambda:ask(view),repetitions)
        # Retain returned objects until after the timer: build/pack measurements
        # don't accidentally charge disposal to the creation operation.
        def create_times(fn,count):
            out=[]
            for _ in range(count):
                t=perf_counter_ns();obj=fn();out.append(perf_counter_ns()-t);del obj
            return out
        extra=create_times(lambda:Snapshot(idx,runtime),15)
        build_ns=create_times(lambda:build(docs),9)
        # Empirical complete batch total including build, optional pack, query pack,
        # FFI and destruction. Use observed paired median, and a separate marginal
        # cost estimate rounded up to a whole number of queries.
        cold={}
        for k in (1,8,32):
            def full(native):
                ix=build(docs); obj=Snapshot(ix,runtime) if native else ix
                return [obj.is_duplicate(qs[j%len(qs)]) for j in range(k)]
            cold[str(k)] = paired(lambda:full(False),lambda:full(True),9)
        import math
        saving=median((x-y)/len(qs) for x,y in zip(warm['python_ns'],warm['snapshot_ns']))
        row={'parity':parity,'candidate_count_first':len(idx.query_candidates(qs[0])),
             'warm_16_queries':warm,'one_time_pack_ns':extra,'common_index_build_ns':build_ns,
             'snapshot_additional_traced_bytes':after-before,'snapshot_peak_traced_bytes':peak-before,
             'snapshot_raw_u64_bytes':n*128*8,
             'estimated_crossing_queries':math.ceil(median(extra)/saving) if saving>0 else None,
             'cold_total_including_index':cold}
        key=f"{kind}_{n}";result['cases'][key]=row
        print(key,'warm',round(warm['median_paired_speedup'],3),'pack_us',round(median(extra)/1000,2),'bytes',after-before,'estimated_break_even',row['estimated_crossing_queries'],'cold',[(k,round(v['median_paired_speedup'],3)) for k,v in cold.items()],flush=True)
    runtime.lib.blood_thread_leave()
    args.output.write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__': main()
