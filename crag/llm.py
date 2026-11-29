"""A thin wrapper around any OpenAI-compatible chat endpoint (OpenRouter, Groq or a local Ollama)."""

from __future__ import annotations

import re

import openai

from .config import Settings


class LLMError(RuntimeError):
    """A problem talking to the LLM, already phrased for the person running the program."""


class LLMClient:
    def __init__(self, settings: Settings, client=None):
        self.settings = settings
        self._client = client

    @property
    def client(self):
        if self._client is None:
            self._client = openai.OpenAI(api_key=self.settings.api_key or "missing", base_url=self.settings.base_url,
                                         timeout=120, max_retries=1)
        return self._client

    def chat(self, messages: list[dict], temperature: float = 0.1) -> str:
        s = self.settings
        if s.key_var and not s.api_key:
            raise LLMError(f"{s.key_var} is missing. Copy .env.example to .env and add your key "
                           f"(or set LLM_PROVIDER=ollama to use a local model).")
        try:
            response = self.client.chat.completions.create(model=s.llm_model, messages=messages,
                                                           temperature=temperature)
        except openai.AuthenticationError:
            raise LLMError(f"{s.llm_provider} rejected the API key in {s.key_var}. Check the key in .env.") from None
        except openai.RateLimitError:
            raise LLMError(f"{s.llm_provider} rate limit reached for model {s.llm_model}. Wait a minute, or switch "
                           f"LLM_PROVIDER in .env (groq / ollama / another OpenRouter model).") from None
        except openai.APIConnectionError:
            hint = " Is Ollama running? Start the Ollama app, then create the model (see Modelfile)." \
                if s.llm_provider == "ollama" else ""
            raise LLMError(f"Could not reach {s.llm_provider} at {s.base_url}.{hint}") from None
        except openai.APIStatusError as exc:
            if s.llm_provider == "ollama" and "system memory" in str(exc):
                raise LLMError("The Ollama model doesn't fit in memory, usually because its context window is too "
                               "large. Create the small-context version with `ollama create rag-llama3.2 -f "
                               "Modelfile` and set OLLAMA_MODEL=rag-llama3.2 in .env.") from None
            raise LLMError(f"{s.llm_provider} returned HTTP {exc.status_code} for model {s.llm_model}: "
                           f"{str(exc)[:200]}") from None

        content = (response.choices[0].message.content or "") if response.choices else ""
        content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()  # reasoning models
        if not content:
            raise LLMError(f"{s.llm_provider} returned an empty answer (model {s.llm_model}). Try again or "
                           f"choose another model.")
        return content
