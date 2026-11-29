"""Local models: the embedder, and the cross-encoder used as the fallback retrieval evaluator."""

from __future__ import annotations

import math
import os
from functools import lru_cache

from .corpus import Chunk

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")


def load_cached_first(factory, model_name: str):
    """Use the locally cached model when there is one (no network round-trips); download otherwise."""
    try:
        return factory(model_name, local_files_only=True)
    except Exception:
        return factory(model_name)


@lru_cache(maxsize=2)
def get_embedder(model_name: str):
    from sentence_transformers import SentenceTransformer

    return load_cached_first(SentenceTransformer, model_name)


@lru_cache(maxsize=1)
def get_cross_encoder(model_name: str):
    from sentence_transformers import CrossEncoder

    return load_cached_first(CrossEncoder, model_name)


def sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-max(-60.0, min(60.0, x))))


def cross_encoder_scorer(model_name: str):
    """Return score(question, chunks) -> relevance in 0-1 for each chunk, with no LLM call."""

    def score(question: str, chunks: list[Chunk]) -> list[float]:
        import torch

        logits = get_cross_encoder(model_name).predict(
            [(question, c.context_text) for c in chunks], activation_fn=torch.nn.Identity()
        )
        return [sigmoid(float(x)) for x in logits]

    return score
