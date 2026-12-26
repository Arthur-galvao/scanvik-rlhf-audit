# Round 4 — normal user journeys and mathematical contract verification

No production source files changed. Two independent contributions and two blind reviewers expanded evidence on the round 3 baseline.

- [Reader journey](../usage/README.md): two normal in-process ASGI integration tests, original and candidate each passed, with candidate checks under hash seeds 1 and 23. Independent reproduction used isolated trees and confirmed all behavior. A fresh app instance reused the actual persistent JSONL corpus. Search/model transport are deterministic fixtures; no live model or HTTP backend was exercised.
- [Similarity edit-stability contract](math/README.md): four exact Z3 obligations returned UNSAT for violations; checker compared actual Python scorer with independent rational values. 1,069 scorer pairs, 24,363 edit/reference triples and 601,345 ordered ranking tuples; 10,116 meet the strict gap, including 1,896 with actual edits. Independent reviewer reproduced these numbers and separately verified all 9,280 changed-query qualifying cases for binary length 5. The Lean 4 source is an uncompiled draft; not a claim of kernel verification.
- [Integrated suite](integrated-suite.log): 310 passed, 1 deselected (local Ollama probe), 821 subtests, 2 unchanged warnings, 37.79 seconds, exit 0. Full run used same CPU dependencies, isolated environment and Python offline guard as prior rounds. Local path names in the log normalized.

## Independent review

Both batches APPROVE within stated contract and normal-use domains:
- Usage source pin `9fe1c95f6963f4f87f18bf16c9b3ddb375cbe113`.
- Math source pin `9e4d72faad7377bef68797ad4a5174df91df9946`.

No newly confirmed bugs, no new runtime optimization and no claims about arbitrary inputs or live model quality in this evidence-only round.
