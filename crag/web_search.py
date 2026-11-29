"""Corrective web search: look outside the local collection, using Wikipedia's free search API (no key)."""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from collections.abc import Collection

from .corpus import Document, clean_text

API_URL = "https://en.wikipedia.org/w/api.php"
USER_AGENT = "rag-assignment-corrective-search/1.0 (educational use)"


def _get(params: dict) -> dict:
    query = urllib.parse.urlencode({"action": "query", "format": "json", "formatversion": "2", **params})
    request = urllib.request.Request(f"{API_URL}?{query}", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.load(response)


def search_wikipedia(query: str, n: int = 2, exclude_titles: Collection[str] = frozenset()) -> list[Document]:
    """Return up to `n` articles matching `query`, skipping titles already in the local collection.

    Any network or API problem returns [] so the graph can carry on with what it has.
    """
    try:
        hits = _get({"list": "search", "srsearch": query, "srlimit": n + len(exclude_titles)})["query"]["search"]
        titles = [h["title"] for h in hits if h["title"] not in exclude_titles][:n]
        documents = []
        for title in titles:
            page = _get({"prop": "extracts|info", "explaintext": "1", "exsectionformat": "wiki", "inprop": "url",
                         "redirects": "1", "titles": title})["query"]["pages"][0]
            text = clean_text(page.get("extract", ""))
            if text:
                documents.append(Document(page["title"], page["fullurl"], text))
        return documents
    except Exception:
        return []
