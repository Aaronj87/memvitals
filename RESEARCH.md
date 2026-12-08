# Research notes: agent memory tools and the MemoryLens name

Written 7 December 2026, before development. Sources are public web pages and
project documentation found by search on that date.

**Rename note (2026-12-08):** this project was renamed from the working
name "MemoryLens AI" to **MemVitals** on 2026-12-08, a name Aaron chose
from a three round screen of 50 candidates (see NAME-SCREEN-2026-12-07.md)
that found MemVitals completely clear. The original working name turned
out to be already used in this exact niche (see the name check below). The
name check section below is kept as the historical record of why the
original working name was dropped.

## What already exists

### Memory frameworks (they store memory; inspection is a side feature)

- **Mem0** is the most widely used memory layer. An LLM extracts facts from
  conversations and stores them in vector and optional graph stores. It has a
  dashboard for browsing stored memories, but auditing means looking through
  that dashboard. There is no published memory health score, no duplicate or
  contradiction report, and no offline inspection of an exported store.
  Extraction itself is the product, not inspection.
- **Letta (formerly MemGPT)** is an agent runtime where the agent edits its
  own memory blocks. Memory is inspectable and editable through the runtime,
  and its newer MemFS work keeps memory as git backed files. Inspection is
  tied to running Letta agents; it is not a neutral tool for opening another
  system's memory export and grading it.
- **Zep / Graphiti** builds a temporal knowledge graph from conversations,
  with validity windows on facts, plus a graph explorer. It handles "this fact
  stopped being true" well inside its own graph. It is a context platform you
  adopt, not an inspector you point at an arbitrary JSON, Markdown, CSV, or
  SQLite memory file.
- **Cognee** turns documents and data into knowledge graphs and offers a
  knowledge graph UI for exploring what it extracted. The graph view is for
  navigation of its own extraction pipeline, not for finding duplicates,
  contradictions, stale entries, or injected content in a memory store.
- **Plain file memory** (Markdown notes, JSONL logs, SQLite stores, the MCP
  reference memory server) is common in practice. It is human readable, but
  nothing grades it: duplicates, contradictions, and prompt injection strings
  sitting inside memory files are invisible until they cause a bad answer.

### The gap

None of the tools above answer the question a developer actually asks after
a few months of agent use: "What is in this memory store, how much of it is
duplicated, stale, contradictory, or junk, and what should I clean up first?"
They are storage and retrieval systems. Inspection, health grading, and
cleanup of an existing store, in a format neutral way, is largely unserved.

## Name check: MemoryLens and MemoryLens AI

Risk found, and it is not small.

- A GitHub project already published under the name **MemoryLens** is
  described in research catalogues as "observability and debugging for AI
  agent memory" with scores and diffs. That is the same name in the same
  niche as this project.
- **MemLens** (one word shorter) is a published academic system, "A
  Value-Aware Memory Management System with Interactive Analytics for
  LLM-based Agents" (PVLDB 2026), with public source code. A searcher looking
  for an agent memory analytics tool can land on it.
- **MemoryLens MCP** is an unrelated but active open source project (a .NET
  memory profiler published on npm and NuGet under the MemoryLens name). It
  is a different field (runtime heap profiling), but it holds the npm and
  NuGet names and shows up in the same searches.
- No registered trademark for "MemoryLens" in software was confirmed from
  web search alone. This search cannot rule one out; it is not a legal
  clearance.

Conclusion: build under the working name as instructed, but a rename is
advisable before any public launch, and this risk is stated in the README.

## Differentiation

MemoryLens AI (this project) is deliberately not another memory store.

1. **Format neutral inspection.** It opens the memory you already have:
   JSON, JSONL, Markdown, CSV, and SQLite, read only, and grades it.
2. **A transparent health score.** Duplication, contradictions, metadata
   completeness, staleness, and pollution, each shown as a component with a
   published formula. No black box score.
3. **Findings are labeled as potential issues.** Every duplicate,
   contradiction, and pollution flag is a deterministic heuristic result for
   human review, never presented as a verified fact.
4. **Working copy safety model.** Originals are never modified. All cleanup
   happens on an isolated copy, with confirmation before destructive steps,
   and the cleaned result is exported as a new file.
5. **Snapshot diffing.** A Time Machine view shows what was added, changed,
   or removed between two snapshots of the same store.
6. **Pollution scanning.** Memory files are a real prompt injection surface.
   The scanner flags instruction-like and suspicious entries sitting inside
   memory content, and the app itself treats all imported content as
   untrusted text.
7. **Local first, no key required.** The full inspection feature set runs
   offline with no AI provider. An optional provider only writes a labeled
   narrative assessment.
