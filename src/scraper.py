"""Zendesk Help Center scraper and HTML-to-Markdown normalizer."""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup, Tag
from markdownify import MarkdownConverter

from src.config import DEFAULT_ZENDESK_URL, get_settings

logger = logging.getLogger(__name__)

UNWANTED_TAGS = ("nav", "aside", "script", "style", "iframe", "noscript", "header", "footer")
REQUEST_TIMEOUT_SEC = 20


@dataclass(frozen=True)
class ScrapedArticle:
    """Normalized article metadata and rendered Markdown content."""

    article_id: int
    slug: str
    title: str
    url: str
    updated_at: str
    sha256: str
    markdown: str
    file_path: Path | None = None


class _CleanMarkdownConverter(MarkdownConverter):
    """Custom converter that preserves fenced code block languages."""

    def convert_pre(self, el: Tag, text: str, parent_tags: set[str]) -> str:
        code_el = el.find("code")
        lang = ""
        if code_el and isinstance(code_el, Tag):
            for cls in code_el.get("class") or []:
                if cls.startswith(("language-", "lang-")):
                    lang = cls.split("-", 1)[1]
                    break
        code_text = el.get_text().strip("\n")
        return f"\n\n```{lang}\n{code_text}\n```\n\n"


def _strip_unwanted_html(soup: BeautifulSoup) -> None:
    """Remove navigation, ads, scripts, and empty wrapper tags in place."""
    for tag_name in UNWANTED_TAGS:
        for tag in soup.find_all(tag_name):
            tag.decompose()

    # Remove common Zendesk/ad boilerplate containers if present
    for el in soup.find_all(attrs={"class": re.compile(r"(^|\s)(nav|sidebar|ad|ads|promo|cookie)(\s|$)", re.I)}):
        el.decompose()


def clean_html_to_markdown(html: str) -> str:
    """Convert raw article HTML into clean, normalized Markdown."""
    if not html or not html.strip():
        return ""

    soup = BeautifulSoup(html, "html.parser")
    _strip_unwanted_html(soup)

    raw_md = _CleanMarkdownConverter(heading_style="ATX", bullets="-").convert_soup(soup)
    lines = [line.rstrip() for line in raw_md.splitlines()]
    normalized = "\n".join(lines)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized).strip()
    return normalized


def derive_slug(article: dict[str, Any]) -> str:
    """Build a safe filename slug from html_url or title."""
    html_url = article.get("html_url") or ""
    path_parts = [p for p in urlparse(html_url).path.split("/") if p]
    if path_parts:
        candidate = path_parts[-1]
    else:
        candidate = f"{article.get('id', 'article')}-{article.get('title', 'untitled')}"

    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", candidate).strip("-").lower()
    return slug or str(article.get("id", "article"))


def _escape_yaml_str(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def build_article_markdown(article: dict[str, Any]) -> ScrapedArticle:
    """Convert a raw Zendesk article payload into a ScrapedArticle."""
    article_id = int(article["id"])
    title = (article.get("title") or "Untitled").strip()
    url = (article.get("html_url") or "").strip()
    updated_at = (article.get("updated_at") or "").strip()
    slug = derive_slug(article)

    body_md = clean_html_to_markdown(article.get("body") or "")
    content_body = f"# {title}\n\n{body_md}".strip()
    content_hash = hashlib.sha256(content_body.encode("utf-8")).hexdigest()

    frontmatter = "\n".join(
        [
            "---",
            f"article_id: {article_id}",
            f'title: "{_escape_yaml_str(title)}"',
            f"url: {url}",
            f"updated_at: {updated_at}",
            f"sha256: {content_hash}",
            "---",
        ]
    )
    full_markdown = f"{frontmatter}\n\n{content_body}\n"

    return ScrapedArticle(
        article_id=article_id,
        slug=slug,
        title=title,
        url=url,
        updated_at=updated_at,
        sha256=content_hash,
        markdown=full_markdown,
    )


def fetch_articles(
    base_url: str = DEFAULT_ZENDESK_URL,
    min_articles: int = 40,
    session: requests.Session | None = None,
) -> list[dict[str, Any]]:
    """Fetch published, non-empty articles from Zendesk Help Center API."""
    http = session or requests.Session()
    http.headers.setdefault("User-Agent", "kb-sync-agent/1.0")

    collected: list[dict[str, Any]] = []
    next_url: str | None = f"{base_url}?per_page=50"

    while next_url and len(collected) < min_articles:
        resp = http.get(next_url, timeout=REQUEST_TIMEOUT_SEC)
        resp.raise_for_status()
        payload = resp.json()

        for item in payload.get("articles", []):
            if item.get("draft"):
                continue
            if not (item.get("body") or "").strip():
                continue
            collected.append(item)
            if len(collected) >= min_articles:
                break

        next_url = payload.get("next_page")

    return collected


def scrape_to_directory(
    output_dir: Path,
    base_url: str = DEFAULT_ZENDESK_URL,
    min_articles: int = 40,
) -> list[ScrapedArticle]:
    """Fetch, normalize, and write articles as <slug>.md files."""
    output_dir.mkdir(parents=True, exist_ok=True)
    raw_articles = fetch_articles(base_url=base_url, min_articles=min_articles)

    results: list[ScrapedArticle] = []
    for raw in raw_articles:
        scraped = build_article_markdown(raw)
        target_path = output_dir / f"{scraped.slug}.md"
        target_path.write_text(scraped.markdown, encoding="utf-8")
        results.append(
            ScrapedArticle(
                article_id=scraped.article_id,
                slug=scraped.slug,
                title=scraped.title,
                url=scraped.url,
                updated_at=scraped.updated_at,
                sha256=scraped.sha256,
                markdown=scraped.markdown,
                file_path=target_path,
            )
        )

    logger.info("Scraped %d articles into %s", len(results), output_dir)
    return results


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    settings = get_settings()
    articles = scrape_to_directory(
        output_dir=settings.articles_dir,
        base_url=settings.zendesk_base_url,
        min_articles=settings.min_articles,
    )
    print(f"Total articles saved: {len(articles)}")
