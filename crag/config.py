"""All settings, read from environment variables / the .env file."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent

# OpenAI-compatible endpoints for each supported LLM provider.
PROVIDERS = {
    "openrouter": {"base_url": "https://openrouter.ai/api/v1", "key_var": "OPENROUTER_API_KEY",
                   "model_var": "OPENROUTER_MODEL", "default_model": "nvidia/nemotron-3.5-lightning:free"},
    "groq": {"base_url": "https://api.groq.com/openai/v1", "key_var": "GROQ_API_KEY",
             "model_var": "GROQ_MODEL", "default_model": "llama-3.3-70b-versatile"},
    "ollama": {"base_url": "http://localhost:11434/v1", "key_var": None,
               "model_var": "OLLAMA_MODEL", "default_model": "rag-llama3.2"},
}


@dataclass
class Settings:
    llm_provider: str = "openrouter"
    llm_model: str = PROVIDERS["openrouter"]["default_model"]
    api_key: str | None = None
    base_url: str = PROVIDERS["openrouter"]["base_url"]
    key_var: str | None = "OPENROUTER_API_KEY"
    corpus_dir: Path = ROOT / "data" / "corpus"
    index_dir: Path = ROOT / "index"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"  # fallback retrieval evaluator
    chunk_size: int = 800
    chunk_overlap: int = 120
    top_k: int = 5                 # chunks retrieved from the local collection
    upper_threshold: float = 0.6   # any score >= upper           -> "correct"
    lower_threshold: float = 0.3   # every score < lower          -> "incorrect"; otherwise "ambiguous"
    strips_per_source: int = 8     # knowledge strips kept from local documents, and again from the web
    web_results: int = 2           # Wikipedia articles fetched by the corrective web search

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv(ROOT / ".env")
        provider = os.getenv("LLM_PROVIDER", "openrouter").strip().lower()
        if provider not in PROVIDERS:
            raise ValueError(f"LLM_PROVIDER must be one of {sorted(PROVIDERS)}, got {provider!r}")
        spec = PROVIDERS[provider]
        return cls(
            llm_provider=provider,
            llm_model=os.getenv(spec["model_var"], spec["default_model"]),
            api_key=os.getenv(spec["key_var"]) if spec["key_var"] else "ollama",
            base_url=os.getenv("OLLAMA_BASE_URL", spec["base_url"]) if provider == "ollama" else spec["base_url"],
            key_var=spec["key_var"],
            index_dir=Path(os.getenv("INDEX_DIR", ROOT / "index")),
            upper_threshold=float(os.getenv("UPPER_THRESHOLD", 0.6)),
            lower_threshold=float(os.getenv("LOWER_THRESHOLD", 0.3)),
        )
