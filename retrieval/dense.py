import hashlib
import math
from typing import Callable, Dict, List, Optional, Sequence, Union

import numpy as np
import torch

from core.hardware import get_device_strategy
from retrieval.schemas import RetrievalDocument, SearchResult


class SimpleHashEmbedder:
    """Deterministic character n-gram hashing baseline.

    Produces dense vectors without a pretrained model; similarity is lexical/subword-based,
    not learned semantic similarity.
    """

    def __init__(self, dim: int = 128, ngram_range: tuple = (2, 4)):
        self.dim = dim
        self.ngram_range = ngram_range

    def encode(self, text: str) -> torch.Tensor:
        clean = text.lower().strip()
        vec = torch.zeros(self.dim, dtype=torch.float32)
        if not clean:
            return vec

        ngrams = []
        for n in range(self.ngram_range[0], self.ngram_range[1] + 1):
            if len(clean) >= n:
                for i in range(len(clean) - n + 1):
                    ngrams.append(clean[i : i + n])
            else:
                ngrams.append(clean)

        # CPU NumPy views share the tensor storage and update the same float32
        # bucket without a pair of scalar PyTorch indexing operations per gram.
        buckets = vec
        if vec.device.type == "cpu" and type(vec) is torch.Tensor:
            try:
                # Functionalization can expose a NumPy view but lose external
                # writes because they bypass the tensor's registered mutations.
                # The wrapper check is private; if unavailable, retain the
                # old tensor path rather than assume aliasing is safe.
                if (
                    not torch.compiler.is_compiling()
                    and not torch.jit.is_tracing()
                    and torch._is_functional_tensor(vec) is False
                ):
                    buckets = vec.numpy()
            except (AttributeError, RuntimeError, TypeError):
                # Some PyTorch builds or tensor modes do not expose NumPy views.
                pass
        for gram in ngrams:
            # Deterministic MD5 hash bucket
            h = int(hashlib.md5(gram.encode("utf-8")).hexdigest()[:8], 16)
            idx = h % self.dim
            sign = 1.0 if (h >> 31) & 1 else -1.0
            buckets[idx] += sign

        norm = torch.norm(vec, p=2)
        if norm > 1e-12:
            vec = vec / norm
        return vec

    def __call__(self, text: str) -> torch.Tensor:
        return self.encode(text)


