"""Unit tests for manifest persistence and delta classification."""

from pathlib import Path

from src.scraper import ScrapedArticle
from src.state import (
    build_manifest_entry,
    classify_articles,
    load_manifest,
    save_manifest,
)


def _make_article(article_id: int, sha256: str, updated_at: str) -> ScrapedArticle:
    return ScrapedArticle(
        article_id=article_id,
        slug=f"{article_id}-sample",
        title=f"Sample {article_id}",
        url=f"https://example.com/{article_id}",
        updated_at=updated_at,
        sha256=sha256,
        markdown="# Sample\n",
    )


def test_classify_articles_added_updated_skipped() -> None:
    manifest = {
        "1": {"sha256": "aaa", "updated_at": "2026-01-01T00:00:00Z"},
        "2": {"sha256": "bbb", "updated_at": "2026-01-01T00:00:00Z"},
    }
    articles = [
        _make_article(1, "aaa", "2026-01-01T00:00:00Z"),  # unchanged -> skipped
        _make_article(2, "bbb-new", "2026-01-02T00:00:00Z"),  # changed -> updated
        _make_article(3, "ccc", "2026-01-03T00:00:00Z"),  # new -> added
    ]

    plan = classify_articles(articles, manifest)
    assert [a.article_id for a in plan.added] == [3]
    assert [a.article_id for a in plan.updated] == [2]
    assert [a.article_id for a in plan.skipped] == [1]


def test_manifest_roundtrip(tmp_path: Path) -> None:
    manifest_file = tmp_path / "nested" / "manifest.json"
    assert load_manifest(manifest_file) == {}

    article = _make_article(10, "hash10", "2026-05-01T00:00:00Z")
    data = {"10": build_manifest_entry(article, "file_xyz")}
    save_manifest(manifest_file, data)

    loaded = load_manifest(manifest_file)
    assert loaded["10"]["remote_file_id"] == "file_xyz"
    assert loaded["10"]["sha256"] == "hash10"
