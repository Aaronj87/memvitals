"""Import adapters.

Every supported format is imported through a MemoryAdapter subclass. The
adapter contract is small so future sources (an MCP memory server, another
agent framework, a hosted API export) can plug in without touching the rest
of the app:

    class MyAdapter(MemoryAdapter):
        name = "myformat"
        extensions = (".xyz",)
        def load(self, raw_bytes, filename): -> (records, info_dict)

Rules every adapter follows:
  * It reads bytes in memory. It never writes to the source file.
  * The SQLite adapter opens the database file read-only (URI mode=ro).
  * Imported content is untrusted data. Adapters return text, never code,
    and nothing in an import is ever executed or followed as instruction.

info_dict describes what was read (row counts, table/column mapping for
SQLite) so the UI can show the user exactly how their file was interpreted.
"""

import csv
import io
import json
import os
import re
import sqlite3
import tempfile

from .model import make_record

CONTENT_KEYS = ("content", "text", "memory", "value", "body", "note", "fact", "message")
ID_KEYS = ("id", "memory_id", "uuid", "key")
CATEGORY_KEYS = ("category", "type", "kind", "memory_type")
SUBJECT_KEYS = ("subject", "about", "entity")
SOURCE_KEYS = ("source", "origin", "author")
CREATED_KEYS = ("created_at", "created", "timestamp", "date", "time")
UPDATED_KEYS = ("updated_at", "updated", "modified_at")
CONFIDENCE_KEYS = ("confidence", "score", "certainty")
ENTITIES_KEYS = ("entities", "people", "mentions")
TAGS_KEYS = ("tags", "labels", "topics")


def _pick(row, keys):
    for k in keys:
        if k in row and row[k] not in (None, ""):
            return row[k]
    return None


def _as_list(value):
    if value is None:
        return []
    if isinstance(value, list):
        return [str(v) for v in value]
    if isinstance(value, str):
        return [p.strip() for p in re.split(r"[,;]", value) if p.strip()]
    return [str(value)]


def _as_float(value):
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return f if 0.0 <= f <= 1.0 else None


def _as_date(value):
    if value is None:
        return None
    s = str(value).strip()
    return s or None


def normalize_row(row, default_source=None):
    """Map one source object (dict) onto the common record shape."""
    if isinstance(row, str):
        return make_record(row, source=default_source)
    if not isinstance(row, dict):
        return None
    content = _pick(row, CONTENT_KEYS)
    if content is None:
        # A row with structured attributes but no text field: render the
        # attributes as the content so nothing is silently dropped.
        attrs = row.get("attributes") if isinstance(row.get("attributes"), dict) else {}
        if attrs:
            subject = _pick(row, SUBJECT_KEYS) or "Record"
            content = "; ".join(f"{subject} {k} is {v}" for k, v in attrs.items())
        else:
            return None
    attrs = row.get("attributes")
    if not isinstance(attrs, dict):
        attrs = {}
    return make_record(
        str(content),
        id=_pick(row, ID_KEYS),
        category=_pick(row, CATEGORY_KEYS),
        subject=_pick(row, SUBJECT_KEYS),
        attributes=attrs,
        entities=_as_list(_pick(row, ENTITIES_KEYS)),
        tags=_as_list(_pick(row, TAGS_KEYS)),
        source=_pick(row, SOURCE_KEYS) or default_source,
        confidence=_as_float(_pick(row, CONFIDENCE_KEYS)),
        created_at=_as_date(_pick(row, CREATED_KEYS)),
        updated_at=_as_date(_pick(row, UPDATED_KEYS)),
    )


class MemoryAdapter:
    name = "base"
    extensions = ()

    def load(self, raw, filename):
        raise NotImplementedError


class JsonAdapter(MemoryAdapter):
    name = "json"
    extensions = (".json",)

    def load(self, raw, filename):
        data = json.loads(raw.decode("utf-8"))
        rows = _json_rows(data)
        records = [r for r in (normalize_row(x, filename) for x in rows) if r]
        return records, {"format": "json", "rows_seen": len(rows)}


def _json_rows(data):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("memories", "records", "items", "data", "entries"):
            if isinstance(data.get(key), list):
                return data[key]
        return [data]
    return [data]


