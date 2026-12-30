"""Dense embedding engine with pluggable SentenceTransformers or CPU-fast TF-IDF+SVD (LSA)."""
from __future__ import annotations

import logging
import pickle
from pathlib import Path
from typing import Iterable

import numpy as np
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

logger = logging.getLogger(__name__)


def vector_to_bytes(vec: np.ndarray) -> bytes:
    arr = np.asarray(vec, dtype=np.float32)
    return arr.tobytes()


def bytes_to_vector(data: bytes, dim: int | None = None) -> np.ndarray:
    arr = np.frombuffer(data, dtype=np.float32)
    if dim is not None and arr.size != dim:
        raise ValueError(f"Embedding dimension mismatch: expected {dim}, got {arr.size}")
    return arr


class EmbeddingEngine:
    """Produces L2-normalized dense embeddings.

    Backends:
    - `tfidf_svd`: Learned dense LSA representation (word 1-2 grams + TruncatedSVD).
      Fast, deterministic, zero external API or GPU needed, ideal for 8GB RAM laptops
      and free CPU hosting.
    - `sentence_transformers`: Uses Hugging Face SentenceTransformers when explicitly
      installed & enabled via EMBEDDING_BACKEND=sentence_transformers.
    """

    def __init__(
        self,
        backend: str = "tfidf_svd",
        model_name: str = "all-MiniLM-L6-v2",
        dim: int = 128,
        state_path: str | Path | None = None,
    ) -> None:
        self.backend = backend
        self.model_name = model_name
        self.target_dim = dim
        self.state_path = Path(state_path) if state_path else None
        self._st_model = None
        self._vectorizer: TfidfVectorizer | None = None
        self._svd: TruncatedSVD | None = None
        self._actual_dim = dim
        self._active_model_label = f"tfidf-lsa-{dim}d-v1"

        if backend == "sentence_transformers":
            try:
                from sentence_transformers import SentenceTransformer  # type: ignore

                self._st_model = SentenceTransformer(model_name)
                self._actual_dim = int(self._st_model.get_sentence_embedding_dimension())
                self._active_model_label = model_name
            except Exception as exc:
                logger.warning("SentenceTransformers unavailable (%s); falling back to tfidf_svd.", exc)
                self.backend = "tfidf_svd"

    @property
    def model_label(self) -> str:
        return self._active_model_label

    @property
    def is_fitted(self) -> bool:
        if self.backend == "sentence_transformers" and self._st_model is not None:
            return True
        return self._vectorizer is not None and self._svd is not None

    @property
    def dim(self) -> int:
        return self._actual_dim

    def fit(self, corpus: Iterable[str]) -> None:
        if self.backend == "sentence_transformers" and self._st_model is not None:
            return
        texts = [t if t.strip() else "empty" for t in corpus]
        if len(texts) < 2:
            texts = texts + ["vault rag enterprise knowledge base"]
        self._vectorizer = TfidfVectorizer(
            max_features=8000,
            ngram_range=(1, 2),
            sublinear_tf=True,
            stop_words="english",
            min_df=1,
        )
        tfidf = self._vectorizer.fit_transform(texts)
        max_components = min(self.target_dim, tfidf.shape[0] - 1, tfidf.shape[1] - 1)
        n_comp = max(2, max_components)
        self._svd = TruncatedSVD(n_components=n_comp, random_state=42)
        self._svd.fit(tfidf)
        self._actual_dim = n_comp
        self._active_model_label = f"tfidf-lsa-{n_comp}d-v1"
        if self.state_path:
            self.save(self.state_path)

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self._actual_dim), dtype=np.float32)
        if self.backend == "sentence_transformers" and self._st_model is not None:
            vecs = self._st_model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
            return np.asarray(vecs, dtype=np.float32)
        if not self.is_fitted:
            self.fit(texts)
        assert self._vectorizer is not None and self._svd is not None
        tfidf = self._vectorizer.transform([t if t.strip() else "empty" for t in texts])
        dense = self._svd.transform(tfidf)
        dense = normalize(dense, norm="l2", axis=1)
        return np.asarray(dense, dtype=np.float32)

    def embed_query(self, query: str) -> np.ndarray:
        return self.embed_texts([query])[0]

    def save(self, path: str | Path) -> None:
        if self.backend != "tfidf_svd" or not self.is_fitted:
            return
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("wb") as fh:
            pickle.dump(
                {
                    "vectorizer": self._vectorizer,
                    "svd": self._svd,
                    "actual_dim": self._actual_dim,
                    "label": self._active_model_label,
                },
                fh,
            )

    def load(self, path: str | Path) -> bool:
        p = Path(path)
        if not p.exists() or self.backend != "tfidf_svd":
            return False
        try:
            with p.open("rb") as fh:
                payload = pickle.load(fh)
            self._vectorizer = payload["vectorizer"]
            self._svd = payload["svd"]
            self._actual_dim = int(payload["actual_dim"])
            self._active_model_label = str(payload.get("label", f"tfidf-lsa-{self._actual_dim}d-v1"))
            return True
        except Exception as exc:
            logger.warning("Failed to load embedding state from %s: %s", p, exc)
            return False
