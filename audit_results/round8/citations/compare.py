"""Compare the lexical change to the exact baseline blob. No model or network."""
import argparse
import dataclasses
import json
import os
import platform
import random
import statistics
import subprocess
import sys
import time
import types
from pathlib import Path

from evaluation.benchmark_suite import create_default_golden_suite_cases
from evaluation.citation_verifier import CitationVerifier

BASE = "c42ee12471244b987532d1c83784a21d1cab5b80"
FILE = "evaluation/citation_verifier.py"


def reference():
    mod = types.ModuleType("reference_citation")
    sys.modules[mod.__name__] = mod
    source = subprocess.check_output(["git", "show", f"{BASE}:{FILE}"])
    exec(compile(source, "<baseline citation_verifier.py>", "exec"), mod.__dict__)
    return mod.CitationVerifier()


def measure(label, fn, batch, a, b):
    def invoke(v):
        return [fn(v, x) for x in batch]
    before, after = invoke(a), invoke(b)
    # JSON compares fields including float repr; identical IEEE hex tested below for scores.
    def serial(item):
        if dataclasses.is_dataclass(item):
            return dataclasses.asdict(item)
        return [item[0], item[1].hex()]
    assert list(map(serial, before)) == list(map(serial, after)), label
    samples = []
    for cycle in range(10):
        order = (("baseline", a), ("candidate", b)) if cycle % 2 == 0 else (("candidate", b), ("baseline", a))
        row = {"order": [key for key, _ in order]}
        for name, obj in order:
            t = time.perf_counter_ns()
            for _ in range(10):
                invoke(obj)
            row[name] = (time.perf_counter_ns() - t) / 10 / 1e6
        samples.append(row)
    m = {key: statistics.median(s[key] for s in samples) for key in ("baseline","candidate")}
    return {"case_count": len(batch), "unit": "ms per entire batch", "baseline_ms": m["baseline"],
            "candidate_ms": m["candidate"], "speedup": m["baseline"] / m["candidate"], "samples": samples}


if __name__ == "__main__":
    p=argparse.ArgumentParser(); p.add_argument("--output", type=Path, required=True); args=p.parse_args()
    from loguru import logger
    logger.remove()  # exclude terminal logging I/O from both versions
    a, b = reference(), CitationVerifier()
    cases = create_default_golden_suite_cases()
    random.Random(int(os.environ["PYTHONHASHSEED"])).shuffle(cases)
    check = lambda v, c: v.check_entailment(c.reference_answer,c.ground_truth_context)
    full = lambda v, c: v.verify_benchmark_case(c,c.reference_answer)
    run = {"base": BASE,"python":sys.version,"sys":platform.platform(),"hashseed":os.environ["PYTHONHASHSEED"],
           "golden_lexical":measure("golden lexical",check,cases,a,b),
           "golden_verification":measure("golden public method",full,cases,a,b)}
    pairs=[("one", "one"),("x", ""),("tree", "trees"),("no evidence", "evidence")]
    run["short_controls"]=measure("controls",lambda v,pair:v.check_entailment(*pair),pairs,a,b)
    args.output.write_text(json.dumps(run, indent=2)+"\n")
    print({k:round(v["speedup"],2) for k,v in run.items() if isinstance(v,dict)})
