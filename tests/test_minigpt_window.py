"""Ordinary CPU inference across the MiniGPT learned-position context limit."""

from types import SimpleNamespace
from unittest.mock import patch

import pytest
import torch

from training.m1_bigram.tokenizer import CharTokenizer
from training.m1_transformer.config import GPTConfig
from training.m1_transformer.generate import generate_text
from training.m1_transformer.model import MiniGPT


@pytest.fixture
def cpu_seed():
    threads = torch.get_num_threads()
    try:
        torch.set_num_threads(1)
        with torch.random.fork_rng(devices=[]), torch.device("cpu"), torch.inference_mode():
            torch.manual_seed(73)
            yield
    finally:
        torch.set_num_threads(threads)


def make_model(block=8):
    config = GPTConfig(block_size=block, vocab_size=13, n_layer=2, n_head=2, d_model=16, dropout=0)
    return MiniGPT(config).eval()


def reference(model, prompt, steps):
    out = prompt
    for _ in range(steps):
        window = out[:, -model.config.block_size:]
        logits, _ = model(window)
        out = torch.cat((out, logits[:, -1].argmax(dim=-1, keepdim=True)), dim=1)
    return out


@pytest.mark.parametrize(("prompt_len", "steps"), [(3, 15), (8, 5), (12, 4), (12, 0)])
def test_batched_greedy_matches_window_reference(cpu_seed, prompt_len, steps):
    model = make_model()
    prompt = torch.randint(0, 13, (3, prompt_len))
    expected = reference(model, prompt, steps)
    got = model.generate(prompt, max_new_tokens=steps, temperature=0.0)
    assert torch.equal(got, expected)


def test_non_greedy_distribution_across_rollover(cpu_seed):
    model = make_model()
    prompt = torch.tensor([[1, 2], [3, 4]])
    # Compare actual top-k categorical probabilities at every step rather than
    # requiring identical tokens from the same seed across numerical backends.
    draws = []
    distributions = []

    def choose(probs, num_samples):
        assert num_samples == 1
        rank = len(draws) % 5
        token = probs.topk(5).indices[:, rank:rank + 1]
        draws.append(token)
        distributions.append(probs.clone())
        return token

    with patch.object(torch, "multinomial", side_effect=choose):
        got = model.generate(prompt, max_new_tokens=12, temperature=0.7, top_k=5)
    assert len(distributions) == 12
    sequence = prompt
    for token, actual in zip(draws, distributions, strict=True):
        logits, _ = model(sequence[:, -model.config.block_size:])
        scores = logits[:, -1] / 0.7
        cut = scores.topk(5).values[:, -1:]
        expected = scores.masked_fill(scores < cut, float("-inf")).softmax(-1)
        torch.testing.assert_close(actual, expected, rtol=1e-5, atol=1e-6)
        sequence = torch.cat((sequence, token), dim=1)
    assert torch.equal(got, sequence)


def test_checkpoint_text_generation_default_length_cpu(cpu_seed, tmp_path):
    # Application's own checkpoint format, created here; never load an outside file.
    model = make_model(block=128)
    tokenizer = CharTokenizer("abcdefghijklm")
    path = tmp_path / "fixture.pt"
    torch.save({"model_state_dict": model.state_dict(), "config": model.config,
                "vocab": tokenizer.vocab}, path)
    prompt = "cab"
    with patch("training.m1_transformer.generate.get_device_strategy",
               return_value=SimpleNamespace(device=torch.device("cpu"))):
        actual = generate_text(path, prompt, temperature=0.0)  # default 200 new tokens
    ids = torch.tensor([tokenizer.encode(prompt)])
    assert actual == tokenizer.decode(reference(model, ids, 200)[0].tolist())
    assert actual.startswith(prompt) and len(actual) == len(prompt) + 200
