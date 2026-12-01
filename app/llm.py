from dataclasses import dataclass

import httpx

from app.config import Settings


class LLMError(Exception):
    pass


class LLMUnavailable(LLMError):
    pass


class LLMTimeout(LLMError):
    pass


@dataclass
class LLMResult:
    text: str
    prompt_tokens: int = 0
    generated_tokens: int = 0


def generate(messages: list[dict], settings: Settings) -> LLMResult:
    """Llama a un modelo local servido por Ollama."""
    payload = {
        "model": settings.llm_model,
        "messages": messages,
        "stream": False,
        "options": {
            "temperature": 0,
            "num_predict": settings.max_answer_tokens,
            "num_ctx": settings.llm_num_ctx,
        },
    }
    try:
        resp = httpx.post(
            f"{settings.ollama_url}/api/chat", json=payload, timeout=settings.llm_timeout
        )
        resp.raise_for_status()
    except httpx.TimeoutException as exc:
        raise LLMTimeout(
            f"{settings.llm_model} no respondió en {settings.llm_timeout:g} s"
        ) from exc
    except httpx.HTTPError as exc:
        raise LLMUnavailable(f"No se pudo usar el modelo {settings.llm_model}: {exc}") from exc
    data = resp.json()
    return LLMResult(
        text=data["message"]["content"].strip(),
        prompt_tokens=data.get("prompt_eval_count", 0),
        generated_tokens=data.get("eval_count", 0),
    )
