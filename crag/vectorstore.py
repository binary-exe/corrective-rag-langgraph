"""Dense index: chunk embeddings (all-MiniLM-L6-v2) stored in ChromaDB with cosine distance."""

from __future__ import annotations

import logging
import os
import shutil

os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")

import chromadb  # noqa: E402

from .config import Settings  # noqa: E402
from .corpus import Chunk  # noqa: E402
from .models import get_embedder  # noqa: E402

logging.getLogger("chromadb").setLevel(logging.ERROR)

COLLECTION = "corrective_rag"


class IndexNotFoundError(RuntimeError):
    pass


def _client(path) -> chromadb.ClientAPI:
    return chromadb.PersistentClient(path=str(path), settings=chromadb.Settings(anonymized_telemetry=False))


def build(chunks: list[Chunk], settings: Settings) -> dict:
    """(Re)build the collection from scratch and return a few statistics."""
    if settings.index_dir.exists():
        shutil.rmtree(settings.index_dir)
    settings.index_dir.mkdir(parents=True)
    vectors = get_embedder(settings.embedding_model).encode(
        [c.context_text for c in chunks], batch_size=64, normalize_embeddings=True,
        show_progress_bar=len(chunks) > 200)
    collection = _client(settings.index_dir / "chroma").create_collection(
        COLLECTION, metadata={"hnsw:space": "cosine"})
    for start in range(0, len(chunks), 1000):
        batch = chunks[start:start + 1000]
        collection.add(
            ids=[c.chunk_id for c in batch],
            embeddings=vectors[start:start + 1000].tolist(),
            documents=[c.text for c in batch],
            metadatas=[{"title": c.title, "section": c.section, "url": c.url} for c in batch],
        )
    return {"chunks": len(chunks), "documents": len({c.title for c in chunks}),
            "embedding_dim": int(vectors.shape[1])}


class Store:
    def __init__(self, collection, settings: Settings):
        self.collection, self.settings = collection, settings
        self.titles = {m["title"] for m in collection.get(include=["metadatas"])["metadatas"]}

    def search(self, query: str, k: int = 5) -> list[tuple[Chunk, float]]:
        """The k nearest chunks with their cosine similarity."""
        vector = get_embedder(self.settings.embedding_model).encode([query], normalize_embeddings=True)
        found = self.collection.query(query_embeddings=vector.tolist(), n_results=k)
        return [
            (Chunk(cid, text, meta["title"], meta["section"], meta["url"]), 1.0 - distance)
            for cid, text, meta, distance in zip(found["ids"][0], found["documents"][0], found["metadatas"][0],
                                                 found["distances"][0])
        ]


def load(settings: Settings) -> Store:
    path = settings.index_dir / "chroma"
    if not path.exists():
        raise IndexNotFoundError(f"Index not found in {settings.index_dir} — run `python -m crag.ingest` first.")
    return Store(_client(path).get_collection(COLLECTION), settings)
