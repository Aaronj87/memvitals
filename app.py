"""MemVitals web app.

Local-first, single user. Run with ./run.sh or:
    .venv/bin/python app.py
then open http://127.0.0.1:5000

Imported files are read into memory and never written back. All edits act
on an in-app working copy. Exports are new files the user downloads.
"""

import csv
import io
import json
import os

from flask import Flask, jsonify, render_template, request, send_file

from memvitals import adapters, ai_provider, analysis, report
from memvitals.store import Store

BASE = os.path.dirname(os.path.abspath(__file__))
DEMO_DIR = os.path.join(BASE, "demo_data")

DEMOS = {
    "personal-v1": ("Personal assistant memory, snapshot 1", "personal_assistant_v1.json"),
    "personal-v2": ("Personal assistant memory, snapshot 2 (later)", "personal_assistant_v2.json"),
    "coding-agent": ("Coding agent memory", "coding_agent.jsonl"),
}

app = Flask(__name__)
store = Store()


def payload(wc):
    findings = wc.findings()
    return {
        "dataset": {"id": wc.id, "name": wc.name, "info": wc.info,
                    "applied": sorted(wc.applied_recommendations)},
        "records": wc.records,
        "findings": findings,
        "graph": analysis.build_graph(wc.records, findings),
        "timeline": analysis.build_timeline(wc.records),
        "ai_configured": ai_provider.configured(),
    }


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/config")
def config():
    return jsonify({"ai_configured": ai_provider.configured(),
                    "mode": "ai-assisted" if ai_provider.configured() else "demo"})


@app.route("/api/demos")
def demos():
    return jsonify([{"key": k, "label": v[0]} for k, v in DEMOS.items()])


@app.route("/api/demo/<key>", methods=["POST"])
def load_demo(key):
    if key not in DEMOS:
        return jsonify({"error": "unknown demo"}), 404
    label, fname = DEMOS[key]
    with open(os.path.join(DEMO_DIR, fname), "rb") as fh:
        raw = fh.read()
    records, info = adapters.import_bytes(raw, fname)
    wc = store.create(label, records, info)
    return jsonify(payload(wc))


@app.route("/api/import", methods=["POST"])
def import_file():
    f = request.files.get("file")
    if f is None or not f.filename:
        return jsonify({"error": "no file uploaded"}), 400
    try:
        records, info = adapters.import_bytes(f.read(), f.filename)
    except Exception as exc:
        return jsonify({"error": str(exc)}), 400
    if not records:
        return jsonify({"error": "No memories could be read from that file. "
                                 "See the README for the supported shapes.",
                        "info": info}), 400
    wc = store.create(f.filename, records, info)
    return jsonify(payload(wc))


@app.route("/api/datasets/<ds_id>")
def get_dataset(ds_id):
    wc = store.get(ds_id)
    if wc is None:
        return jsonify({"error": "unknown dataset"}), 404
    return jsonify(payload(wc))


def _wc_or_404(ds_id):
    wc = store.get(ds_id)
    return wc


@app.route("/api/datasets/<ds_id>/memories/<rid>/edit", methods=["POST"])
def edit_memory(ds_id, rid):
    wc = _wc_or_404(ds_id)
    if wc is None:
        return jsonify({"error": "unknown dataset"}), 404
    rec = wc.edit(rid, request.get_json(force=True))
    if rec is None:
        return jsonify({"error": "unknown memory"}), 404
    return jsonify(payload(wc))


@app.route("/api/datasets/<ds_id>/memories/<rid>/archive", methods=["POST"])
def archive_memory(ds_id, rid):
    wc = _wc_or_404(ds_id)
    if wc is None:
        return jsonify({"error": "unknown dataset"}), 404
    wc.archive(rid)
    return jsonify(payload(wc))


@app.route("/api/datasets/<ds_id>/memories/<rid>/delete", methods=["POST"])
def delete_memory(ds_id, rid):
    wc = _wc_or_404(ds_id)
    if wc is None:
        return jsonify({"error": "unknown dataset"}), 404
    wc.delete(rid)
    return jsonify(payload(wc))


