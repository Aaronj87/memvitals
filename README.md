# MemVitals

**See what your agent remembers, and what it should forget.**

MemVitals is a local-first tool for inspecting, debugging, and cleaning
the persistent memory of an AI agent. Point it at a memory store you already
have, in JSON, JSONL, Markdown, CSV, or SQLite, and it shows you what is in
there: duplicates, possible contradictions, outdated entries, and suspicious
or injected content, with a transparent health score and a cleanup plan.

It is not another memory store. The frameworks (Mem0, Letta, Zep, Cognee and
others) are good at storing and retrieving memory. None of them grade an
existing store and tell you what to clean up first. That is the job here.
See [RESEARCH.md](RESEARCH.md) for the survey behind that claim.

> **A note on the name.** This project was renamed to **MemVitals** on
> 2026-12-08. Its original working name, "MemoryLens AI," turned out to be
> already in use by other projects, including one in this same niche, and
> a three round name screen of 50 candidates found MemVitals completely
> clear. See [RESEARCH.md](RESEARCH.md) and
> [NAME-SCREEN-2026-12-07.md](NAME-SCREEN-2026-12-07.md) for the findings.

## Screenshots

Screenshots are placeholders for now. Run the app, load a demo dataset, and
replace these with real captures before publishing.

- `docs/screenshots/dashboard.png` (to be recorded): health dashboard with
  score gauge, component bars, and stat cards.
- `docs/screenshots/graph.png` (to be recorded): knowledge graph with a
  duplicate pair and a possible contradiction highlighted.
- An animated demo GIF is also still to be recorded.

## Features

- **Import** JSON, JSONL, Markdown, CSV, and SQLite memory stores. SQLite
  databases are opened read-only. Original files are never modified.
- **Memory Health Score**, 0 to 100, from five published components (below).
- **Duplicate detection**, exact and near duplicates by normalized text
  similarity.
- **Contradiction Detector**: memories that state different values for the
  same subject and attribute, each with a plain explanation and a detection
  confidence. These are possible contradictions for review, never verdicts.
- **Outdated detection**: entries superseded by newer values, old facts, and
  temporary wording that never got cleaned up.
- **Memory Pollution Scanner**: instruction-like text, fake system messages,
  credential requests, gibberish, trivial entries, and mass-repeated entries
  sitting inside memory content, flagged for human review.
- **Knowledge graph**: memories linked to the people, projects, and topics
  they mention, with duplicate and contradiction edges highlighted.
- **Timeline** of memory creation, and a searchable, filterable memory table
  with a full inspection panel.
- **Cleanup Assistant**: suggested merges, archives, and reviews. You accept
  or dismiss each one. Nothing is changed automatically.
- **Working copy safety**: every edit, merge, archive, and delete happens on
  an isolated copy in the app. Destructive actions ask for confirmation.
  Export writes a new file.
- **Memory Time Machine**: diff two snapshots of the same store and see what
  was added, changed, or removed.
- **Memory Audit Report**: a print-ready report (print to PDF) with the
  score, its components, findings, and recommendations.
- **Demo mode**: two realistic demo datasets with planted problems load in
  one click. No API key, no configuration.
- **Optional AI provider**: any OpenAI-compatible endpoint, including local
  ones (Ollama, LM Studio), can write one clearly labeled narrative
  assessment. Every number and finding always comes from the deterministic
  engine, with or without a provider.

## Quick start

```bash
./run.sh
```

That creates a virtual environment, installs Flask (the only dependency),
and starts the app. Then open http://127.0.0.1:5000 and click a demo
dataset, or import your own memory file.

