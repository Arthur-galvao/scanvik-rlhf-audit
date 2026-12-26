"""Check proof and semantic mutation using the same external Lean toolchain."""
import os
from pathlib import Path
import re
import subprocess
import tempfile

here = Path(__file__).resolve().parent
source = (here / "DenseBatch.lean").read_text()
compiler = os.environ.get("LEAN", "lean")
version = subprocess.check_output([compiler, "--version"], text=True).strip()
if "version 4.22.0," not in version:
    raise SystemExit(f"Expected Lean 4.22.0, got {version}")
print(version, flush=True)
args = [compiler, "--trust=0", "-DwarningAsError=true", "-j", "1"]
with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    def run(src):
        path = root / "DenseBatch.lean"
        path.write_text(src)
        return subprocess.run([*args, "-o", "DenseBatch.olean", path.name], cwd=root,
                              text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    regular = run(source)
    print(regular.stdout, end="")
    regular.check_returncode()
    expected = {"bulk_eq_singles", "failure_prefix", "columns_exact", "zip_columns", "row_id_alignment"}
    seen = set()
    for line in regular.stdout.splitlines():
        m = re.fullmatch(r"'DenseBatch\.(\w+)' depends on axioms: \[(.+)\]", line)
        if (not m or m[1] in seen or
            not set(m[2].split(", ")) <= {"propext", "Quot.sound"}):
            raise SystemExit(f"Unexpected axiom report: {line}")
        seen.add(m[1])
    if seen != expected:
        raise SystemExit(f"Unexpected theorem inventory: {seen}")
    print(f"Axiom audit: {len(seen)} theorems; allowlist: propext, Quot.sound")
    old, new = "(p :: t.1, t.2)", "(t.1 ++ [p], t.2)"
    if source.count(old) != 1:
        raise SystemExit("Mutation site changed")
    mutant = run(source.replace(old, new))
    # Insist on a failed proof and the concrete two-success example being false,
    # not a syntax/dependency issue. Positive compiler check above uses same args.
    if mutant.returncode == 0 or "unsolved goals" not in mutant.stdout or not re.search(
        "evaluates to false|is false|is not true", mutant.stdout, re.I
    ):
        raise SystemExit("Mutation failed for an unexpected reason or passed:\n" + mutant.stdout)
    print("Mutation rejected by theorem and concrete witness: reverse accepted rows")
