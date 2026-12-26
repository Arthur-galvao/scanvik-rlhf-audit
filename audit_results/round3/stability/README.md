# Repeated offline validation of the unchanged Round 3 candidate

Python 3.12, PyTorch CPU, same dependencies and offline guard. OMP/BLAS threads=2. Same test selection, varying only Python's hash seed for container iteration ordering; this is not a variation of all PRNG seeds or a cross-platform validation.

| PYTHONHASHSEED | Tests passed | Subtests passed | Deselected | Duration |
|---:|---:|---:|---:|---:|
| 1 | 308 | 821 | 1 | 36.68 s |
| 23 | 308 | 821 | 1 | 35.46 s |
| 999 | 308 | 821 | 1 | 37.92 s |

All three exited zero; two unchanged dependency warnings in each. The excluded case is the local Ollama health probe. Total across repeats: 924 test executions and 2,463 subtest executions, not 924 distinct tests. The full suite previously passed with 308/821 as well. No source code changed in this evidence-only follow-up.

These repetitions are stability and regression checks in one CPU environment, not proof for all schedules, inputs, versions, hardware or RNG seeds. Durations are not performance benchmarks.
