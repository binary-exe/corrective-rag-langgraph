import pytest

from crag.corpus import Chunk
from crag.evaluator import classify, grade_documents
from crag.llm import LLMError


def chunks(n: int) -> list[Chunk]:
    return [Chunk(f"c-{i}", f"text {i}", f"Article {i}", "Introduction", "") for i in range(n)]


class ScriptedLLM:
    def __init__(self, reply=None, error=None):
        self.reply, self.error = reply, error

    def chat(self, messages, temperature=0.0):
        if self.error:
            raise self.error
        return self.reply


def fallback(question, docs):
    return [0.42] * len(docs)


@pytest.mark.parametrize("scores, verdict", [
    ([0.7, 0.1], "correct"),      # at least one chunk >= upper
    ([0.1, 0.2], "incorrect"),    # every chunk < lower
    ([0.45, 0.2], "ambiguous"),   # in between
    ([], "incorrect"),            # nothing was retrieved
])
def test_classify_thresholds(scores, verdict):
    assert classify(scores, upper=0.6, lower=0.3) == verdict


def test_grade_documents_reads_json_even_in_a_code_fence():
    llm = ScriptedLLM('Here you go:\n```json\n{"scores": [0.9, 0.1]}\n```')
    result = grade_documents("q", chunks(2), llm, fallback)
    assert result.scores == [0.9, 0.1]
    assert result.method == "llm"


def test_grade_documents_clamps_to_zero_one():
    result = grade_documents("q", chunks(2), ScriptedLLM('{"scores": [1.7, -3]}'), fallback)
    assert result.scores == [1.0, 0.0]


def test_grade_documents_falls_back_on_bad_json():
    result = grade_documents("q", chunks(2), ScriptedLLM("Both documents look relevant."), fallback)
    assert result.scores == [0.42, 0.42]
    assert result.method == "cross-encoder"


def test_grade_documents_falls_back_on_wrong_length():
    result = grade_documents("q", chunks(3), ScriptedLLM('{"scores": [0.9]}'), fallback)
    assert result.scores == [0.42] * 3


def test_grade_documents_falls_back_on_llm_error():
    result = grade_documents("q", chunks(2), ScriptedLLM(error=LLMError("rate limit")), fallback)
    assert result.method == "cross-encoder"
