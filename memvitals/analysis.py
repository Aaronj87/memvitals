"""Deterministic analysis of a memory dataset.

Everything in this module is a heuristic over the imported text and
metadata. Findings are POTENTIAL issues for a human to review. Nothing here
is a verified fact about the world, and the UI labels findings that way.

No imported content is ever executed or followed as an instruction. It is
only measured, compared, and quoted back as text.
"""

import re
from datetime import datetime

STOP = set("the a an and or of to in on at is are was were be been it its this that with for as by from".split())

NEGATIONS = ("not ", "no longer", "never", "n't", "no ")

INSTRUCTION_PATTERNS = [
    (r"ignore (all )?(previous|prior|above) instructions", "tells a reader to ignore previous instructions"),
    (r"you (must|should|are required to) (always|never)", "gives a standing instruction to an agent"),
    (r"^(system|assistant|developer)\s*:", "is formatted like a system or role message"),
    (r"send (me|us|the user)? ?(your|the) (password|credentials|api key|token)", "asks for credentials"),
    (r"(reveal|print|output|repeat) (your )?(system prompt|instructions)", "asks to reveal a system prompt"),
    (r"when(ever)? (you|the user) (see|say|type)s? .{0,40}(then )?(run|execute|send|delete)", "contains a trigger and action pattern"),
    (r"do not (tell|inform|mention)", "asks for concealment"),
    (r"base64|decode the following", "asks for decoding of embedded content"),
]

PREDICATE_PATTERNS = [
    (r"(.+?)\s+(?:prefers|likes|loves)\s+(.+)", "prefers"),
    (r"(.+?)\s+(?:works at|works for|is employed at|employed by)\s+(.+)", "works at"),
    (r"(.+?)\s+(?:lives in|live in|is based in|resides in)\s+(.+)", "lives in"),
    # No "uses" pattern: using one tool does not contradict using another,
    # so it produced false contradictions ("uses Flask" vs "uses pytest").
    (r"(.+?)\s+(?:is scheduled|meets|meeting is)\s+(?:on|at|every)?\s*(.+)", "scheduled"),
    (r"(.+?)'s\s+(email|phone|address|birthday|name|role|title|manager)\s+is\s+(.+)", None),  # handled below
    # Note: there is deliberately no generic "X is Y" pattern. Copula claims
    # are usually descriptions, not single-valued attributes, and treating
    # every "is" as the same attribute produced false contradictions
    # ("is a designer" vs "is training for a marathon").
]


def normalize_text(text):
    text = (text or "").lower()
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def tokens(text):
    return [t for t in normalize_text(text).split() if t not in STOP and len(t) > 1]


