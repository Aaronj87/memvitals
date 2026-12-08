# Adapter architecture

Every memory source reaches the analysis engine through an adapter. An
adapter turns one source format into the common record shape described in
`memvitals/model.py`. The engine, the UI, and the report never know which
format a dataset came from.

## The contract

```python
from memvitals.adapters import MemoryAdapter
from memvitals.model import make_record


class MyAdapter(MemoryAdapter):
    name = "myformat"            # shown in import info
    extensions = (".xyz",)       # file extensions this adapter claims

    def load(self, raw_bytes, filename):
        """Return (records, info).

        records: list of dicts built with make_record() or normalize_row().
        info:    dict describing what was read (row counts, mappings),
                 shown to the user so they can check the interpretation.

        Rules:
          * Read only. Never write to the source.
          * Imported content is untrusted data. Return text, never code.
          * Raise ValueError with a plain message for unreadable input.
        """
        ...
```

Register the adapter by adding it to the list at the bottom of
`memvitals/adapters.py`. That is the only wiring step.

## Skeleton: an MCP memory server adapter

A future adapter for a live MCP memory server would not read file bytes; it
would be registered as a named source instead of by extension. The shape of
the work is the same:

```python
class McpMemoryAdapter:
    name = "mcp-memory"

    def __init__(self, client):
        self.client = client  # an MCP client connected to a memory server

    def load_from_server(self, resource_uri):
        rows = self.client.read_resource(resource_uri)  # untrusted data
        records = [normalize_row(row, source=self.name) for row in rows]
        return [r for r in records if r], {"format": "mcp", "rows_seen": len(rows)}
```

The same pattern fits an Agent Kai memory export, a hosted API dump, or a
vector store export: fetch rows, normalize them, hand them to the engine.
Nothing else in the app changes.

## Why this shape

Memory formats multiply faster than inspection tools. Keeping import behind
one small contract means a new source is an afternoon of work, and the
health score, detectors, graph, and report all apply to it immediately.
