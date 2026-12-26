# CPU validation: locally trained MiniGPT and standalone inference

## Scope & provenance

- Source: published main commit `383de2b8ce74ff7ea04b3dcaad87a2bf2cfa18c3`, source tree `68fca0233542be3149358558df8df48bb2bd76ae`. Isolated archive of the already-reviewed local tree with identical tree hash (local commit `ad9cc2c7fab3efb314dd9b28363028131ac54b3f`); no runtime edits.
- CPU only: 9 visible CPUs (PyTorch configured 8 threads by project hardware strategy), Python 3.12.16, PyTorch 2.16.0+cpu, NumPy 2.5.5, loguru 0.8.0. These are existing CPU dependencies, **not** a full locked-environment installation. No GPU, external model service, API, or downloaded weights; no paid operations. All model weights generated locally.
- Input is the project's existing `data/tinyshakespeare.txt`, 1,115,394 bytes, SHA-256 `86c4e6aa9db7c042ec79f339dcb96d42b0075e16b8fc2e86bf0ca57e2dc565ed`. No corpus or generated model is included in this evidence directory.
- One fixed seed, reproduced in two separate Python invocations, contiguous 90/5/5 train/validation/test character split: 1,003,854 / 55,770 / 55,770. Vocabulary built solely from the training prefix (65 characters). Verified full tokenizer roundtrip on each split. Held-out test data never passed to training: 256 fixed, disjoint input windows, 16,384 next-character labels within the test split; no tuning against test.
- Model: project native `train(custom_data=...)`, not a replacement training loop. 805,248 parameters, native 4-layer 4-head width-128 MiniGPT, 120 steps, batch size 8, context size 64, learning rate 5e-4, seed 20261226. 61,440 total character-token exposures (sampled windows may overlap; not a unique-token count). Evaluation compares the seeded initialization with trained in-memory model (same architecture, fixed test windows).

## Measured results

| Metric | Before training | After training |
|---|---:|---:|
| Held-out cross-entropy (nats/char) | 4.18999 | 2.66423 |
| Held-out perplexity | 66.02 | 14.36 |
| Next-character top-1 accuracy | 2.62% | 27.03% |

Training logged 8.18 s (14.7 steps/s, including periodic train/val evaluation), full train call 9.70 s (includes setup, checkpoint save and sample generation). Whole first Python process was 19.98 s wall-clock, peak process RSS was 400,884 KiB (391.49 MiB). Not a cold machine/process benchmark, and there was other shared-VM work. Saved native checkpoint 3,303,827 bytes. `generate_text()` loaded it through its normal interface and returned the original 8-character prompt plus 200 new characters in 0.515 s (model load included, Python import/setup already done). Separately the actual default `training/m1_transformer/generate.py` CLI exited 0, returned its 29-character prompt plus exactly 200 new characters. Shell measured CLI invocation 2.177 s including process startup.

Cache-vs-full-context exact parity with learned weights, in both greedy and seeded sampling modes, for 12 new characters (fits context) and 200 (rolls over context several times). Three timings per path, alternating by mode but cached path always first; compare only as small exploratory observations:

| New chars | Sampling | Cached median | Uncached median | Uncached/cached |
|---:|---|---:|---:|---:|
| 12 | greedy | 11.08 ms | 18.39 ms | 1.66× |
| 12 | seeded | 14.60 ms | 17.35 ms | 1.19× |
| 200 | greedy | 494.98 ms | 559.86 ms | 1.13× |
| 200 | seeded | 574.28 ms | 499.50 ms | 0.87× |

Long-generation performance is mixed; no general speedup claimed. No before/after code benchmark here. No model-quality or RLHF alignment claim: this is a character-language-model training/inference smoke on a single seed and two very short runs on the original versioned corpus. The held-out score demonstrates learning, not semantic coherence or generalization to other corpora, and no pretrained production model was evaluated. Process RSS includes Python/PyTorch and all stages, not isolated model peak. Models and CPU precision/versions differ from the GPU-oriented lock.

## Reproduce

Use a local checkout of the exact pinned tree (commit above) and an existing CPU-only Python environment with PyTorch, NumPy and loguru compatible with it. No privileged or network setup required. From this evidence directory:

```bash
bash run_cpu.sh /path/to/checkout
```

The runner verifies source tree, creates an isolated temporary archive, executes the same script and the standard standalone CLI, validates output length, and prints the output location. The `cpu_training.py` is the actual measured script; raw measured `results.json`, `training.log`, `cli.stdout`, `cli.stderr` and `cli_result.json` are attached. The runner was validated in a second fresh temporary checkout: exit 0. Raw repeat outputs are in the `repeat/` subdirectory. Output timings and generated sampled text will vary between machines and configurations.

## Second process reproduction

The second complete execution using `run_cpu.sh` produced **exactly the same** held-out initial and trained cross-entropy, perplexity, top-1 accuracy, and SHA-256 of the locally trained checkpoint (`dbd560b2aae31da38871153645080b9e8a3f92e5ad71b55d94676b93f87de19f`). All four parity cases passed again. Native training 8.06 s, full train 9.13 s, first Python process 19.33 s, max RSS 398,732 KiB (389.39 MiB), default CLI 2.173 s, 229 output characters as expected. Repeat median ratios uncached/cached 1.60× (12 greedy), 1.39× (12 seeded), 1.31× (200 greedy), 0.85× (200 seeded); repeated exploratory trend, still no global speedup claim. Same seed/environment repeat is determinism evidence, not independent-seed generalization.

## Third reproduction: clean lock-derived CPU environment (independent runner)

An independent worker ran the unchanged `run_cpu.sh` against the same exact source tree using the freshly installed CPU profile from the separate clean-install evidence (`torch 2.14.1+cpu`, NumPy 2.5.3, loguru 0.7.3, Transformers 5.25.0, Python 3.12.16; no previous dependency overlays). Exit 0. Initial held-out cross-entropy, perplexity and accuracy were exactly equal to the original run. Trained held-out cross-entropy was **2.6642307713627815** versus 2.664230778813362 nats/character in the prior PyTorch 2.16.0+cpu run (absolute delta 7.45e-9); perplexity **14.356901557507195**, accuracy exactly **27.0263671875%**, with the same 16,384 labels. The checkpoint SHA differed as expected across different binary versions; no bit-identical cross-version weights are claimed. All four learned-weight cache/full-context exact-token parity cases passed within the new run. Native training logged **6.28 s**; full train call 9.46 s, training and inference process 20.07 s, peak RSS 402,160 KiB (392.73 MiB), checkpoint reload and 200-character generation 0.524 s. Default CLI exited 0 with all 229 expected characters in 3.558 s including startup. Exploratory median ratios uncached/cached were 2.03× (12 greedy), 1.24× (12 seeded), 0.96× (200 greedy), 1.15× (200 seeded). Compared with prior runs, long-output performance remains mixed, not a validated speedup. Raw logs and JSON in [`clean_profile/`](clean_profile/). No checkpoint or corpus copied into evidence, no new model downloads, no CUDA or live providers.