@app.route("/api/datasets/<ds_id>/merge", methods=["POST"])
def merge_memories(ds_id):
    wc = _wc_or_404(ds_id)
    if wc is None:
        return jsonify({"error": "unknown dataset"}), 404
    body = request.get_json(force=True)
    if wc.merge(body.get("keep"), body.get("drop")) is None:
        return jsonify({"error": "merge failed"}), 400
    return jsonify(payload(wc))


@app.route("/api/datasets/<ds_id>/cleanup/<rec_id>/apply", methods=["POST"])
def apply_cleanup(ds_id, rec_id):
    wc = _wc_or_404(ds_id)
    if wc is None:
        return jsonify({"error": "unknown dataset"}), 404
    if wc.apply_recommendation(rec_id) is None:
        return jsonify({"error": "recommendation cannot be applied automatically"}), 400
    return jsonify(payload(wc))


@app.route("/api/datasets/<ds_id>/snapshot", methods=["POST"])
def snapshot_diff(ds_id):
    """Time Machine: import a second snapshot and diff it against this one."""
    wc = _wc_or_404(ds_id)
    if wc is None:
        return jsonify({"error": "unknown dataset"}), 404
    f = request.files.get("file")
    if f is None or not f.filename:
        return jsonify({"error": "no file uploaded"}), 400
    try:
        records, info = adapters.import_bytes(f.read(), f.filename)
    except Exception as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"diff": analysis.diff_snapshots(wc.records, records),
                    "snapshot_info": info})


@app.route("/api/datasets/<ds_id>/demo-diff", methods=["POST"])
def demo_diff(ds_id):
    """Diff this dataset against a built-in demo snapshot (used by the
    one-click Time Machine demo: snapshot 1 vs snapshot 2)."""
    wc = _wc_or_404(ds_id)
    if wc is None:
        return jsonify({"error": "unknown dataset"}), 404
    key = (request.get_json(force=True) or {}).get("demo")
    if key not in DEMOS:
        return jsonify({"error": "unknown demo"}), 400
    _, fname = DEMOS[key]
    with open(os.path.join(DEMO_DIR, fname), "rb") as fh:
        records, _ = adapters.import_bytes(fh.read(), fname)
    return jsonify({"diff": analysis.diff_snapshots(wc.records, records)})


@app.route("/api/datasets/<ds_id>/export")
def export(ds_id):
    wc = _wc_or_404(ds_id)
    if wc is None:
        return jsonify({"error": "unknown dataset"}), 404
    fmt = request.args.get("format", "json")
    active = [r for r in wc.records if not r.get("archived")]
    if fmt == "jsonl":
        data = "\n".join(json.dumps(r) for r in active)
        return _download(data, "memvitals-export.jsonl", "application/x-ndjson")
    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=[
            "id", "content", "category", "subject", "source", "confidence",
            "created_at", "updated_at", "entities", "tags"])
        writer.writeheader()
        for r in active:
            row = {k: r.get(k) for k in writer.fieldnames}
            row["entities"] = "; ".join(r.get("entities") or [])
            row["tags"] = "; ".join(r.get("tags") or [])
            writer.writerow(row)
        return _download(buf.getvalue(), "memvitals-export.csv", "text/csv")
    return _download(json.dumps({"memories": active}, indent=2),
                     "memvitals-export.json", "application/json")


def _download(data, filename, mimetype):
    return send_file(io.BytesIO(data.encode("utf-8")), mimetype=mimetype,
                     as_attachment=True, download_name=filename)


@app.route("/api/datasets/<ds_id>/report")
def audit_report(ds_id):
    wc = _wc_or_404(ds_id)
    if wc is None:
        return jsonify({"error": "unknown dataset"}), 404
    ai_text = ai_provider.ai_assessment(wc.findings(), wc.name) if ai_provider.configured() else None
    return report.render_report(wc, wc.findings(), ai_text)


@app.route("/api/datasets/<ds_id>/ai-assessment", methods=["POST"])
def ai_assess(ds_id):
    wc = _wc_or_404(ds_id)
    if wc is None:
        return jsonify({"error": "unknown dataset"}), 404
    if not ai_provider.configured():
        return jsonify({"error": "no AI provider configured"}), 400
    text = ai_provider.ai_assessment(wc.findings(), wc.name)
    if text is None:
        return jsonify({"error": "AI provider call failed"}), 502
    return jsonify({"assessment": text, "label": "AI-generated assessment"})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
