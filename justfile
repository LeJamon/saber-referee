default:
    @just --list

# Base + dev dependencies (no heavy CV libs).
install:
    uv sync

# Add the CV/ML stack for perception work (M2+).
install-cv:
    uv sync --extra cv

# Add the clip-download tool (yt-dlp) for `saberref ingest`.
install-ingest:
    uv sync --extra ingest

# Full test suite (no CV deps; CV tests are skipped).
test:
    uv run pytest

# Test suite including the CV-gated perception tests.
test-cv:
    uv run --extra cv pytest

# Just the right-of-way engine fixtures.
test-judge:
    uv run pytest tests/test_judge.py

fmt:
    uv run ruff format src tests

lint:
    uv run ruff check src tests
