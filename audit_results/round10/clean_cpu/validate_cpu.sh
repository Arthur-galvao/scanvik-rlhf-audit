#!/usr/bin/env bash
# Optional CPU-only reproduction; run from repository root at reviewed tree.
# The canonical CUDA-capable lock is not modified.
set -euo pipefail
export NO_COLOR=1
PYTHON=${PYTHON:-python3}
"$PYTHON" - <<'PY'
import platform,sys
assert sys.version_info[:2] == (3,12) and sys.platform == 'linux' and platform.machine() == 'x86_64', 'This recorded CPU profile requires CPython 3.12 Linux x86_64'
PY
root=$(pwd)
work=$(mktemp -d "${TMPDIR:-/tmp}/scanvik-cpu.XXXXXXXX")
# Files remain for inspection. Never delete caller data.
printf 'Work/evidence directory: %s\n' "$work"
lock_before=$(sha256sum uv.lock | cut -d' ' -f1)
printf '%s\n' "$lock_before" > "$work/lock.sha256"
mapfile -t exclude < <("$PYTHON" - <<'PY'
import tomllib
from pathlib import Path
p=tomllib.loads(Path('uv.lock').read_text())
for row in p['package']:
    n=row['name']
    if n.startswith(('cuda-','nvidia-')) or n in ('torch','triton'):
        print(n)
PY
)
sync_skip=(); export_skip=()
for n in "${exclude[@]}"; do
  sync_skip+=(--no-install-package "$n")
  export_skip+=(--no-emit-package "$n")
done
printf '%s\n' "${exclude[@]}" > "$work/excluded.txt"
uv lock --check --offline --no-cache
UV_PROJECT_ENVIRONMENT="$work/dry-env" uv sync --locked --extra dev --dry-run --offline --no-cache "${sync_skip[@]}" 2>&1 | tee "$work/dry-run.log"
uv export --locked --extra dev --offline --no-cache --no-emit-project "${export_skip[@]}" --format requirements.txt > "$work/requirements-cpu.txt"
cat > "$work/torch-cpu.txt" <<'REQ'
# Official CPU wheel: https://download.pytorch.org/whl/cpu/torch/
torch @ https://download-r2.pytorch.org/whl/cpu/torch-2.14.1%2Bcpu-cp312-cp312-manylinux_2_28_x86_64.whl --hash=sha256:5a6363570c753812540a05eb82380e329469cbe668643e88111414c12627711f
REQ
cat "$work/torch-cpu.txt" >> "$work/requirements-cpu.txt"
UV_PROJECT_ENVIRONMENT="$work/venv" uv sync --locked --extra dev --no-cache --no-editable "${sync_skip[@]}" 2>&1 | tee "$work/install.log"
uv pip install --python "$work/venv/bin/python" --no-cache --no-deps --require-hashes -r "$work/torch-cpu.txt" 2>&1 | tee "$work/torch-install.log"
uv pip check --python "$work/venv/bin/python" --no-cache 2>&1 | tee "$work/pip-check.log"
"$work/venv/bin/python" - "$work/dry-run.log" <<'PY' | tee "$work/versions.log"
import importlib.metadata as md,re,sys
from pathlib import Path
norm=lambda n: re.sub(r'[-_.]+','-',n).lower()
expected={}
for line in Path(sys.argv[1]).read_text().splitlines():
    m=re.fullmatch(r'\s*\+ ([\w.-]+)==(\S+)',line)
    if m: expected[norm(m[1])]=m[2]
    elif re.fullmatch(r'\s*\+ autonomous-learning-llm @ .*',line): expected['autonomous-learning-llm']='0.1.0'
expected['torch']='2.14.1+cpu'
actual={norm(d.metadata['Name']):d.version for d in md.distributions()}
assert actual==expected, (expected.keys()-actual.keys(),actual.keys()-expected.keys(),{k:(expected[k],actual[k]) for k in expected.keys()&actual.keys() if expected[k]!=actual[k]})
print(f'Exact expected-vs-installed CPU-profile package versions: {len(actual)}/{len(expected)}')
print('\n'.join(f'{k}=={actual[k]}' for k in sorted(actual)))
import torch,transformers
assert torch.__version__=='2.14.1+cpu' and torch.version.cuda is None
print('torch CUDA available:',torch.cuda.is_available(),'devices:',torch.cuda.device_count())
print('transformers:',transformers.__version__)
PY
[[ "$(sha256sum uv.lock | cut -d' ' -f1)" == "$lock_before" ]]
# No inherited credentials or network services used in test process.
env -i PATH="$work/venv/bin:$PATH" HOME="$work" TMPDIR="$work" LC_ALL=C.UTF-8 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=1 OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 "$work/venv/bin/python" -B audit_results/offline_pytest.py -p pytest_asyncio.plugin -p no:cacheprovider -q -k 'not test_ollama_client_resilience' 2>&1 | tee "$work/pytest.log"
