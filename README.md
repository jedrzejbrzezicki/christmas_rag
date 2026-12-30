# Incremental RAG Data Platform (Phase 1)

    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt   # Python 3.11 or 3.12
    docker compose up -d --wait
    alembic upgrade head
    python -m app.database.seed
    python -m app.ingestion.sync      # first run downloads the embedding model

Tests (use a separate database, because they drop its tables):

    docker compose exec db createdb -U rag rag_test
    TEST_DATABASE_URL=postgresql+psycopg://rag:rag@localhost:5432/rag_test pytest

`.env.example` shows the DATABASE_URL format; export it to override the default.

## Decisions and limits
- One chunk per section. Headings are detected by a heuristic tuned to these manuals.
- One transaction per file; a failed file keeps its last good version.
- Files map to products by the model prefix in the file name.
- A rename counts as delete plus new. Run one sync at a time.
