# Round 10 — clean CPU environment validation

Scope: ordinary offline functional tests of the reviewed source tree, not a new security audit or a GPU test. The source tree tested is the one published in main commit `383de2b8ce74ff7ea04b3dcaad87a2bf2cfa18c3`, tree `68fca0233542be3149358558df8df48bb2bd76ae`. `uv.lock` SHA-256: `dd7b7bd33203c29fec9a1ced25eb1f61c0384c46c1cfc92c01bb1b7b4e57213c` (unchanged).

## Actual machine and install

- Linux x86_64, CPython 3.12.16, uv 0.13.15, 9 vCPUs, 9.7 GiB RAM, no swap. No `nvidia-smi`, no accessible NVIDIA/DRI device nodes, and torch reports CUDA unavailable and zero devices. CPU-only here.
- `uv lock --check --offline --no-cache` succeeded. A fresh full-lock dry-run selected 118 packages, including the project. Linux's canonical lock selects PyTorch **2.14.1** from PyPI with CUDA bindings/toolkit, NVIDIA component wheels and Triton. Those 20 wheels alone total 3,000,106,562 compressed bytes for compatible CPython 3.12 x86_64 wheels, prior to extraction. The user authorized CPU validation instead.
- `uv sync --locked --extra dev --no-cache --no-editable` with exactly the 20 names listed in [`excluded.txt`](excluded.txt) omitted from installation selected and installed 98 packages in a fresh venv, without using previous overlays. This includes the project itself (built from source with its declared Hatchling build backend; transient build backend environment is not covered by runtime lock). The canonical lock remains untouched.
- Installed **official PyTorch 2.14.1+cpu** wheel separately (same base version, different binary distribution), using its exact URL and published SHA-256 from [PyTorch CPU wheel index](https://download.pytorch.org/whl/cpu/torch/). Compressed wheel size 196,253,677 bytes. No CUDA wheel, GPU runtime, model checkpoint or service credential was used.
- `uv pip check` reported **99 compatible installed packages**. Independently compared installed package names and versions via `importlib.metadata` to the fresh CPU-profile lock dry-run with only the stated torch substitution: exact **99/99** (97 other external packages, 1 project, 1 CPU torch), no extras/missing/version mismatches. Full installed versions recorded in [`versions.log`](versions.log).
- Imports confirmed `torch.__version__ == '2.14.1+cpu'`, `torch.cuda.is_available() == False`, `torch.version.cuda is None`, and `transformers.__version__ == '5.25.0'`. First fresh install occupied approximately 1.4 GiB of temporary storage including the copied source and logs.

## Reproduction

From a clean checkout, with Python 3.12 on Linux x86_64 and uv installed:

```bash
bash audit_results/round10/clean_cpu/validate_cpu.sh
```

The script uses `mktemp` for an isolated environment, leaves evidence for inspection, exports lock-derived [`requirements-cpu.txt`](requirements-cpu.txt) (with hashes, excluding project-local install and the original GPU bundle; exact CPU wheel appended), checks the installed package inventory and lock SHA, and runs offline tests without inherited service credentials or prior overlays. The manifest is generated for this CPU profile; the script retains the project's normal build/install path so it tests package construction as well. No existing venv is overwritten. The pinned CPU wheel and its hash are for this specific OS/architecture/Python ABI, not a general multiplatform replacement lock.

## Results

First clean CPU environment: **345 passed, 862 subtests passed, 1 deselected in 43.95s**, exit 0. Only the live Ollama health probe `test_ollama_client_resilience` was excluded, consistent with earlier offline rounds. See [`pytest.log`](pytest.log), [`dry-run.log`](dry-run.log), [`install.log`](install.log), [`torch-install.log`](torch-install.log) and [`pip-check.log`](pip-check.log). The offline harness is a test-process guard, not a system security sandbox.

This is an actual clean CPU installation of the lock-derived profile, not a full canonical Linux CUDA lock installation. Python 3.11, other platforms, GPU/CUDA execution, large pretrained models, live providers, long-running real training and production performance/quality remain unverified by this test. The suite's passing tests are ordinary functional checks and do not establish absence of vulnerabilities or exhaustive correctness.

## Independent script rerun in a second fresh venv

The published `validate_cpu.sh` was also run end to end in a separate fresh temporary venv. Its CPU wheel installation enforced `--require-hashes`; all 99 expected versions matched again and `uv pip check` passed. The exact same test selection returned **345 passed, 862 subtests passed, 1 deselected in 41.82s**, exit 0. See [`script-rerun.log`](script-rerun.log).
