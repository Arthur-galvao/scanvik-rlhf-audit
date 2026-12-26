"""Exact eager-CPU correspondence for the lexical embedding's scalar accumulation."""
import hashlib
import unittest
from unittest.mock import patch

import torch

from retrieval.dense import SimpleHashEmbedder


def original_tensor_score(text, dim, gram_range):
    clean = text.lower().strip()
    tensor = torch.zeros(dim, dtype=torch.float32)
    if not clean:
        return tensor
    for size in range(gram_range[0], gram_range[1] + 1):
        grams = (clean[i : i + size] for i in range(len(clean) - size + 1)) if len(clean) >= size else (clean,)
        for gram in grams:
            value = int(hashlib.md5(gram.encode("utf-8")).hexdigest()[:8], 16)
            tensor[value % dim] += 1.0 if (value >> 31) & 1 else -1.0
    norm = torch.norm(tensor, p=2)
    return tensor / norm if norm > 1e-12 else tensor


class TextEmbeddingBucketUpdates(unittest.TestCase):
    def test_exact_float_bits_and_shape_on_eager_cpu(self):
        for dim, bounds in [(1, (2, 4)), (3, (1, 3)), (128, (2, 4)), (37, (5, 7)), (8, (4, 2))]:
            model = SimpleHashEmbedder(dim, bounds)
            for text in ("", " \t\n", "a", "AB", "München_𐍈🚲", "e\u0301茶", "ab" * 96):
                with self.subTest(dim=dim, bounds=bounds, text=text[:10]):
                    a, b = model.encode(text), original_tensor_score(text, dim, bounds)
                    self.assertEqual((a.dtype, a.device.type, tuple(a.shape)), (torch.float32, "cpu", (dim,)))
                    self.assertTrue(torch.equal(a.view(torch.int32), b.view(torch.int32)))

    def test_keeps_tensor_path_when_cpu_view_is_unavailable(self):
        text = "Normal query on a tensor-only PyTorch build."
        expected = original_tensor_score(text, 16, (2, 4))
        with patch.object(torch.Tensor, "numpy", side_effect=RuntimeError("NumPy view unavailable")):
            actual = SimpleHashEmbedder(16)(text)
        self.assertTrue(torch.equal(actual.view(torch.int32), expected.view(torch.int32)))

    def test_functionalize_retains_registered_bucket_updates(self):
        # NumPy can expose a view of a functional tensor without its mutation
        # being visible to the transform. This must match the old tensor path.
        text = "summer train schedule"
        expected = original_tensor_score(text, 12, (2, 4))
        self.assertGreater(expected.abs().sum().item(), 0.0)
        for remove in ("mutations", "mutations_and_views"):
            with self.subTest(remove=remove):
                functional = torch.func.functionalize(
                    lambda x: SimpleHashEmbedder(12).encode(text) + x,
                    remove=remove,
                )
                actual = functional(torch.zeros(12))
                self.assertTrue(torch.equal(actual.view(torch.int32), expected.view(torch.int32)))

    def test_unavailable_functional_tensor_check_preserves_tensor_path(self):
        text = "summer train schedule"
        expected = original_tensor_score(text, 12, (2, 4))
        def unsupported(_):
            raise RuntimeError("unsupported")

        for unavailable in (None, unsupported):
            with self.subTest(unavailable=unavailable):
                with patch.object(torch, "_is_functional_tensor", unavailable), patch.object(
                    torch.Tensor, "numpy", side_effect=AssertionError("Must not attempt a NumPy view"),
                ):
                    actual = SimpleHashEmbedder(12).encode(text)
                self.assertTrue(torch.equal(actual.view(torch.int32), expected.view(torch.int32)))

    def test_compile_and_trace_guards_keep_tensor_path(self):
        text = "summer train schedule"
        expected = original_tensor_score(text, 12, (2, 4))
        for module, method in ((torch.compiler, "is_compiling"), (torch.jit, "is_tracing")):
            with self.subTest(method=method):
                with patch.object(module, method, return_value=True), patch.object(
                    torch.Tensor, "numpy", side_effect=AssertionError("Must not attempt a NumPy view"),
                ):
                    actual = SimpleHashEmbedder(12).encode(text)
                self.assertTrue(torch.equal(actual.view(torch.int32), expected.view(torch.int32)))

    def test_repeated_inference_does_not_share_buffer_between_outputs(self):
        with torch.inference_mode():
            model = SimpleHashEmbedder(16)
            earlier = model("A repeated document, for ordinary retrieval.")
            snapshot = earlier.clone()
            later = model("Another document.")
            self.assertTrue(torch.equal(earlier, snapshot))
            self.assertNotEqual(earlier.data_ptr(), later.data_ptr())
