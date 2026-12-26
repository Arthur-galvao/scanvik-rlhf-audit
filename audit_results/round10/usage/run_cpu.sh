#!/usr/bin/env bash
# Use a preinstalled compatible CPU-only PyTorch environment (no downloads).
set -euo pipefail
repo="$(git -C "${1:?usage: run_cpu.sh PATH_TO_EXACT_R9_CHECKOUT}" rev-parse --show-toplevel)"
expected=68fca0233542be3149358558df8df48bb2bd76ae
actual="$(git -C "$repo" rev-parse 'HEAD^{tree}')"
[[ "$actual" == "$expected" ]] || { echo "Wrong source tree ($actual; expected $expected)" >&2; exit 2; }
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
work="$(mktemp -d "${TMPDIR:-/tmp}/scanvik-cpu-validation.XXXXXXXX")"
mkdir "$work/repo"
git -C "$repo" archive HEAD | tar -x -C "$work/repo"
cp "$here/cpu_training.py" "$work/cpu_training.py"
cd "$work/repo"
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
export HF_HUB_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=20261226 OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2
py="${PYTHON:-python}"
"$py" -c 'import torch; assert not torch.cuda.is_available(), "Use a CPU-only environment"'
time "$py" ../cpu_training.py > ../training.log 2>&1
time "$py" training/m1_transformer/generate.py > ../cli.stdout 2> ../cli.stderr
"$py" - <<'PY'
from pathlib import Path
import json
sections=Path("../cli.stdout").read_text().split("="*50)
assert len(sections)==3
output=sections[1][1:-1]
expected="HAMLET:\nTo be, or not to be, "
assert output.startswith(expected)
assert len(output)==len(expected)+200
result=dict(cli_exit=0,default_tokens=200,encoded_prompt_chars=len(expected),output_chars=len(output),passed=True)
Path("../cli_result.json").write_text(json.dumps(result,indent=2)+"\n")
print(result)
PY
echo "Results and locally trained checkpoint: $work"
