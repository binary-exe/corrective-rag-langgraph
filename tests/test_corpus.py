from pathlib import Path

from crag.corpus import Document, chunk_documents, clean_text, load_corpus

ARTICLE = (
    "Spark is an engine for large-scale data processing.\n\n"
    "== History ==\nSpark started at UC Berkeley in 2009.\n\n"
    "== See also ==\nHadoop\n\n"
    "== References ==\nSome citation text.\n\n"
    "=== Sub reference ===\nNested citation.\n\n"
    "== External links ==\nOfficial website\n"
)


def test_clean_text_drops_reference_sections():
    cleaned = clean_text(ARTICLE)
    assert "UC Berkeley" in cleaned
    assert "Some citation text" not in cleaned
    assert "Nested citation" not in cleaned
    assert "Official website" not in cleaned
    assert "Hadoop" not in cleaned


def test_chunks_respect_size():
    long_text = "Pandas offers data frames for tabular data analysis. " * 120
    docs = [Document(title="Pandas", url="u", text=long_text)]
    chunks = chunk_documents(docs, size=800, overlap=120)
    assert len(chunks) > 1
    assert all(len(c.text) <= 800 for c in chunks)


def test_chunk_ids_unique():
    docs = [
        Document(title="Pandas", url="u1", text="Pandas text. " * 200),
        Document(title="NumPy", url="u2", text="NumPy text. " * 200),
    ]
    chunks = chunk_documents(docs, size=800, overlap=120)
    ids = [c.chunk_id for c in chunks]
    assert len(ids) == len(set(ids))
    assert ids[0] == "pandas-000"


def test_chunks_carry_section_title():
    docs = [Document(title="Apache Spark", url="u", text=clean_text(ARTICLE))]
    chunks = chunk_documents(docs, size=800, overlap=120)
    by_text = {c.text: c for c in chunks}
    intro = next(c for t, c in by_text.items() if "large-scale" in t)
    history = next(c for t, c in by_text.items() if "UC Berkeley" in t)
    assert intro.section == "Introduction"
    assert history.section == "History"
    assert history.title == "Apache Spark"


def test_load_corpus_reads_front_matter(tmp_path: Path):
    (tmp_path / "git.md").write_text(
        "---\ntitle: Git\nurl: https://en.wikipedia.org/wiki/Git\nlicense: CC BY-SA 4.0\n---\nGit is a VCS.\n",
        encoding="utf-8",
    )
    docs = load_corpus(tmp_path)
    assert len(docs) == 1
    assert docs[0].title == "Git"
    assert docs[0].url == "https://en.wikipedia.org/wiki/Git"
    assert docs[0].text.strip() == "Git is a VCS."