class JsonlAdapter(MemoryAdapter):
    name = "jsonl"
    extensions = (".jsonl", ".ndjson")

    def load(self, raw, filename):
        records, seen, bad = [], 0, 0
        for line in raw.decode("utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line:
                continue
            seen += 1
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                bad += 1
                records.append(make_record(line, source=filename))
                continue
            rec = normalize_row(row, filename)
            if rec:
                records.append(rec)
        return records, {"format": "jsonl", "rows_seen": seen, "unparsed_lines": bad}


class CsvAdapter(MemoryAdapter):
    name = "csv"
    extensions = (".csv",)

    def load(self, raw, filename):
        text = raw.decode("utf-8", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        rows = list(reader)
        records = [r for r in (normalize_row(x, filename) for x in rows) if r]
        return records, {
            "format": "csv",
            "rows_seen": len(rows),
            "columns": reader.fieldnames or [],
        }


class MarkdownAdapter(MemoryAdapter):
    """Markdown memory files: one memory per heading section, or per bullet
    in a list, or per block separated by a horizontal rule. A heading becomes
    the subject. Front matter lines like `source: x` inside a section are
    read as metadata when present."""

    name = "markdown"
    extensions = (".md", ".markdown", ".txt")

    def load(self, raw, filename):
        text = raw.decode("utf-8", errors="replace")
        records = []
        for subject, body in _md_sections(text):
            meta, content = _md_meta(body)
            if not content:
                continue
            records.append(make_record(
                content,
                subject=subject,
                category=meta.get("category"),
                source=meta.get("source") or filename,
                created_at=meta.get("created_at") or meta.get("date"),
                tags=_as_list(meta.get("tags")),
            ))
        return records, {"format": "markdown", "rows_seen": len(records)}


def _md_sections(text):
    sections = []
    current_subject = None
    buf = []
    in_fence = False

    def flush():
        if buf and any(line.strip() for line in buf):
            sections.append((current_subject, "\n".join(buf).strip()))

    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_fence = not in_fence
            buf.append(line)
            continue
        if not in_fence and re.match(r"^#{1,6}\s+", line):
            flush()
            buf = []
            current_subject = re.sub(r"^#{1,6}\s+", "", line).strip()
            continue
        if not in_fence and re.match(r"^\s*(-{3,}|\*{3,})\s*$", line):
            flush()
            buf = []
            current_subject = None
            continue
        buf.append(line)
    flush()

    # Bullet lists with no headings: each bullet is its own memory.
    if len(sections) == 1 and sections[0][0] is None:
        body = sections[0][1]
        bullets = [b.strip() for b in re.split(r"\n\s*[-*]\s+", "\n" + body) if b.strip()]
        if len(bullets) > 1 and all(len(b) < 2000 for b in bullets):
            return [(None, b) for b in bullets]
    return sections


def _md_meta(body):
    meta = {}
    kept = []
    for line in body.splitlines():
        m = re.match(r"^(source|category|created_at|date|tags)\s*:\s*(.+)$", line.strip(), re.I)
        if m and not kept:
            meta[m.group(1).lower()] = m.group(2).strip()
        else:
            kept.append(line)
    return meta, "\n".join(kept).strip()


class SqliteAdapter(MemoryAdapter):
    """SQLite stores. The database file is written to a temp file only so
    sqlite3 can open it, and it is opened with URI mode=ro, so SQLite itself
    refuses writes. The temp file is deleted after import. The original file
    is never opened for writing and never modified.

    Table choice: every table is scored by how many memory-like columns it
    has (a text/content column counts most). The best table wins, and the
    mapping used is returned in the info dict and shown to the user.
    """

    name = "sqlite"
    extensions = (".db", ".sqlite", ".sqlite3")

    def load(self, raw, filename):
        fd, tmp = tempfile.mkstemp(suffix=".db")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(raw)
            conn = sqlite3.connect(f"file:{tmp}?mode=ro", uri=True)
            try:
                return self._read(conn, filename)
            finally:
                conn.close()
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    def _read(self, conn, filename):
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        best = None
        for table in tables:
            cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table!r})")]
            content_col = next((c for c in cols if c.lower() in CONTENT_KEYS), None)
            if content_col is None:
                continue
            score = 1 + sum(1 for group in (ID_KEYS, CATEGORY_KEYS, CREATED_KEYS,
                                            SOURCE_KEYS, SUBJECT_KEYS)
                            if any(c.lower() in group for c in cols))
            count = conn.execute(f"SELECT COUNT(*) FROM {table!r}").fetchone()[0]
            if best is None or (score, count) > (best[0], best[1]):
                best = (score, count, table, cols)
        if best is None:
            return [], {"format": "sqlite", "rows_seen": 0,
                        "note": "No table with a text/content column was found."}
        _, _, table, cols = best
        lower = {c.lower(): c for c in cols}

        def col(keys):
            for k in keys:
                if k in lower:
                    return lower[k]
            return None

        mapping = {
            "content": col(CONTENT_KEYS), "id": col(ID_KEYS),
            "category": col(CATEGORY_KEYS), "subject": col(SUBJECT_KEYS),
            "source": col(SOURCE_KEYS), "created_at": col(CREATED_KEYS),
            "updated_at": col(UPDATED_KEYS), "confidence": col(CONFIDENCE_KEYS),
            "entities": col(ENTITIES_KEYS), "tags": col(TAGS_KEYS),
        }
        select_cols = [c for c in set(mapping.values()) if c]
        rows = conn.execute(
            f"SELECT {', '.join(repr(c) for c in select_cols)} FROM {table!r}").fetchall()
        records = []
        for row in rows:
            raw_row = dict(zip(select_cols, row))
            inv = {v: k for k, v in mapping.items() if v}
            norm = {inv[c]: v for c, v in raw_row.items()}
            rec = normalize_row(norm, filename)
            if rec:
                records.append(rec)
        return records, {
            "format": "sqlite", "rows_seen": len(rows), "table": table,
            "column_mapping": {k: v for k, v in mapping.items() if v},
            "tables_seen": tables,
        }


ADAPTERS = {}


def _register(adapter):
    for ext in adapter.extensions:
        ADAPTERS[ext] = adapter


for _a in (JsonAdapter(), JsonlAdapter(), CsvAdapter(), MarkdownAdapter(), SqliteAdapter()):
    _register(_a)


def import_bytes(raw, filename):
    ext = os.path.splitext(filename or "")[1].lower()
    adapter = ADAPTERS.get(ext)
    if adapter is None:
        raise ValueError(f"Unsupported file type: {ext or filename}. "
                         f"Supported: {', '.join(sorted(ADAPTERS))}")
    records, info = adapter.load(raw, filename)
    info["adapter"] = adapter.name
    return records, info
