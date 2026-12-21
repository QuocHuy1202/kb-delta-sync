"""Programmatic Google Gemini File Search Store uploader and query helper."""

from __future__ import annotations

import argparse
import logging
import math
import time
from dataclasses import dataclass
from pathlib import Path

from google import genai
from google.genai import errors, types

from src.config import get_settings

logger = logging.getLogger(__name__)

# Verbatim system prompt required by the specification
SYSTEM_PROMPT = """You are OptiBot, the customer-support bot for OptiSigns.com.
• Tone: helpful, factual, concise.
• Only answer using the uploaded docs.
• Max 5 bullet points; else link to the doc.
• Cite up to 3 "Article URL:" lines per reply."""

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"


@dataclass(frozen=True)
class UploadResult:
    """Result of uploading and indexing a single Markdown file."""

    file_path: Path
    remote_file_id: str
    estimated_chunks: int
    usage_bytes: int


def estimate_chunks(
    text: str,
    max_chunk_size_tokens: int = 512,
    chunk_overlap_tokens: int = 100,
) -> int:
    """Estimate chunk count using ~4 chars/token and sliding window overlap."""
    if not text.strip():
        return 0
    approx_tokens = max(1, math.ceil(len(text) / 4))
    if approx_tokens <= max_chunk_size_tokens:
        return 1
    step = max(1, max_chunk_size_tokens - chunk_overlap_tokens)
    return 1 + math.ceil((approx_tokens - max_chunk_size_tokens) / step)


class VectorStoreUploader:
    """Uploads Markdown files to a Gemini File Search Store via API."""

    def __init__(
        self,
        api_key: str,
        chunk_size_tokens: int = 512,
        chunk_overlap_tokens: int = 100,
        client: genai.Client | None = None,
    ) -> None:
        if not api_key and client is None:
            raise ValueError("GEMINI_API_KEY / API_KEY is required.")
        self.client = client or genai.Client(api_key=api_key)
        self.chunk_size_tokens = chunk_size_tokens
        self.chunk_overlap_tokens = chunk_overlap_tokens

    def ensure_vector_store(
        self, vector_store_id: str = "", name: str = "optibot-kb"
    ) -> str:
        """Return existing File Search Store name or create a new one via API."""
        if vector_store_id:
            return vector_store_id
        store = self.client.file_search_stores.create(
            config={"display_name": name}
        )
        logger.info("Created Gemini File Search Store: %s", store.name)
        return store.name

    def upload_file(self, vector_store_id: str, file_path: Path) -> UploadResult:
        """Upload a Markdown file directly into the Gemini File Search Store."""
        text = file_path.read_text(encoding="utf-8")
        chunks = estimate_chunks(
            text,
            max_chunk_size_tokens=self.chunk_size_tokens,
            chunk_overlap_tokens=self.chunk_overlap_tokens,
        )

        config = types.UploadToFileSearchStoreConfig(
            display_name=file_path.name,
            mime_type="text/markdown",
            chunking_config=types.ChunkingConfig(
                white_space_config=types.WhiteSpaceConfig(
                    max_tokens_per_chunk=self.chunk_size_tokens,
                    max_overlap_tokens=self.chunk_overlap_tokens,
                )
            ),
        )
        operation = self.client.file_search_stores.upload_to_file_search_store(
            file_search_store_name=vector_store_id,
            file=str(file_path),
            config=config,
        )
        while not operation.done:
            time.sleep(2)
            operation = self.client.operations.get(operation)

        if getattr(operation, "error", None):
            raise RuntimeError(
                f"Gemini File Search indexing failed for {file_path.name}: {operation.error}"
            )

        doc_name = ""
        if getattr(operation, "response", None):
            doc_name = getattr(operation.response, "document_name", "") or ""

        return UploadResult(
            file_path=file_path,
            remote_file_id=doc_name,
            estimated_chunks=chunks,
            usage_bytes=file_path.stat().st_size,
        )

    def delete_file(self, vector_store_id: str, remote_file_id: str) -> None:
        """Delete an indexed document from the Gemini File Search Store."""
        if not remote_file_id:
            return
        try:
            self.client.file_search_stores.documents.delete(
                name=remote_file_id, config={"force": True}
            )
        except errors.APIError as exc:
            if getattr(exc, "code", None) != 404:
                raise

    def ask(
        self,
        vector_store_id: str,
        question: str,
        model: str = DEFAULT_GEMINI_MODEL,
    ) -> str:
        """Query Gemini using the File Search Store and verbatim system prompt."""
        response = self.client.models.generate_content(
            model=model,
            contents=question,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                tools=[
                    types.Tool(
                        file_search=types.FileSearch(
                            file_search_store_names=[vector_store_id]
                        )
                    )
                ],
            ),
        )
        return response.text or ""


def upload_directory(
    articles_dir: Path,
    dry_run: bool = False,
) -> tuple[int, int]:
    """Upload all .md files in articles_dir; returns (files_count, chunks_count)."""
    settings = get_settings()
    md_files = sorted(articles_dir.glob("*.md"))
    if not md_files:
        raise FileNotFoundError(f"No .md files found in {articles_dir}")

    if dry_run:
        total_chunks = sum(
            estimate_chunks(
                p.read_text(encoding="utf-8"),
                settings.chunk_size_tokens,
                settings.chunk_overlap_tokens,
            )
            for p in md_files
        )
        logger.info(
            "[DRY-RUN] Would upload %d files (~%d chunks) with chunk_size=%d, overlap=%d",
            len(md_files),
            total_chunks,
            settings.chunk_size_tokens,
            settings.chunk_overlap_tokens,
        )
        return len(md_files), total_chunks

    uploader = VectorStoreUploader(
        api_key=settings.api_key,
        chunk_size_tokens=settings.chunk_size_tokens,
        chunk_overlap_tokens=settings.chunk_overlap_tokens,
    )
    vs_id = uploader.ensure_vector_store(settings.vector_store_id)

    total_chunks = 0
    for path in md_files:
        res = uploader.upload_file(vs_id, path)
        total_chunks += res.estimated_chunks
        logger.info(
            "Uploaded %s -> doc=%s (~%d chunks, %d bytes)",
            path.name,
            res.remote_file_id or "<indexed>",
            res.estimated_chunks,
            res.usage_bytes,
        )

    logger.info(
        "Gemini File Search upload complete: vector_store_id=%s, files_uploaded=%d, chunks_embedded=%d",
        vs_id,
        len(md_files),
        total_chunks,
    )
    print(f"VECTOR_STORE_ID={vs_id}")
    return len(md_files), total_chunks


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    parser = argparse.ArgumentParser(
        description="Upload Markdown docs to Gemini File Search Store"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Count files/chunks without API calls",
    )
    parser.add_argument(
        "--ask",
        type=str,
        default="",
        help="Ask a sanity-check question against VECTOR_STORE_ID",
    )
    args = parser.parse_args()

    cfg = get_settings()
    if args.ask:
        client = VectorStoreUploader(api_key=cfg.api_key)
        print(client.ask(cfg.vector_store_id, args.ask))
    else:
        upload_directory(articles_dir=cfg.articles_dir, dry_run=args.dry_run)
