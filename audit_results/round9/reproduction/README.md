# CPU text-generation reproduction

The MiniGPT text entry point defaults to 200 new tokens. The model configuration
defaults to 128 input positions. The cached generation path on the round-8
baseline attempted position 128 instead of sliding the input window as the
uncached generator does. A prompt longer than the window also failed immediately.

The generator now retains its fast prefill/incremental path while a prompt fits,
then conditions each step on the most recent window. The returned output
still contains the complete prompt. This model uses learned absolute positions,
so simply dropping the oldest cached keys would not have the same semantics.

From the repository root with Python 3.12, CPU PyTorch and the documented test
dependencies installed, run:

```sh
PYTHONPATH="${PYTHONPATH:+$PYTHONPATH:}." PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1 \
python audit_results/offline_pytest.py -p pytest_asyncio.plugin -p no:cacheprovider -q \
  tests/test_minigpt_window.py
```

If using the [reviewed wheel overlays](../../DEPENDENCIES_PY311.md), retain their
precedence on PYTHONPATH and append the repository root instead. The six checks
use seeded CPU tensors, with no training or network. Four compare complete
batched greedy outputs to an independent sliding-window decoding loop; one
compares the top-k probability distribution at each of 12 steps, before and after
rollover, on the same token histories. The last writes a tiny freshly initialized
MiniGPT checkpoint, loads it through the application's text generation entry
point and compares all 200 generated characters to the reference. The reference
uses the same model's full forward pass, not the generation implementation.
These checks cover CPU inference correctness, not response quality, pretrained
weights, a real Ollama service, GPU behavior, or a full lockfile installation.

Observed with Python 3.12.16 and torch 2.16.0+cpu: the same six checks
failed at positions 8, 11 or 128 on the round-8 baseline and passed after the
change. Two pre-existing in-window generation tests also passed. A separate
call with automatic CPU device detection (no device stub) loaded a local
173,069-byte checkpoint with 8,560 untrained parameters and returned the prompt
`cab` plus 200 in-vocabulary characters. No external weights were used.
