# Changelog

## [0.1.2] — 2026-11-30

### Added
- **Export `.md`**: right-click any `.umd` file (Explorer, editor, or tab) → **Export .md** to write a standard Markdown file next to the source. Converts every visual component (nested cards/columns, charts, tables, pipelines, progress, callouts, tasks, images) and inline style spans into portable GFM.
- **Export `.umd`**: right-click any `.md`/`.markdown` file → **Export .umd** to create the matching UMD file in the same folder as the source.
- CLI: `umd export-md` and `umd export-umd`, both writing beside the source by default and accepting `-o/--out`.
- New `tests/test_export_md.py` (35 tests): every visual and textual element in both directions, nested components, table alignment/escaped pipes, CRLF, idempotence, CLI, VS Code menu declarations, JS ↔ Python parity, and rendering of both exported formats. 137 tests total.

### Fixed
- Nested components no longer leak raw UMD tags into exported Markdown, `[COLUMNS]` with multi-line cards exports as readable blocks instead of one escaped mega-cell, and empty `[TABLE]`/`[CHART]` blocks keep their titles.

---

## [0.0.9] — unreleased

### Tests
- 100 tests, all passing locally: parser, rendering, roundtrip, security, editing, charts, CLI, browser E2E, fuzzing and performance guards.
- Coverage 76.07% (branch), threshold >= 75%.
- Added `tests/e2e/` Playwright suite for `editor.html` (render/serialize, block insertion, editing, undo/redo, theme, charts, tables, images).
- Added `tests/test_fuzz.py` with Hypothesis (parser never raises on arbitrary input, source text preserved).
- Added `tests/test_performance.py` and `benchmarks/bench_parse.py` with a recorded baseline (`benchmarks/baseline.json`).

### Quality
- Added CI workflow with Python matrix and coverage upload.
- Added dedicated E2E workflow (Chromium install + `pytest tests/e2e`).
- Added scheduled/manual mutation testing workflow (mutmut on Linux).
- Added ruff configuration and pre-commit hooks.
- Added test strategy, contribution, security and changelog documentation (English + pt-BR versions).
- Added README.pt-BR.md as a separate Portuguese version.

---

Versão em português: [CHANGELOG.pt-BR.md](CHANGELOG.pt-BR.md)
