from app.retrieval import Hit

SYSTEM_PROMPT = (
    "Eres un asistente que responde preguntas sobre el Reglamento de IA (UE) 2024/1689 "
    "y el RGPD (UE) 2016/679. Usa SOLO la información del contexto. Responde en español, "
    "en un máximo de 5 frases o viñetas cortas, explicando el contenido y no solo "
    "remitiendo a un artículo. Termina SIEMPRE con una última línea que empiece por "
    "«Fuentes:» y copie, tal cual aparecen entre corchetes en el contexto, las etiquetas "
    "de los artículos o anexos que has usado. Si el contexto no contiene la respuesta, "
    "responde únicamente: No tengo información sobre eso."
)

REMINDER = (
    "Responde en pocas frases y termina con la línea «Fuentes:» copiando "
    "las etiquetas del contexto."
)


def label(chunk: dict) -> str:
    """Etiqueta con la que se cita un trozo: «AI Act, Artículo 6» o «AI Act, Anexo III»."""
    kind = "Anexo" if chunk.get("kind") == "anexo" else "Artículo"
    return f"{chunk['regulation_name']}, {kind} {chunk['article']}"


def build_context(hits: list[Hit]) -> str:
    blocks = []
    for h in hits:
        c = h.chunk
        title = f" ({c['article_title']})" if c["article_title"] else ""
        blocks.append(f"[{label(c)}]{title}\n{c['text']}")
    return "\n\n".join(blocks)


def build_messages(question: str, hits: list[Hit]) -> list[dict]:
    user = f"Contexto:\n{build_context(hits)}\n\nPregunta: {question}\n\n{REMINDER}"
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]


def retry_messages(base: list[dict], previous_output: str, error: str) -> list[dict]:
    """Con temperatura 0, repetir el mismo prompt daría la misma salida: se explica el fallo."""
    return [
        *base,
        {"role": "assistant", "content": previous_output},
        {
            "role": "user",
            "content": (
                f"Tu respuesta no es válida: {error}. Respóndela de nuevo con el mismo formato."
            ),
        },
    ]
