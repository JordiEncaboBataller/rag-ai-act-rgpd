import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    data_dir: Path = Path(os.getenv("DATA_DIR", ROOT / "data"))
    language: str = os.getenv("CORPUS_LANG", "ES")
    embedding_model: str = os.getenv("EMBEDDING_MODEL", "intfloat/multilingual-e5-small")
    top_k: int = int(os.getenv("TOP_K", "5"))
    max_chunk_chars: int = int(os.getenv("MAX_CHUNK_CHARS", "1800"))
    ollama_url: str = os.getenv("OLLAMA_URL", "http://localhost:11434")
    llm_model: str = os.getenv("LLM_MODEL", "qwen2.5:3b")
    llm_timeout: float = float(os.getenv("LLM_TIMEOUT", "180"))
    max_answer_tokens: int = int(os.getenv("MAX_ANSWER_TOKENS", "400"))
    llm_num_ctx: int = int(os.getenv("LLM_NUM_CTX", "4096"))
    similarity_threshold: float = float(os.getenv("SIMILARITY_THRESHOLD", "0.867"))
    max_retries: int = int(os.getenv("MAX_RETRIES", "2"))

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def index_dir(self) -> Path:
        return self.data_dir / "index"


settings = Settings()
