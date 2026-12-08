# MemVitals

See what your AI agent remembers, and what it should forget: a local-first inspector for agent memory stores that finds duplicates, possible contradictions, outdated entries, and prompt-injection pollution.

![Python](https://img.shields.io/badge/python-3.12-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Language](https://img.shields.io/badge/language-Python-yellow)
[![CI](https://github.com/Aaronj87/memvitals/actions/workflows/ci.yml/badge.svg)](https://github.com/Aaronj87/memvitals/actions/workflows/ci.yml)

![MemVitals memory health dashboard for the coding agent demo dataset](docs/screenshots/02-findings.png)

## Overview

AI agents with persistent memory accumulate junk: the same fact saved three ways, a preference that was true last year, two memories that flatly contradict each other, and occasionally content that looks like an instruction smuggled into memory by a web page or a document. Most memory stores have no tooling to see any of this. You get a pile of JSON and a hope.

MemVitals opens a memory store read-only, copies it into an isolated working copy, and runs a set of deterministic checks over it: exact and near duplicates, possible contradictions (same subject, conflicting structured attributes or negated claims), stale entries superseded by newer ones, incomplete records, and pollution flags for instruction-like content. Everything is summarized in a health score whose components and point values are shown, not hidden. You can then clean up in the working copy: edit, archive, delete, merge duplicates, and apply suggested cleanups one at a time, then export the result. Your original file is never modified.

Findings are potential issues for review, not verified facts, and the UI says so. Contradiction detection is heuristic: it is good at structured conflicts and explicit negations, and it will miss subtle semantic ones. That honesty is deliberate.

## Key features

- **Five import formats**: JSON, JSONL, Markdown, CSV, and SQLite memory stores, normalized into one record model. See `docs/adapters.md` for the format mapping.
- **Health score with receipts**: completeness, contradictions, duplication, pollution, and staleness components, each with its point value and the counts behind it.
- **Duplicate detection**: exact matches plus near-duplicates by token similarity, grouped into pairs you can merge.
- **Possible contradiction detection**: structured attribute conflicts and negation-aware claim comparison, with a stated basis and confidence for each finding.
- **Pollution scanner**: flags memory records that look like injected instructions rather than facts.
- **Knowledge graph and timeline**: memories linked to the people, projects, and topics they mention; duplicates and contradictions drawn as edges; memories per month over time.
- **Memory Time Machine**: diff two snapshots of a store to see exactly which memories were added, changed, or removed. Two demo snapshots are built in for a one-click demo.
- **Safe cleanup**: everything happens in an isolated working copy. Edit, archive, delete, merge, apply cleanup suggestions, and export when satisfied. The source file is read once and never written.
- **Audit report**: a standalone HTML report of the findings for a dataset.
- **Optional AI assessment**: with an OpenAI-compatible endpoint configured, a model writes a short narrative assessment of the findings. It is labeled AI-generated, and the deterministic findings never depend on it.

## Installation and Quick Start

Requirements: Python 3.12 (CI uses 3.12) and Git. The only runtime dependency is Flask.

### Linux and macOS

```bash
git clone https://github.com/Aaronj87/memvitals.git
cd memvitals
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Or the launcher, which creates the virtualenv on first run:

```bash
bash run.sh
```

### Windows PowerShell

```powershell
git clone https://github.com/Aaronj87/memvitals.git
cd memvitals
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Or simply:

```powershell
.\run.ps1
```

Then open **http://127.0.0.1:5000** and click one of the demo datasets ("Coding agent memory" is the richest) to see a full audit immediately.

### Environment variables

All optional. They only enable the AI assessment feature.

| Variable | Purpose |
| --- | --- |
| `MEMVITALS_AI_BASE_URL` | Base URL of an OpenAI-compatible chat endpoint. |
| `MEMVITALS_AI_MODEL` | Model name for the assessment. |
| `MEMVITALS_AI_API_KEY` | Key for that endpoint, read from the environment at call time and never stored. |

The port is fixed at 5000 and the app binds to 127.0.0.1.

## Using MemVitals

**Run the demo.** Click "Coding agent memory" on the home page. The dashboard shows 18 memories with a health score, duplicate pairs, a possible contradiction, and pollution flags, plus the knowledge graph and timeline.

**Import your own store.** Use the file picker with a JSON, JSONL, Markdown, CSV, or SQLite export of an agent's memory. The file is read once; all work happens on a copy.

**Review findings.** Work through duplicates (merge), contradictions (edit or archive the loser), stale entries, and pollution flags. Every action is reversible until you export, because the working copy is disposable.

**Diff snapshots.** Load snapshot 1 of the personal assistant demo, then use the Time Machine to diff it against snapshot 2 and see what the agent learned, changed, and dropped.

**Export and report.** Export the cleaned working copy in the original format, and generate the HTML audit report if you need to share the findings.

## Screenshots

The start page with the three demo datasets:

![Start page](docs/screenshots/01-dashboard.png)

Cleanup view further down the audit page:

![Cleanup](docs/screenshots/03-cleanup.png)

## Technology stack

- Python 3.12, Flask 3, SQLite (as an import format and working storage)
- Vanilla HTML, CSS, and JavaScript frontend with hand-drawn SVG graph and charts
- pytest for tests, GitHub Actions for CI

## Architecture

- `app.py` is the Flask application and REST API.
- `memvitals/adapters.py` imports the five formats into the common record model in `memvitals/model.py`. `memvitals/analysis.py` runs the deterministic checks: duplicates, contradictions, staleness, completeness, and pollution.
- `memvitals/store.py` manages isolated working copies. `memvitals/report.py` renders the HTML audit report. `memvitals/ai_provider.py` is the optional OpenAI-compatible assessment client.

## API summary

| Endpoint | Purpose |
| --- | --- |
| `GET /api/config`, `GET /api/demos` | App configuration and demo list |
| `POST /api/demo/<key>` | Load a built-in demo dataset |
| `POST /api/import` | Import a memory store file |
| `GET /api/datasets/<id>` | Dataset records and findings |
| `POST /api/datasets/<id>/memories/<rid>/edit` / `/archive` / `/delete` | Working-copy cleanup |
| `POST /api/datasets/<id>/merge` | Merge duplicate records |
| `POST /api/datasets/<id>/cleanup/<rec_id>/apply` | Apply a cleanup suggestion |
| `POST /api/datasets/<id>/snapshot` | Save a snapshot of the working copy |
| `POST /api/datasets/<id>/demo-diff` | Diff against a demo snapshot |
| `GET /api/datasets/<id>/export`, `GET /api/datasets/<id>/report` | Export the working copy or the audit report |
| `POST /api/datasets/<id>/ai-assessment` | Optional AI narrative (needs provider env vars) |

## Running the tests

```bash
python -m pytest -q
```

The suite (17 tests) covers the adapters, duplicate and contradiction analysis, snapshot diffing, the working-copy store, and the HTTP API.

## Security and privacy

- **Local and offline by default**: binds to 127.0.0.1, no accounts, no telemetry. Nothing leaves the machine unless you configure the optional AI assessment endpoint, which receives a summary of findings (counts and score), not your raw memories.
- **Your files are never modified**: imports are read once into an isolated working copy. Exports are new files you choose to download.
- **Imported content is untrusted text**: memory records are rendered as text, never as markup, because memory stores can contain injected instructions. Finding them is the point of the tool.
- **No credentials stored**: the optional provider key is read from the environment at call time only.

## Current limitations

- Contradiction detection is heuristic. Structured conflicts and explicit negations are caught well; subtle semantic contradictions are not, and borderline pairs are labeled "possible" for human review.
- Working copies live in the app's memory for the session; restarting the app discards unexported cleanup work.
- The health score weights are fixed and opinionated. The components are shown so you can disagree with the total intelligently.
- Single-user local tool; no concurrent editing or sharing.

## License

MIT. See [LICENSE](LICENSE).
