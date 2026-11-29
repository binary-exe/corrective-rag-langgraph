import numpy as np

from crag.refine import Strip, decompose, select_strips


class KeywordEmbedder:
    """Tiny stand-in embedder: one dimension per keyword, so similarity = shared keywords."""

    words = ["spark", "memory", "git", "commit"]

    def encode(self, texts, normalize_embeddings=True, **_):
        vectors = np.array([[float(w in t.lower()) for w in self.words] for t in texts]) + 1e-6
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def test_decompose_splits_sentences():
    text = "Spark keeps data in memory. It was created in 2009 at UC Berkeley! Ok. Is it fast? Yes it is very fast."
    strips = decompose(text)
    assert "Spark keeps data in memory." in strips
    assert "It was created in 2009 at UC Berkeley!" in strips
    assert "Ok." not in strips  # too short to carry knowledge


def test_select_strips_keeps_most_similar():
    strips = [Strip(t, "Doc", "", "local") for t in
              ["Git records each commit.", "Spark caches data in memory.", "Unrelated sentence here."]]
    chosen = select_strips("How does Spark use memory?", strips, KeywordEmbedder(), top_n=1)
    assert [s.text for s in chosen] == ["Spark caches data in memory."]


def test_select_strips_handles_empty_input():
    assert select_strips("anything", [], KeywordEmbedder()) == []