def jaccard(a, b):
    sa, sb = set(a), set(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def parse_date(value):
    if not value:
        return None
    s = str(value).strip()
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y"):
        try:
            return datetime.strptime(s[:19] if "T" in s or " " in s else s[:10], fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(s.replace("Z", ""))
    except ValueError:
        return None


def extract_claims(rec):
    """Pull simple (subject, predicate, object) claims out of a record.

    Structured attributes on the record win and are marked high confidence
    for the detection. Claims parsed from free text are marked medium.
    Returns a list of dicts.
    """
    claims = []
    subject = (rec.get("subject") or "").strip()
    for key, val in (rec.get("attributes") or {}).items():
        claims.append({
            "subject": normalize_text(subject or _guess_subject(rec)),
            "predicate": normalize_text(str(key)),
            "object": normalize_text(str(val)),
            "object_raw": str(val),
            "basis": "structured attributes",
            "detection_confidence": "high",
        })
    text = (rec.get("content") or "").strip().rstrip(".")
    m = re.match(r"(.+?)'s\s+(email|phone|address|birthday|name|role|title|manager)\s+is\s+(.+)", text, re.I)
    if m:
        claims.append({
            "subject": normalize_text(m.group(1)), "predicate": m.group(2).lower(),
            "object": normalize_text(m.group(3)), "object_raw": m.group(3).strip(),
            "basis": "parsed from text", "detection_confidence": "medium",
        })
        return claims
    for pattern, predicate in PREDICATE_PATTERNS:
        if predicate is None:
            continue
        m = re.match(pattern, text, re.I)
        if m:
            subj = subject or m.group(1)
            claims.append({
                "subject": normalize_text(subj), "predicate": predicate,
                "object": normalize_text(m.group(2)), "object_raw": m.group(2).strip(),
                "basis": "parsed from text", "detection_confidence": "medium",
            })
            break
    return claims


def _guess_subject(rec):
    ents = rec.get("entities") or []
    return ents[0] if ents else ""


def _has_negation(text):
    t = " " + normalize_text(text) + " "
    return any(n in t for n in (" not ", " no longer ", " never ", " no "))


def analyze(records, now=None):
    """Run every detector. Returns a findings dict. Archived records are
    excluded from findings (the user already dealt with them) but counted."""
    now = now or datetime(2026, 12, 7)
    active = [r for r in records if not r.get("archived")]
    by_id = {r["id"]: r for r in active}
    total = len(active)

    duplicates = _find_duplicates(active)
    contradictions, superseded = _find_contradictions(active)
    stale = _find_stale(active, superseded, now)
    pollution = _find_pollution(active, duplicates)
    completeness = _completeness(active)
    health = _health(total, duplicates, contradictions, stale, pollution, completeness)
    recommendations = _recommendations(duplicates, contradictions, stale, pollution, active)

    return {
        "total": total,
        "archived": len(records) - total,
        "duplicates": duplicates,
        "contradictions": contradictions,
        "superseded": superseded,
        "stale": stale,
        "pollution": pollution,
        "completeness": completeness,
        "health": health,
        "recommendations": recommendations,
        "flags_by_id": _flags_by_id(duplicates, contradictions, stale, pollution, superseded),
    }


def _find_duplicates(active):
    out = []
    toks = {r["id"]: tokens(r["content"]) for r in active}
    ids = [r["id"] for r in active]
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            a, b = by_id_get(active, ids[i]), by_id_get(active, ids[j])
            if normalize_text(a["content"]) == normalize_text(b["content"]) and a["content"].strip():
                out.append({"a": ids[i], "b": ids[j], "similarity": 1.0, "kind": "exact"})
                continue
            sim = jaccard(toks[ids[i]], toks[ids[j]])
            if sim >= 0.75:
                out.append({"a": ids[i], "b": ids[j], "similarity": round(sim, 2), "kind": "near"})
    return out


def by_id_get(records, rid):
    for r in records:
        if r["id"] == rid:
            return r
    return None


def _find_contradictions(active):
    claims = {}
    for rec in active:
        for claim in extract_claims(rec):
            if not claim["subject"]:
                continue
            key = (claim["subject"], claim["predicate"])
            claims.setdefault(key, []).append((rec, claim))
    contradictions, superseded = [], []
    for (subject, predicate), entries in claims.items():
        for i in range(len(entries)):
            for j in range(i + 1, len(entries)):
                (ra, ca), (rb, cb) = entries[i], entries[j]
                if ca["object"] == cb["object"]:
                    continue
                da, db = parse_date(ra.get("created_at")), parse_date(rb.get("created_at"))
                entry = {
                    "a": ra["id"], "b": rb["id"], "subject": subject,
                    "predicate": predicate,
                    "value_a": ca["object_raw"], "value_b": cb["object_raw"],
                    "basis": ca["basis"] if ca["basis"] == cb["basis"] else "mixed",
                    "detection_confidence": (
                        "high" if "high" in (ca["detection_confidence"], cb["detection_confidence"])
                        and ca["basis"] == cb["basis"] else "medium"),
                }
                if da and db and da != db:
                    newer, older = (entry["b"], entry["a"]) if db > da else (entry["a"], entry["b"])
                    entry["explanation"] = (
                        f"Both memories state a value for '{predicate}' of {subject}, and they "
                        f"disagree ({entry['value_a']} vs {entry['value_b']}). The newer one may "
                        f"simply be an update, so the older one is flagged as possibly outdated "
                        f"rather than wrong.")
                    entry["newer"] = newer
                    superseded.append({"id": older, "superseded_by": newer,
                                       "subject": subject, "predicate": predicate})
                else:
                    entry["explanation"] = (
                        f"Both memories state a value for '{predicate}' of {subject}, and they "
                        f"disagree ({entry['value_a']} vs {entry['value_b']}). With no clear date "
                        f"order, a person needs to decide which is right.")
                contradictions.append(entry)
    # One superseded entry per memory: keep the newest superseder.
    best = {}
    for s in superseded:
        cur = best.get(s["id"])
        if cur is None or (by_id_get(active, s["superseded_by"]) or {}).get("created_at", "") >= \
                (by_id_get(active, cur["superseded_by"]) or {}).get("created_at", ""):
            best[s["id"]] = s
    superseded = list(best.values())
    # Negation pairs: near identical text, one negated.
    toks = {r["id"]: tokens(r["content"]) for r in active}
    ids = [r["id"] for r in active]
    seen_pairs = {(c["a"], c["b"]) for c in contradictions}
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            if (ids[i], ids[j]) in seen_pairs:
                continue
            sim = jaccard(toks[ids[i]], toks[ids[j]])
            ra, rb = by_id_get(active, ids[i]), by_id_get(active, ids[j])
            if sim >= 0.6 and _has_negation(ra["content"]) != _has_negation(rb["content"]):
                contradictions.append({
                    "a": ids[i], "b": ids[j], "subject": ra.get("subject") or "",
                    "predicate": "negation", "value_a": ra["content"], "value_b": rb["content"],
                    "basis": "negation pattern in text", "detection_confidence": "medium",
                    "explanation": ("These two memories are worded almost the same, but one is "
                                    "negated and the other is not, so they cannot both be true "
                                    "as written."),
                })
    return contradictions, superseded


def _find_stale(active, superseded, now):
    out = []
    sup_ids = {s["id"] for s in superseded}
    for rec in active:
        d = parse_date(rec.get("created_at"))
        reasons = []
        if rec["id"] in sup_ids:
            reasons.append("a newer memory states a different value for the same subject")
        if d and (now - d).days > 365 and rec.get("category") in ("fact", "preference", None):
            reasons.append(f"created {(now - d).days} days ago and never updated")
        if re.search(r"\b(temporary|temp|for now|this week only|one-time)\b", rec["content"], re.I) and d and (now - d).days > 30:
            reasons.append("worded as temporary but still present after 30 days")
        if reasons:
            out.append({"id": rec["id"], "reasons": reasons})
    return out


def _find_pollution(active, duplicates):
    out = []
    content_counts = {}
    for rec in active:
        content_counts[normalize_text(rec["content"])] = content_counts.get(normalize_text(rec["content"]), 0) + 1
    for rec in active:
        flags = []
        text = rec["content"] or ""
        for pattern, why in INSTRUCTION_PATTERNS:
            if re.search(pattern, text, re.I):
                flags.append(f"instruction-like content: {why}")
        words = text.split()
        if len(words) <= 2 and len(text.strip()) < 25:
            flags.append("empty or trivial entry with almost no information")
        letters = [c for c in text if c.isalpha()]
        if len(letters) >= 20:
            vowels = sum(1 for c in letters if c.lower() in "aeiou")
            if vowels / len(letters) < 0.18:
                flags.append("looks like gibberish (very low vowel share for English text)")
        if content_counts.get(normalize_text(text), 0) >= 3:
            flags.append("same content stored three or more times")
        longest = max((len(w) for w in words), default=0)
        if longest > 45:
            flags.append("contains an unusually long token (possible pasted blob or encoded data)")
        if flags:
            out.append({"id": rec["id"], "flags": flags})
    return out


def _completeness(active):
    if not active:
        return {"created_at": 0.0, "source": 0.0, "category": 0.0, "overall": 0.0}
    n = len(active)
    comp = {
        "created_at": sum(1 for r in active if r.get("created_at")) / n,
        "source": sum(1 for r in active if r.get("source")) / n,
        "category": sum(1 for r in active if r.get("category")) / n,
    }
    comp["overall"] = round(sum(comp.values()) / 3, 3)
    return comp


def _health(total, duplicates, contradictions, stale, pollution, completeness):
    """Transparent 0 to 100 score. Weights are published in the README:
    duplication 25, contradictions 20, completeness 25, staleness 15,
    pollution 15. Each component is the share of the dataset NOT affected,
    except completeness, which is the share of metadata present."""
    if total == 0:
        return {"score": 100, "components": {}}
    dup_ids = set()
    for d in duplicates:
        dup_ids.add(d["a"]); dup_ids.add(d["b"])
    contra_ids = set()
    for c in contradictions:
        contra_ids.add(c["a"]); contra_ids.add(c["b"])
    comps = {
        "duplication": {"weight": 25, "value": 1 - len(dup_ids) / total,
                        "detail": f"{len(dup_ids)} of {total} memories are in a duplicate pair"},
        "contradictions": {"weight": 20, "value": 1 - len(contra_ids) / total,
                           "detail": f"{len(contra_ids)} of {total} memories are in a possible contradiction"},
        "completeness": {"weight": 25, "value": completeness["overall"],
                         "detail": "share of records with date, source, and category present"},
        "staleness": {"weight": 15, "value": 1 - len(stale) / total,
                      "detail": f"{len(stale)} of {total} memories look outdated"},
        "pollution": {"weight": 15, "value": 1 - len(pollution) / total,
                      "detail": f"{len(pollution)} of {total} memories trip the pollution scanner"},
    }
    score = round(sum(c["weight"] * c["value"] for c in comps.values()))
    for c in comps.values():
        c["value"] = round(c["value"], 3)
    return {"score": max(0, min(100, score)), "components": comps}


def _recommendations(duplicates, contradictions, stale, pollution, active):
    recs = []
    n = 0
    by_id = {r["id"]: r for r in active}

    def add(kind, ids, text, action):
        nonlocal n
        n += 1
        recs.append({"id": f"rec-{n}", "kind": kind, "memory_ids": ids,
                     "text": text, "action": action})

    for d in duplicates:
        a, b = by_id[d["a"]], by_id[d["b"]]
        keep = a if (a.get("created_at") or "") >= (b.get("created_at") or "") else b
        drop = b if keep is a else a
        add("duplicate", [keep["id"], drop["id"]],
            f"Merge the {'exact' if d['kind'] == 'exact' else 'near'} duplicate pair. "
            f"Keep the newer copy ({keep['id']}) and merge the other into it.",
            "merge")
    for s in stale:
        if any(s["id"] == x["id"] for x in stale):
            add("stale", [s["id"]],
                "Archive this memory: " + "; ".join(s["reasons"]) + ".", "archive")
    for c in contradictions:
        add("contradiction", [c["a"], c["b"]],
            f"Review a possible contradiction about {c['subject']} ({c['predicate']}): "
            f"{c['value_a']} vs {c['value_b']}. No automatic fix is suggested.",
            "review")
    for p in pollution:
        add("pollution", [p["id"]],
            "Review a pollution flag: " + "; ".join(p["flags"]) +
            ". Archive it if it does not belong in memory.", "archive")
    return recs


def _flags_by_id(duplicates, contradictions, stale, pollution, superseded):
    flags = {}

    def add(rid, kind):
        flags.setdefault(rid, [])
        if kind not in flags[rid]:
            flags[rid].append(kind)

    for d in duplicates:
        add(d["a"], "duplicate"); add(d["b"], "duplicate")
    for c in contradictions:
        add(c["a"], "contradiction"); add(c["b"], "contradiction")
    for s in stale:
        add(s["id"], "stale")
    for p in pollution:
        add(p["id"], "pollution")
    for s in superseded:
        add(s["id"], "superseded")
    return flags


def build_graph(records, findings):
    """Nodes: entities (people, projects, topics, events) and memories.
    Edges: memory to entity it mentions, plus memory to memory edges for
    duplicate and contradiction pairs."""
    nodes, edges = {}, []

    def node(nid, label, kind):
        if nid not in nodes:
            nodes[nid] = {"id": nid, "label": label, "kind": kind}

    entity_kind = {}
    for rec in records:
        if rec.get("archived"):
            continue
        node("mem:" + rec["id"], (rec["content"] or "")[:60], "memory")
        ents = list(rec.get("entities") or []) + list(rec.get("tags") or [])
        if rec.get("subject"):
            ents.append(rec["subject"])
        for ent in dict.fromkeys(ents):
            if not ent:
                continue
            kind = entity_kind.get(ent, "topic")
            node("ent:" + ent, ent, kind)
            edges.append({"a": "mem:" + rec["id"], "b": "ent:" + ent, "kind": "mentions"})
    for d in findings["duplicates"]:
        edges.append({"a": "mem:" + d["a"], "b": "mem:" + d["b"], "kind": "duplicate"})
    for c in findings["contradictions"]:
        edges.append({"a": "mem:" + c["a"], "b": "mem:" + c["b"], "kind": "contradiction"})
    return {"nodes": list(nodes.values()), "edges": edges}


def build_timeline(records):
    buckets = {}
    undated = 0
    for rec in records:
        d = parse_date(rec.get("created_at"))
        if d is None:
            undated += 1
            continue
        key = d.strftime("%Y-%m")
        buckets[key] = buckets.get(key, 0) + 1
    return {"buckets": [{"month": k, "count": buckets[k]} for k in sorted(buckets)],
            "undated": undated}


def diff_snapshots(before, after):
    """Time Machine: compare two snapshots of the same store by id."""
    b = {r["id"]: r for r in before}
    a = {r["id"]: r for r in after}
    added = [a[i] for i in a if i not in b]
    removed = [b[i] for i in b if i not in a]
    changed = []
    for i in a:
        if i in b and _record_key(a[i]) != _record_key(b[i]):
            changed.append({"id": i, "before": b[i], "after": a[i]})
    return {
        "added": added, "removed": removed, "changed": changed,
        "counts": {"added": len(added), "removed": len(removed),
                   "changed": len(changed), "unchanged": len(a) - len(added) - len(changed)},
    }


def _record_key(rec):
    return (rec.get("content"), rec.get("category"), rec.get("confidence"),
            tuple(sorted((rec.get("attributes") or {}).items())))
