"""Unit tests for HTML cleaning, Markdown conversion, and slug derivation."""

from src.scraper import build_article_markdown, clean_html_to_markdown, derive_slug


def test_clean_html_strips_nav_ads_and_preserves_structure() -> None:
    raw_html = """
    <nav><a href="/home">Home</a></nav>
    <div class="sidebar">Sidebar noise</div>
    <script>alert("xss")</script>
    <h2>Step 1: Configure</h2>
    <p>Visit the <a href="/hc/en-us/articles/123">Setup Guide</a>.</p>
    <pre><code class="language-python">print("hello")</code></pre>
    <footer>Copyright</footer>
    """
    md = clean_html_to_markdown(raw_html)

    assert "Home" not in md
    assert "Sidebar noise" not in md
    assert "alert" not in md
    assert "Copyright" not in md
    assert "## Step 1: Configure" in md
    assert "[Setup Guide](/hc/en-us/articles/123)" in md
    assert "```python\nprint(\"hello\")\n```" in md


def test_derive_slug_from_url_and_fallback() -> None:
    assert (
        derive_slug({"id": 42, "html_url": "https://example.com/articles/42-YouTube-Setup"})
        == "42-youtube-setup"
    )
    assert derive_slug({"id": 7, "title": "Hello World!"}) == "7-hello-world"


def test_build_article_markdown_includes_frontmatter_and_hash() -> None:
    article = {
        "id": 1001,
        "title": "Add YouTube Video",
        "html_url": "https://support.optisigns.com/hc/en-us/articles/1001-add-youtube",
        "updated_at": "2026-12-01T10:00:00Z",
        "body": "<p>Paste the YouTube URL.</p>",
    }
    scraped = build_article_markdown(article)

    assert scraped.article_id == 1001
    assert scraped.slug == "1001-add-youtube"
    assert "url: https://support.optisigns.com/hc/en-us/articles/1001-add-youtube" in scraped.markdown
    assert "# Add YouTube Video" in scraped.markdown
    assert "Paste the YouTube URL." in scraped.markdown
    assert len(scraped.sha256) == 64
