"""Configuration settings loaded from environment variables."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

DEFAULT_ZENDESK_URL = (
    "https://support.optisigns.com/api/v2/help_center/en-us/articles.json"
)


@dataclass(frozen=True)
class Settings:
    api_key: str
    vector_store_id: str
    assistant_id: str
    zendesk_base_url: str
    min_articles: int
    chunk_size_tokens: int
    chunk_overlap_tokens: int
    articles_dir: Path
    manifest_path: Path


def get_settings() -> Settings:
    """Load runtime configuration from environment variables."""
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("API_KEY") or ""
    vector_store_id = os.getenv("VECTOR_STORE_ID", "")
    assistant_id = os.getenv("ASSISTANT_ID", "")
    zendesk_base_url = os.getenv("ZENDESK_BASE_URL", DEFAULT_ZENDESK_URL)
    min_articles = int(os.getenv("MIN_ARTICLES", "40"))
    chunk_size_tokens = int(os.getenv("CHUNK_SIZE_TOKENS", "512"))
    chunk_overlap_tokens = int(os.getenv("CHUNK_OVERLAP_TOKENS", "100"))
    data_dir = Path(os.getenv("DATA_DIR", "data"))
    return Settings(
        api_key=api_key,
        vector_store_id=vector_store_id,
        assistant_id=assistant_id,
        zendesk_base_url=zendesk_base_url,
        min_articles=min_articles,
        chunk_size_tokens=chunk_size_tokens,
        chunk_overlap_tokens=chunk_overlap_tokens,
        articles_dir=data_dir / "articles",
        manifest_path=data_dir / "manifest.json",
    )
