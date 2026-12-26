# Round 7 — compatibility-preserving defensive maintenance

A published-advisory inventory from OSV was checked against the exact original lock and the candidate lock. Four package versions were updated without changing the declared interpreter support or unrelated pins. See the [dependency report](../DEPENDENCIES.md) for version changes, advisory identifiers, residuals and reproduction instructions.

- 133 external package/version combinations (123 unique projects) queried per lock, all responses present.
- 6 flagged projects / 51 advisory records before; 2 projects / 45 records after. Aliases may overlap: this is not a count of distinct vulnerabilities or evidence of application exploitability.
- Independently approved maintenance pin `9617da377c524b57b6ec59528f61b240ccd9874c`; evidence checkpoint `989fff9246381e7e4fb7c3dcd2b27bbd79d82274`. Reviewer verified both saved inventories against exact Git objects, all four wheel hash lines and 416 installed RECORD hashes; normal-use smoke checks and offline lock validation passed.
- [Integrated regression](integrated-suite.log): 318 tests / 862 subtests passed with four patched wheels placed first in the import environment; one local service probe excluded, two unchanged warnings. The rest of the CPU test environment is not an exact lockfile installation; other interpreters, GPU and live services remain untested.
- Two outstanding packages have patched versions requiring Python 3.11+. This branch deliberately preserves the original Python constraint, not a security certification.

## Repository controls

After the owner confirmed public visibility, GitHub dependency graph, Dependabot alerts, malware alerts, Secret Protection and push protection were enabled on the owner's copy. GitHub confirmed no additional licenses for enabling Secret Protection. Automatic security-update PRs, paid AI scans and Actions remained off. A bounded local scan of common credential patterns in this audit's reachable source history returned no matching file; that does not guarantee no credential exposure.

No upstream repository or live endpoint was modified or tested, no exploitation or vulnerability reproduction was attempted.