class DenseEmbeddingIndex:
    """Vector index for dense semantic retrieval with cosine similarity."""

    def __init__(
        self,
        dim: int = 128,
        embedder: Optional[Callable[[str], Union[torch.Tensor, np.ndarray, Sequence[float]]]] = None,
        device: Optional[torch.device] = None,
    ):
        self.dim = dim
        self.device = device or get_device_strategy().device
        self.embedder = embedder or SimpleHashEmbedder(dim=dim)

        self.documents: Dict[str, RetrievalDocument] = {}
        self.doc_ids: List[str] = []
        self.embedding_matrix: Optional[torch.Tensor] = None

    def _to_unit_tensor(self, vector: Union[torch.Tensor, np.ndarray, Sequence[float]]) -> torch.Tensor:
        """Convert input vector to a normalized 1D float32 PyTorch tensor."""
        if isinstance(vector, torch.Tensor):
            t = vector.detach().to(dtype=torch.float32, device="cpu")
        elif isinstance(vector, np.ndarray):
            t = torch.from_numpy(vector.astype(np.float32))
        else:
            t = torch.tensor(vector, dtype=torch.float32)

        # Squeeze only extra singleton axes; a length-one 1D vector must stay 1D.
        if isinstance(vector, (torch.Tensor, np.ndarray)) and t.ndim > 1:
            t = t.squeeze()
            if t.ndim == 0:
                t = t.unsqueeze(0)
        if t.ndim != 1 or t.shape[0] != self.dim:
            raise ValueError(f"Expected embedding vector of dimension ({self.dim},), got shape {tuple(t.shape)}")

        if not torch.isfinite(t).all():
            raise ValueError("Embedding vector must contain finite values")
        if t.numel() == 0:
            return t
        # Scale before computing the norm to avoid overflow/underflow from squaring
        # finite float32 components. Preserve the all-zero vector convention.
        scale = t.abs().max()
        if scale > 0:
            t = t / scale
            t = t / torch.norm(t, p=2)
        return t

    def add_document(
        self,
        document: RetrievalDocument,
        embedding: Optional[Union[torch.Tensor, np.ndarray, Sequence[float]]] = None,
    ) -> None:
        """Add a document and its embedding vector to the index."""
        if embedding is None:
            embedding = self.embedder(document.text)

        # Reject an invalid replacement before changing the existing index.
        vec = self._to_unit_tensor(embedding).unsqueeze(0)  # (1, dim)
        if document.doc_id in self.documents:
            self.remove_document(document.doc_id)

        self.documents[document.doc_id] = document
        self.doc_ids.append(document.doc_id)

        if self.embedding_matrix is None:
            self.embedding_matrix = vec
        else:
            self.embedding_matrix = torch.cat([self.embedding_matrix, vec], dim=0)

    def add_documents(
        self,
        documents: List[RetrievalDocument],
        embeddings: Optional[Sequence[Union[torch.Tensor, np.ndarray, Sequence[float]]]] = None,
    ) -> None:
        """Batch add documents to the dense index."""
        # Cached numeric embeddings are commonly supplied as one NumPy matrix.
        # Do not reorder callbacks, replacement/removal, or subclass hooks.
        if (
            type(documents) is list and len(documents) >= 32
            and type(embeddings) is np.ndarray and embeddings.ndim == 2
            and embeddings.shape == (len(documents), self.dim)
            and embeddings.dtype == np.float32
            and type(self) is DenseEmbeddingIndex
            and "add_document" not in self.__dict__
            and "_to_unit_tensor" not in self.__dict__
            and DenseEmbeddingIndex.add_document is _CANONICAL_ADD_DOCUMENT
            and DenseEmbeddingIndex._to_unit_tensor is _CANONICAL_TO_UNIT_TENSOR
            and all(type(doc) is RetrievalDocument and type(doc.doc_id) is str for doc in documents)
        ):
            ids = [doc.doc_id for doc in documents]
            unique = set(ids)
            if len(unique) == len(ids) and not any(key in self.documents for key in unique):
                rows = []
                try:
                    # Keep the scalar normalization (including its rounding) exact.
                    for row in embeddings:
                        rows.append(self._to_unit_tensor(row).unsqueeze(0))
                finally:
                    # Also publish the valid prefix if a later row fails.
                    count = len(rows)
                    if count:
                        if self.embedding_matrix is not None:
                            rows.insert(0, self.embedding_matrix)
                        matrix = rows[0] if len(rows) == 1 else torch.cat(rows, dim=0)
                        self.documents.update(zip(ids[:count], documents))
                        self.doc_ids.extend(ids[:count])
                        self.embedding_matrix = matrix
                return

        for i, doc in enumerate(documents):
            emb = embeddings[i] if embeddings is not None else None
            self.add_document(doc, embedding=emb)

    def remove_document(self, doc_id: str) -> None:
        """Remove a document from the index by ID."""
        if doc_id not in self.documents:
            return

        idx = self.doc_ids.index(doc_id)
        self.doc_ids.pop(idx)
        del self.documents[doc_id]

        if self.embedding_matrix is not None:
            if len(self.doc_ids) == 0:
                self.embedding_matrix = None
            else:
                self.embedding_matrix = torch.cat(
                    [self.embedding_matrix[:idx], self.embedding_matrix[idx + 1 :]], dim=0
                )

    def search(
        self,
        query: Union[str, torch.Tensor, np.ndarray, Sequence[float]],
        top_k: int = 10,
    ) -> List[SearchResult]:
        """Perform dense cosine similarity search."""
        if len(self.doc_ids) == 0 or self.embedding_matrix is None:
            return []

        if isinstance(query, str):
            q_vec = self._to_unit_tensor(self.embedder(query))
        else:
            q_vec = self._to_unit_tensor(query)

        # Cosine similarity via dot product (both matrix and query are L2 normalized)
        scores = torch.matmul(self.embedding_matrix, q_vec)  # (N,)

        k = min(top_k, len(self.doc_ids))
        top_scores, top_indices = torch.topk(scores, k=k, largest=True)

        results = []
        for rank, (score_val, idx_val) in enumerate(zip(top_scores.tolist(), top_indices.tolist()), start=1):
            doc_id = self.doc_ids[idx_val]
            doc = self.documents[doc_id]
            results.append(
                SearchResult(
                    doc_id=doc.doc_id,
                    score=float(score_val),
                    text=doc.text,
                    metadata=dict(doc.metadata),
                    url=doc.url,
                    rank=rank,
                    sub_scores={"dense": float(score_val)},
                )
            )

        return results

    def clear(self) -> None:
        """Clear the entire index."""
        self.documents.clear()
        self.doc_ids.clear()
        self.embedding_matrix = None

    def __len__(self) -> int:
        return len(self.doc_ids)


# The fast path is only for the original methods. Class-level instrumentation
# (for example progress or cancellation wrappers) must observe each commit.
_CANONICAL_ADD_DOCUMENT = DenseEmbeddingIndex.add_document
_CANONICAL_TO_UNIT_TENSOR = DenseEmbeddingIndex._to_unit_tensor
