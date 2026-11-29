"""Download the document collection used by this project.

Pulls plain-text versions of ~30 Wikipedia articles about data-science tools
through the public MediaWiki API and saves each one as data/corpus/<slug>.md
with a small front-matter header (title, url, license).

Wikipedia text is licensed CC BY-SA 4.0; see data/ATTRIBUTION.md.

Usage:
    python scripts/fetch_corpus.py            # fetch every topic (skips existing files)
    python scripts/fetch_corpus.py --force    # re-download everything
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API_URL = "https://en.wikipedia.org/w/api.php"
USER_AGENT = "rag-assignment-corpus-fetcher/1.0 (educational use)"
CORPUS_DIR = Path(__file__).resolve().parent.parent / "data" / "corpus"

# Articles about the tools and techniques of data science.
TOPICS: list[str] = [
    "Python (programming language)",
    "R (programming language)",
    "Pandas (software)",
    "NumPy",
    "Matplotlib",
    "Scikit-learn",
    "TensorFlow",
    "PyTorch",
    "Project Jupyter",
    "SQL",
    "PostgreSQL",
    "MySQL",
    "MongoDB",
    "Apache Spark",
    "Apache Hadoop",
    "Apache Hive",
    "Apache Kafka",
    "Apache Airflow",
    "Extract, transform, load",
    "Data warehouse",
    "Data lake",
    "Online analytical processing",
    "Data cleansing",
    "Microsoft Power BI",
    "Tableau Software",
    "Microsoft Excel",
    "Git",
    "Docker (software)",
    "Kubernetes",
    "Snowflake Inc.",
]


def slugify(title: str) -> str:
    """'Docker (software)' -> 'docker-software'."""
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return slug


def fetch_article(title: str) -> dict:
    """Return {'title', 'url', 'text'} for one Wikipedia article (plain text, wiki-style headings)."""
    params = {
        "action": "query",
        "format": "json",
        "formatversion": "2",
        "redirects": "1",
        "titles": title,
        "prop": "extracts|info",
        "explaintext": "1",
        "exsectionformat": "wiki",  # keeps headings as "== Heading =="
        "inprop": "url",
    }
    url = f"{API_URL}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(6):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                payload = json.load(response)
            break
        except urllib.error.HTTPError as exc:
            if exc.code != 429 or attempt == 5:
                raise
            wait = int(exc.headers.get("Retry-After") or 0) or 5 * 2 ** attempt
            print(f"       rate-limited, retrying {title!r} in {wait}s")
            time.sleep(wait)
    page = payload["query"]["pages"][0]
    if page.get("missing"):
        raise ValueError(f"Wikipedia has no article titled {title!r}")
    return {"title": page["title"], "url": page["fullurl"], "text": page.get("extract", "")}


def save_article(article: dict, directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{slugify(article['title'])}.md"
    header = (
        "---\n"
        f"title: {article['title']}\n"
        f"url: {article['url']}\n"
        "license: CC BY-SA 4.0\n"
        "---\n"
    )
    path.write_text(header + article["text"].strip() + "\n", encoding="utf-8")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--force", action="store_true", help="re-download files that already exist")
    args = parser.parse_args()

    saved, failed = 0, []
    for title in TOPICS:
        target = CORPUS_DIR / f"{slugify(title)}.md"
        if target.exists() and not args.force:
            print(f"skip   {title} (already downloaded)")
            saved += 1
            continue
        try:
            article = fetch_article(title)
            path = save_article(article, CORPUS_DIR)
            print(f"saved  {article['title']:<40} {len(article['text']):>7,} chars -> {path.name}")
            saved += 1
        except Exception as exc:  # network errors, missing pages
            print(f"FAILED {title}: {exc}", file=sys.stderr)
            failed.append(title)
        time.sleep(2)  # be polite to the API

    write_attribution(CORPUS_DIR)
    print(f"\n{saved} articles in {CORPUS_DIR}" + (f", {len(failed)} failed: {failed}" if failed else ""))
    return 1 if failed else 0


def write_attribution(directory: Path) -> None:
    """List every article with its source URL, as CC BY-SA 4.0 requires."""
    rows = []
    for path in sorted(directory.glob("*.md")):
        meta = dict(
            line.split(": ", 1) for line in path.read_text(encoding="utf-8").split("---")[1].strip().splitlines()
        )
        rows.append(f"| {meta['title']} | {meta['url']} | `corpus/{path.name}` |")
    text = (
        "# Attribution\n\n"
        "The documents in `data/corpus/` are plain-text copies of English Wikipedia articles, downloaded with\n"
        "`scripts/fetch_corpus.py` through the MediaWiki API. Wikipedia text is licensed under the\n"
        "[Creative Commons Attribution-ShareAlike 4.0 License](https://creativecommons.org/licenses/by-sa/4.0/).\n"
        "Changes made: converted to plain text; citation and link-list sections are removed at indexing time.\n"
        "Authors: Wikipedia contributors (see each article's history page).\n\n"
        "| Article | Source | File |\n|---|---|---|\n" + "\n".join(rows) + "\n"
    )
    (directory.parent / "ATTRIBUTION.md").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
