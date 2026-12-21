"""Single entrypoint for the daily scrape -> delta-detect -> upload pipeline."""

from __future__ import annotations

import argparse
import logging
import sys

from src.config import get_settings
from src.scraper import scrape_to_directory
from src.state import (
    build_manifest_entry,
    classify_articles,
    load_manifest,
    save_manifest,
)
from src.uploader import VectorStoreUploader

logger = logging.getLogger(__name__)


def run_sync(dry_run: bool = False) -> int:
    """Execute one full delta-sync cycle and return process exit code."""
    settings = get_settings()

    articles = scrape_to_directory(
        output_dir=settings.articles_dir,
        base_url=settings.zendesk_base_url,
        min_articles=settings.min_articles,
    )
    manifest = load_manifest(settings.manifest_path)
    plan = classify_articles(articles, manifest)

    logger.info(
        "Delta detected: added=%d, updated=%d, skipped=%d",
        len(plan.added),
        len(plan.updated),
        len(plan.skipped),
    )

    if dry_run:
        logger.info("[DRY-RUN] Skipping Vector Store API uploads.")
        print(
            f"Sync complete (dry-run): added={len(plan.added)}, "
            f"updated={len(plan.updated)}, skipped={len(plan.skipped)}"
        )
        return 0

    delta_items = plan.added + plan.updated
    if not delta_items:
        logger.info("No changes detected; Vector Store is up to date.")
        print(
            f"Sync complete: added=0, updated=0, skipped={len(plan.skipped)}, "
            "chunks_embedded=0"
        )
        return 0

    uploader = VectorStoreUploader(
        api_key=settings.api_key,
        chunk_size_tokens=settings.chunk_size_tokens,
        chunk_overlap_tokens=settings.chunk_overlap_tokens,
    )
    vs_id = uploader.ensure_vector_store(settings.vector_store_id)

    total_chunks = 0
    for article in plan.added:
        if article.file_path is None:
            continue
        res = uploader.upload_file(vs_id, article.file_path)
        total_chunks += res.estimated_chunks
        manifest[str(article.article_id)] = build_manifest_entry(
            article, res.remote_file_id
        )

    for article in plan.updated:
        if article.file_path is None:
            continue
        key = str(article.article_id)
        old_file_id = (manifest.get(key) or {}).get("remote_file_id", "")
        if old_file_id:
            uploader.delete_file(vs_id, old_file_id)
        res = uploader.upload_file(vs_id, article.file_path)
        total_chunks += res.estimated_chunks
        manifest[key] = build_manifest_entry(article, res.remote_file_id)

    save_manifest(settings.manifest_path, manifest)

    summary = (
        f"Sync complete: added={len(plan.added)}, updated={len(plan.updated)}, "
        f"skipped={len(plan.skipped)}, chunks_embedded={total_chunks}, "
        f"vector_store_id={vs_id}"
    )
    logger.info(summary)
    print(summary)
    return 0


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(description="OptiBot KB daily delta sync")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Scrape and compute delta without calling Vector Store APIs",
    )
    args = parser.parse_args()
    sys.exit(run_sync(dry_run=args.dry_run))


if __name__ == "__main__":
    main()
