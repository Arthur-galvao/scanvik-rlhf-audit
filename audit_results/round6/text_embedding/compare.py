"""Compare pinned pre-change implementation with local candidate; no network or models."""
import argparse
import json
import random
import statistics
import subprocess
import sys
import time
from pathlib import Path

import torch
from retrieval import dense as candidate
from retrieval.schemas import RetrievalDocument

EXPECTED = "80868c12eac79dfde592be23e1a5d86d0947dac4"
def baseline(ref):
    blob = subprocess.check_output(["git", "rev-parse", f"{ref}:retrieval/dense.py"], text=True).strip()
    if blob != EXPECTED:
        raise ValueError(f"Unexpected base dense.py blob {blob}")
    source = subprocess.check_output(["git", "cat-file", "blob", blob])
    ns = {"__name__": "round6_reference_dense"}
    exec(compile(source, "round6_reference_dense.py", "exec"), ns)
    return ns

def measure(a, b, loops, pairs=15):
    for _ in range(2): a(); b()
    def timed(fn):
        start = time.perf_counter_ns()
        for _ in range(loops): fn()
        return (time.perf_counter_ns()-start)/loops/1000
    pairs_us=[]
    for i in range(pairs):
        if i % 2: tb, ta = timed(b), timed(a)
        else: ta, tb = timed(a), timed(b)
        pairs_us.append([ta,tb])
    aa,bb=zip(*pairs_us)
    ratios=[x/y for x,y in pairs_us]
    return dict(pairs_us=pairs_us,base_median_us=statistics.median(aa),candidate_median_us=statistics.median(bb),
                median_paired_ratio=statistics.median(ratios),paired_ratio_quartiles=statistics.quantiles(ratios,n=4),
                faster_pairs=sum(x>y for x,y in pairs_us))

def result_rows(rows):
    return [(x.doc_id,x.text,x.url,list(x.metadata.items()),x.score.hex(),x.rank,
             [(k,v.hex()) for k,v in x.sub_scores.items()]) for x in rows]

def run(ref,seed):
    hist=baseline(ref); rng=random.Random(seed)
    alphabet = "AaB_xyz012-:,. Üßİøreó 猫水Ω₦🚲𐍈\t\n"
    texts=["", "  ", "a", "Bb", "a"*400, "AZ"*201, "green envelopes for library seeds"]
    texts += ["".join(rng.choices(alphabet,k=rng.randrange(1,115))) for _ in range(26)]
    equal=0
    for dim in (1,3,17,128):
        for gr in ((1,1),(2,4),(3,5)):
            a,b=hist['SimpleHashEmbedder'](dim,gr),candidate.SimpleHashEmbedder(dim,gr)
            for t in texts:
                assert torch.equal(a(t).view(torch.int32),b(t).view(torch.int32))
                equal += 1
    # A functional tensor can lose writes performed through a NumPy alias.
    # Both functionalize modes must continue to match the pinned implementation.
    transformed = {}
    for mode in ("mutations", "mutations_and_views"):
        a,b=hist['SimpleHashEmbedder'](12),candidate.SimpleHashEmbedder(12)
        text="summer train schedule"
        x=torch.zeros(12)
        expected=torch.func.functionalize(lambda x:a(text)+x, remove=mode)(x)
        actual=torch.func.functionalize(lambda x:b(text)+x, remove=mode)(x)
        assert torch.equal(expected.view(torch.int32),actual.view(torch.int32))
        assert torch.equal(expected.view(torch.int32),a(text).view(torch.int32))
        transformed[mode] = {"bitwise": True, "abs_sum": actual.abs().sum().item()}
    a,b=hist['SimpleHashEmbedder'](),candidate.SimpleHashEmbedder()
    scalar = {}
    for name,t,loops in [("empty","",100),("short","x",50),("query","garden seeds in library",15),
                         ("sentence","The observatory records the night shift and publishes the transit time.",4),
                         ("paragraph",("The observatory catalog records measured transit time. "*7).strip(),1),
                         ("unicode",("À tarde, o céu muda. 猫水 Ω ψ ☕. "*5).strip(),2)]:
        scalar[name]=measure(lambda:a(t),lambda:b(t),loops)
    vocab="observatory garden seeds catalog library tide moon coral shell plant canal data tree food night".split()
    docs=[RetrievalDocument(doc_id=f"d{i:03}",text=" ".join(rng.choices(vocab,k=12)),
                            metadata={"n": i%4},url=f"urn:doc:{i}") for i in range(32)]
    cpu=torch.device("cpu")
    def build(klass):
        index=klass(dim=128,device=cpu); index.add_documents(docs); return index
    ai,bi=build(hist["DenseEmbeddingIndex"]),build(candidate.DenseEmbeddingIndex)
    assert torch.equal(ai.embedding_matrix.view(torch.int32),bi.embedding_matrix.view(torch.int32))
    queries=["moon tide tree", "ordinary catalog words", "garden", "日🌙", "  ", "plant food"]
    full=0
    for q in queries:
        for k in (1,5,12,32):
            assert result_rows(ai.search(q,k)) == result_rows(bi.search(q,k))
            full += 1
    search=measure(lambda:ai.search(queries[0],5),lambda:bi.search(queries[0],5),15)
    # No embedding text work for either arm: compare a precomputed vector.
    qv=a(queries[0])
    control=measure(lambda:ai.search(qv,5),lambda:bi.search(qv,5),25)
    ingest=measure(lambda:build(hist["DenseEmbeddingIndex"]),lambda:build(candidate.DenseEmbeddingIndex),1)
    return dict(seed=seed,base_blob=EXPECTED,torch=torch.__version__,python=sys.version.split()[0],
                parity=dict(embedding_bitwise=equal,full_ranked_searches=full,index_matrix_bitwise=True,functionalize=transformed),
                encoding=scalar,index32=dict(search_text=search,search_precomputed_control=control,build_text=ingest))
if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--base',required=True); p.add_argument('--seed',type=int,required=True)
    p.add_argument('--out',type=Path,required=True); args=p.parse_args()
    report=run(args.base,args.seed); args.out.write_text(json.dumps(report,indent=2)+'\n')
    for name,row in {**report["encoding"],**report["index32"]}.items():
        print(name,round(row["base_median_us"],2),round(row["candidate_median_us"],2),round(row["median_paired_ratio"],3),row["faster_pairs"])
    print(report['parity'])
