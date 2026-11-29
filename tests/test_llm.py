import httpx
import openai
import pytest

from crag.config import Settings
from crag.llm import LLMClient, LLMError

def test_missing_key_is_friendly():
    settings = Settings(llm_provider="openrouter", api_key=None, key_var="OPENROUTER_API_KEY")
    with pytest.raises(LLMError) as err:
        LLMClient(settings).chat([{"role": "user", "content": "hi"}])
    assert "OPENROUTER_API_KEY" in str(err.value)


class RaisingCompletions:
    def __init__(self, exc):
        self.exc = exc

    def create(self, **kwargs):
        raise self.exc


class FakeOpenAI:
    def __init__(self, exc):
        self.chat = type("Chat", (), {"completions": RaisingCompletions(exc)})()


def _status_error(cls, code):
    response = httpx.Response(code, request=httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions"))
    return cls("boom", response=response, body=None)


def test_llm_errors_are_friendly():
    settings = Settings(llm_provider="openrouter", api_key="sk-or-v1-bad", key_var="OPENROUTER_API_KEY")
    client = LLMClient(settings, client=FakeOpenAI(_status_error(openai.AuthenticationError, 401)))
    with pytest.raises(LLMError) as err:
        client.chat([{"role": "user", "content": "hi"}])
    assert "OPENROUTER_API_KEY" in str(err.value)
    assert "Traceback" not in str(err.value)


def test_rate_limit_suggests_switching_provider():
    settings = Settings(llm_provider="openrouter", api_key="sk-or-v1-ok", key_var="OPENROUTER_API_KEY")
    client = LLMClient(settings, client=FakeOpenAI(_status_error(openai.RateLimitError, 429)))
    with pytest.raises(LLMError) as err:
        client.chat([{"role": "user", "content": "hi"}])
    assert "rate limit" in str(err.value).lower()
    assert "LLM_PROVIDER" in str(err.value)


def test_ollama_out_of_memory_points_to_the_modelfile():
    response = httpx.Response(500, request=httpx.Request("POST", "http://localhost:11434/v1/chat/completions"))
    error = openai.InternalServerError("model requires more system memory (15.9 GiB) than is available",
                                       response=response, body=None)
    settings = Settings(llm_provider="ollama", api_key="ollama", key_var=None)
    with pytest.raises(LLMError) as err:
        LLMClient(settings, client=FakeOpenAI(error)).chat([{"role": "user", "content": "hi"}])
    assert "ollama create rag-llama3.2 -f Modelfile" in str(err.value)
