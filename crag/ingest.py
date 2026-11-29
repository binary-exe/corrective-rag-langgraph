"""Build the index:  python -m crag.ingest      (load -> clean -> chunk -> embed -> ChromaDB)"""

from __future__ import annotations

import time

from .config import Settings
from .corpus import chunk_documents, load_corpus
from .vectorstore import build


def main() -> None:
    settings = Settings.from_env()
    started = time.perf_counter()

    docs = load_corpus(settings.corpus_dir)
    if not docs:
        raise SystemExit(f"No documents in {settings.corpus_dir}. Run `python scripts/fetch_corpus.py` first.")
    print(f"[1/3] Loaded {len(docs)} documents ({sum(len(d.text) for d in docs):,} characters)")

    chunks = chunk_documents(docs, settings.chunk_size, settings.chunk_overlap)
    print(f"[2/3] Cleaned and split into {len(chunks)} chunks "
          f"(size {settings.chunk_size}, overlap {settings.chunk_overlap})")

    stats = build(chunks, settings)
    print(f"[3/3] Stored {stats['chunks']} vectors (dim {stats['embedding_dim']}) in ChromaDB")
    print(f"Done in {time.perf_counter() - started:.1f}s -> {settings.index_dir}")


if __name__ == "__main__":
    main()
