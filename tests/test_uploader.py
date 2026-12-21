"""Unit tests for chunk estimation and Gemini File Search Store upload."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from src.uploader import VectorStoreUploader, estimate_chunks


def test_estimate_chunks_boundaries() -> None:
    assert estimate_chunks("") == 0
    assert estimate_chunks("short text", max_chunk_size_tokens=512) == 1
    long_text = "x" * (512 * 4 + 100 * 4)  # ~612 tokens
    assert estimate_chunks(long_text, max_chunk_size_tokens=512, chunk_overlap_tokens=100) == 2


def test_upload_file_attaches_with_whitespace_chunking(tmp_path: Path) -> None:
    md_file = tmp_path / "guide.md"
    md_file.write_text("# Guide\n\nContent here.", encoding="utf-8")

    mock_client = MagicMock()
    mock_client.file_search_stores.upload_to_file_search_store.return_value = (
        SimpleNamespace(
            done=True,
            error=None,
            response=SimpleNamespace(
                document_name="fileSearchStores/store1/documents/doc1"
            ),
        )
    )

    uploader = VectorStoreUploader(
        api_key="test-key",
        chunk_size_tokens=512,
        chunk_overlap_tokens=100,
        client=mock_client,
    )
    res = uploader.upload_file("fileSearchStores/store1", md_file)

    assert res.remote_file_id == "fileSearchStores/store1/documents/doc1"
    assert res.estimated_chunks == 1
    assert res.usage_bytes > 0
    mock_client.file_search_stores.upload_to_file_search_store.assert_called_once()
