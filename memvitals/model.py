"""Common memory record shape used across MemVitals.

Every importer normalizes whatever it reads into a plain dict with these
keys. Keeping records as dicts makes export a straight JSON round trip.

    id          str         stable identifier (from the source, or generated)
    content     str         the memory text itself
    category    str | None  fact, preference, event, procedure, note, ...
    subject     str | None  who or what the memory is about, if known
    attributes  dict        structured key/value claims, if the source has them
    entities    list[str]   people, projects, topics, events mentioned
    tags        list[str]
    source      str | None  where the memory came from
    confidence  float|None  0..1 if the source provides it
    created_at  str | None  ISO date or datetime string
    updated_at  str | None
    archived    bool        working-copy state only
"""

import hashlib

FIELDS = (
    "id", "content", "category", "subject", "attributes", "entities",
    "tags", "source", "confidence", "created_at", "updated_at", "archived",
)


def make_record(content, **kw):
    rec = {
        "id": kw.get("id") or _gen_id(content, kw.get("created_at")),
        "content": content or "",
        "category": kw.get("category"),
        "subject": kw.get("subject"),
        "attributes": kw.get("attributes") or {},
        "entities": list(kw.get("entities") or []),
        "tags": list(kw.get("tags") or []),
        "source": kw.get("source"),
        "confidence": kw.get("confidence"),
        "created_at": kw.get("created_at"),
        "updated_at": kw.get("updated_at"),
        "archived": bool(kw.get("archived", False)),
    }
    return rec


def _gen_id(content, created_at):
    h = hashlib.sha1(((created_at or "") + "|" + (content or "")).encode("utf-8"))
    return "mem-" + h.hexdigest()[:10]
