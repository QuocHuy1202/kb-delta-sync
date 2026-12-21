# KB Sync Agent (OptiBot Mini-Clone)

Automated pipeline that scrapes support articles from Zendesk Help Center into clean Markdown, detects daily deltas (`added` / `updated` / `skipped`), and programmatically syncs changes to a Google Gemini File Search Store.

## Setup

1. Create a Python 3.11+ environment and install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Copy `.env.sample` to `.env` and fill in your `GEMINI_API_KEY` (or `API_KEY`).
3. Run the initial sync to create the File Search Store and upload all docs via API:
   ```bash
   python main.py
   ```
   Copy the printed `VECTOR_STORE_ID` (`fileSearchStores/...`) into `.env` (and GitHub/cloud secrets for the daily job).

## Run Locally

- **Full delta sync (Python):**
  ```bash
  python main.py
  ```
- **Dry-run (scrape + delta diff without API calls):**
  ```bash
  python main.py --dry-run
  ```
- **Query assistant via CLI or Web UI:**
  ```bash
  python -m src.uploader --ask "How do I add a YouTube video?"
  python app.py   # opens http://127.0.0.1:8000
  ```
- **Docker (runs once and exits `0`):**
  ```bash
  docker build -t kb-sync-agent .
  docker run --rm -e API_KEY=... -e VECTOR_STORE_ID=fileSearchStores/... kb-sync-agent main.py
  ```
- **Unit tests:**
  ```bash
  pytest -v
  ```

## Chunking Strategy

Uses Gemini File Search **white-space chunking** configured programmatically via `ChunkingConfig` (`max_tokens_per_chunk=512`, `max_overlap_tokens=100`).
- **512 tokens** (Gemini File Search maximum) keeps multi-step support procedures and code blocks intact within a single chunk.
- **100-token overlap** preserves context across section boundaries so retrieval does not split step instructions from their headings or `url` metadata.

## Daily Job Logs

Scheduled daily at `02:00 UTC` via [.github/workflows/daily-sync.yml](.github/workflows/daily-sync.yml) (logs `added`, `updated`, `skipped`, and `chunks_embedded`, plus a `daily-sync-log` run artifact):
- Latest run logs: https://github.com/QuocHuy1202/kb-delta-sync/actions/runs/50712911858/job/156487305314
- All workflow runs: https://github.com/QuocHuy1202/kb-delta-sync/actions/workflows/daily-sync.yml

## Assistant Sanity Check

Prompt: `"How do I add a YouTube video?"`

![OptiBot Sanity Check](docs/sanity-check.png)
