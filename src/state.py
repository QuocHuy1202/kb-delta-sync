"""Manifest state management and delta classification for article syncing."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.scraper import ScrapedArticle


@dataclass(frozen=True)
class DeltaPlan:
    """Categorized articles for a sync run."""

    added: list[ScrapedArticle]
    updated: list[ScrapedArticle]
    skipped: list[ScrapedArticle]


def load_manifest(manifest_path: Path) -> dict[str, dict[str, Any]]:
    """Load persisted article state from JSON, returning empty dict if missing."""
    if not manifest_path.exists():
        return {}
    raw = manifest_path.read_text(encoding="utf-8").strip()
    if not raw:
        return {}
    return json.loads(raw)


def save_manifest(manifest_path: Path, manifest: dict[str, dict[str, Any]]) -> None:
    """Persist article state to JSON with deterministic formatting."""
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def classify_articles(
    articles: list[ScrapedArticle],
    manifest: dict[str, dict[str, Any]],
) -> DeltaPlan:
    """Split scraped articles into added, updated, and skipped buckets."""
    added: list[ScrapedArticle] = []
    updated: list[ScrapedArticle] = []
    skipped: list[ScrapedArticle] = []

    for article in articles:
        key = str(article.article_id)
        prev = manifest.get(key)
        if prev is None:
            added.append(article)
        elif (
            prev.get("sha256") != article.sha256
            or prev.get("updated_at") != article.updated_at
        ):
            updated.append(article)
        else:
            skipped.append(article)

    return DeltaPlan(added=added, updated=updated, skipped=skipped)


def build_manifest_entry(
    article: ScrapedArticle,
    remote_file_id: str,
) -> dict[str, Any]:
    """Create a manifest record for a synced article."""
    return {
        "slug": article.slug,
        "title": article.title,
        "url": article.url,
        "updated_at": article.updated_at,
        "sha256": article.sha256,
        "remote_file_id": remote_file_id,
    }
