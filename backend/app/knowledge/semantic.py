"""Local text embeddings (no network at query time, no paid service) behind a small interface.

The default model runs on this computer through `fastembed` (ONNX). If the package or the model download is not
available the caller falls back to keyword ranking; nothing here ever calls a hosted API.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
from pathlib import Path
from typing import Protocol

log = logging.getLogger(__name__)
DEFAULT_MODEL = "BAAI/bge-small-en-v1.5"


class Embedder(Protocol):
    name: str

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class FastEmbedder:
    """fastembed's local ONNX models. Raises ImportError if the package is missing."""

    def __init__(self, model: str = DEFAULT_MODEL) -> None:
        from fastembed import TextEmbedding

        self.name = model
        self._model = TextEmbedding(model_name=model)

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [_unit([float(x) for x in v]) for v in self._model.embed(texts)]


def _unit(v: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / norm for x in v]


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def try_default_embedder(model: str | None) -> Embedder | None:
    """The local embedder, or None (with a logged reason) when it cannot be loaded: callers then rank by keywords."""
    if not model:
        return None
    try:
        return FastEmbedder(model)
    except Exception as exc:  # noqa: BLE001  optional dependency or download failure: degrade, never crash startup
        log.warning("semantic search disabled, using keyword ranking only: %s", type(exc).__name__)
        return None


def embed_cached(embedder: Embedder, texts: list[str], cache_dir: Path | None) -> list[list[float]]:
    """Vectors for `texts`, reused from disk when neither the texts nor the model changed."""
    fingerprint = hashlib.sha256("\x1f".join([embedder.name, *texts]).encode()).hexdigest()[:16]
    path = cache_dir / f"{embedder.name.replace('/', '_')}-{fingerprint}.json" if cache_dir else None
    if path and path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            log.warning("embedding cache %s is unreadable, recomputing", path.name)
    vectors = embedder.embed(texts)
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(".tmp")
        partial.write_text(json.dumps(vectors), encoding="utf-8")
        partial.replace(path)  # atomic, so a killed run never leaves half a file
    return vectors
