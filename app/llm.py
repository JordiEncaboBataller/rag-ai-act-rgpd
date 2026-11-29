import httpx

from app.config import Settings


class LLMUnavailable(Exception):
    pass


def generate(messages: list[dict], settings: Settings) -> str:
    """Llama a un modelo local servido por Ollama."""
    payload = {
        "model": settings.llm_model,
        "messages": messages,
        "stream": False,
        "options": {"temperature": 0, "num_predict": settings.max_answer_tokens},
    }
    try:
        resp = httpx.post(
            f"{settings.ollama_url}/api/chat", json=payload, timeout=settings.llm_timeout
        )
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        raise LLMUnavailable(f"No se pudo usar el modelo {settings.llm_model}: {exc}") from exc
    return resp.json()["message"]["content"].strip()