Without the script:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python app.py
```

Run the tests with:

```bash
.venv/bin/python -m pytest tests/ -q
```

## Supported formats, exactly

All formats normalize to one record shape: `id`, `content`, `category`,
`subject`, `attributes`, `entities`, `tags`, `source`, `confidence`,
`created_at`, `updated_at`. Field names are matched flexibly (for example
`text`, `memory`, or `value` all count as content; `type` or `kind` count as
category). Missing fields stay empty and count against the completeness
component of the health score.

- **JSON**: a list of objects, a single object, or an object with a
  `memories`, `records`, `items`, `data`, or `entries` list. Structured
  claims can be carried in an `attributes` object on a record, for example
  `{"subject": "AgentForge", "attributes": {"database": "PostgreSQL"}}`.
- **JSONL**: one JSON object per line, same fields. Lines that are not valid
  JSON are imported as plain text memories rather than dropped.
- **Markdown**: one memory per heading section, or per bullet in a list, or
  per block split by a horizontal rule. A heading becomes the subject.
  Leading lines like `source: chat` or `date: 2026-01-01` inside a section
  are read as metadata.
- **CSV**: a header row is required. A content column (`content`, `text`,
  `memory`, ...) must exist; other columns map by the same flexible names.
- **SQLite**: the database is opened with SQLite URI `mode=ro`, so writes
  are refused by SQLite itself. The adapter scores every table by how many
  memory-like columns it has, reads the best one, and reports the exact
  table and column mapping it used in the UI. Tables need a text content
  column to be considered.

## The health score

Score = 25 x (share of memories not in a duplicate pair)
      + 20 x (share not in a possible contradiction)
      + 25 x (metadata completeness: average share of records with a date,
              a source, and a category)
      + 15 x (share not flagged outdated)
      + 15 x (share not flagged by the pollution scanner)

The UI shows every component with its detail line, so the score can always
be checked by hand. A score is a summary of the deterministic findings, not
a judgment about whether the memories are true.

## How detection works, and its limits

- Duplicates use word-set (Jaccard) similarity on normalized text, with a
  0.75 threshold for near duplicates. Paraphrases with little word overlap
  will be missed.
- Contradictions come from structured `attributes` (high detection
  confidence) and from a small set of text patterns for single-valued
  claims: `X's manager/email/... is Y`, `X prefers Y`, `X works at Y`,
  `X lives in Y`, scheduling statements, and negation pairs. Deliberately
  excluded: generic "X is Y" and "X uses Y", which produced false
  contradictions in testing. Many real contradictions in free text will not
  match these patterns and will be missed. Findings say "possible" for a
  reason.
- Outdated means: superseded by a newer value for the same claim, or a fact
  or preference older than a year with no update, or wording like
  "temporary" still present after 30 days.
- Pollution patterns look for instruction-like strings, fake role messages,
  credential requests, concealment requests, trigger-and-action phrasing,
  gibberish (vowel share), trivial entries, and content stored three or
  more times. A flagged entry is a candidate for review, not proof of an
  attack. Some flags will be false positives on unusual but legitimate
  content.

## Privacy and safety model

- Local first: the app runs on your machine, stores working copies in its
  own memory only, and makes no network calls in demo mode.
- Originals are never modified. Imports read bytes; the SQLite adapter
  opens a read-only connection; edits act on the working copy; exports are
  new files. Tests assert the original file hash and timestamp are
  unchanged after import and after edits.
- Imported content is untrusted data. It is rendered as escaped text, never
  executed, and never followed as an instruction, by the app or by any
  optional AI call (the provider only receives aggregate counts).
- API keys come from environment variables only, are never stored, and are
  never sent to the browser.

## Optional AI provider

```bash
export MEMVITALS_AI_BASE_URL=http://127.0.0.1:11434/v1   # Ollama example
export MEMVITALS_AI_MODEL=llama3.1
export MEMVITALS_AI_API_KEY=        # only if the endpoint needs one
./run.sh
```

With a provider configured, an "AI assessment" button appears. It sends
aggregate counts (never memory content) to the endpoint and shows the
returned paragraph under an "AI-generated assessment" label, in the UI and
in the audit report. Everything else is unchanged.

## Architecture

```
Browser (vanilla JS, inline SVG graph and charts)
        |
Flask app (app.py): import, working copies, cleanup, diff, export, report
        |
memvitals package
  adapters.py   one adapter per format, behind a small contract
  analysis.py   duplicates, contradictions, outdated, pollution, health,
                graph, timeline, snapshot diff (all deterministic)
  store.py      isolated working copies
  report.py     print-ready audit report
  ai_provider.py  optional OpenAI-compatible narrative, env config only
```

See [docs/architecture.svg](docs/architecture.svg) and
[docs/adapters.md](docs/adapters.md) for the adapter contract and how a
future MCP memory server, Agent Kai export, or another framework can plug
in as a new adapter without touching the analysis engine.

## Demo datasets

In `demo_data/` (also copied to `examples/`):

- `personal_assistant_v1.json`: a personal assistant's memory with planted
  exact and near duplicates, an employer change, a manager contradiction
  with no date order, stale facts, and several pollution entries including
  a prompt injection string.
- `personal_assistant_v2.json`: the same store later. Two entries removed,
  two added, one changed. Use the Time Machine demo button to diff them.
- `coding_agent.jsonl`: a coding agent's memory with a structured
  contradiction (database: PostgreSQL vs SQLite), duplicates, a deprecated
  endpoint note, and an injected instruction entry.

## Limits

- Heuristic detection, tuned for precision over recall. It will miss things.
- Working copies live in server memory and are lost when the app restarts.
  Export before closing if you want to keep a cleaned dataset.
- Very large stores (tens of thousands of memories) will be slow: duplicate
  and contradiction checks compare pairs.
- Screenshots and an animated demo are still to be recorded (see above).

## License

MIT. See [LICENSE](LICENSE).
