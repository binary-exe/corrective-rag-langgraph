"""Stage 1 — document processing: load, clean and chunk the corpus.

Each corpus file is a Wikipedia article saved by scripts/fetch_corpus.py:

    ---
    title: Apache Spark
    url: https://en.wikipedia.org/wiki/Apache_Spark
    license: CC BY-SA 4.0
    ---
    <plain text with "== Heading ==" section markers>
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from langchain_text_splitters import RecursiveCharacterTextSplitter

# Sections that carry no answerable content (citations, link lists).
DROP_SECTIONS = {
    "references", "see also", "external links", "further reading", "notes",
    "bibliography", "citations", "sources", "footnotes",
}
HEADING_RE = re.compile(r"^(={2,6})\s*(.+?)\s*\1\s*$", re.MULTILINE)


@dataclass
class Document:
    title: str
    url: str
    text: str


@dataclass
class Chunk:
    chunk_id: str
    text: str
    title: str
    section: str
    url: str

    @property
    def context_text(self) -> str:
        """Text that gets embedded / keyword-indexed: the chunk plus where it came from."""
        return f"{self.title} — {self.section}\n{self.text}"


def slugify(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")


def load_corpus(directory: Path) -> list[Document]:
    """Read every *.md file in `directory` and parse its front matter."""
    docs = []
    for path in sorted(Path(directory).glob("*.md")):
        raw = path.read_text(encoding="utf-8")
        meta, body = {}, raw
        if raw.startswith("---"):
            _, header, body = raw.split("---", 2)
            for line in header.strip().splitlines():
                key, _, value = line.partition(":")
                meta[key.strip()] = value.strip()
        docs.append(Document(title=meta.get("title", path.stem), url=meta.get("url", ""), text=body.strip()))
    return docs


def clean_text(text: str) -> str:
    """Remove citation/link sections (and their sub-sections) and tidy whitespace."""
    out, skipping_level = [], None
    for line in text.splitlines():
        match = HEADING_RE.match(line)
        if match:
            level, name = len(match.group(1)), match.group(2).strip().lower()
            if skipping_level is not None and level > skipping_level:
                continue  # sub-section of a dropped section
            skipping_level = level if name in DROP_SECTIONS else None
            if skipping_level is not None:
                continue
        elif skipping_level is not None:
            continue
        out.append(line.rstrip())
    cleaned = "\n".join(out)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def split_sections(text: str) -> list[tuple[str, str]]:
    """Split article text into (section_name, body) pairs. The lead becomes 'Introduction'."""
    sections, current, buffer = [], "Introduction", []
    for line in text.splitlines():
        match = HEADING_RE.match(line)
        if match:
            sections.append((current, "\n".join(buffer).strip()))
            current, buffer = match.group(2).strip(), []
        else:
            buffer.append(line)
    sections.append((current, "\n".join(buffer).strip()))
    return [(name, body) for name, body in sections if body]


def chunk_documents(docs: list[Document], size: int = 800, overlap: int = 120) -> list[Chunk]:
    """Section-aware chunking: split by heading first, then recursively by paragraph/sentence/word."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=size, chunk_overlap=overlap, separators=["\n\n", "\n", ". ", " ", ""]
    )
    chunks: list[Chunk] = []
    for doc in docs:
        slug, index = slugify(doc.title), 0
        for section, body in split_sections(clean_text(doc.text)):
            for piece in splitter.split_text(body):
                chunks.append(Chunk(f"{slug}-{index:03d}", piece.strip(), doc.title, section, doc.url))
                index += 1
    return chunks
