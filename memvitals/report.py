"""Memory Audit Report: a self-contained, print-ready HTML document."""

import html


def _e(value):
    return html.escape("" if value is None else str(value))


def render_report(wc, findings, ai_text=None):
    rec_by_id = {r["id"]: r for r in wc.records}
    comps = findings["health"]["components"]

    def snippet(rid):
        rec = rec_by_id.get(rid)
        return _e((rec["content"] or "")[:140]) if rec else _e(rid)

    comp_rows = "".join(
        f"<tr><td>{_e(name)}</td><td>{c['weight']}</td><td>{round(c['value'] * 100)}%</td>"
        f"<td>{_e(c['detail'])}</td></tr>"
        for name, c in comps.items())

    dup_items = "".join(
        f"<li>[{d['kind']}, similarity {d['similarity']}] {snippet(d['a'])} "
        f"<em>vs</em> {snippet(d['b'])}</li>" for d in findings["duplicates"])
    contra_items = "".join(
        f"<li><strong>{_e(c['subject'])} / {_e(c['predicate'])}</strong>: "
        f"{_e(c['value_a'])} vs {_e(c['value_b'])}<br>{_e(c['explanation'])} "
        f"(detection confidence: {_e(c['detection_confidence'])})</li>"
        for c in findings["contradictions"])
    stale_items = "".join(
        f"<li>{snippet(s['id'])}<br>Reasons: {_e('; '.join(s['reasons']))}</li>"
        for s in findings["stale"])
    poll_items = "".join(
        f"<li>{snippet(p['id'])}<br>Flags: {_e('; '.join(p['flags']))}</li>"
        for p in findings["pollution"])
    rec_items = "".join(
        f"<li>[{_e(r['kind'])}] {_e(r['text'])}</li>" for r in findings["recommendations"])

    ai_block = ""
    if ai_text:
        ai_block = (f"<h2>AI-generated assessment</h2><p class='ai'>{_e(ai_text)}</p>"
                    "<p class='note'>The paragraph above was written by a configured AI "
                    "provider. Everything else in this report is deterministic.</p>")

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Memory Audit Report: {_e(wc.name)}</title>
<style>
body {{ font-family: Georgia, serif; margin: 40px; color: #1c2333; line-height: 1.5; }}
h1 {{ font-size: 26px; }} h2 {{ font-size: 19px; margin-top: 28px; border-bottom: 2px solid #6c5ce7; padding-bottom: 4px; }}
table {{ border-collapse: collapse; width: 100%; }} td, th {{ border: 1px solid #ccc; padding: 6px 8px; text-align: left; }}
.score {{ font-size: 44px; font-weight: bold; color: #6c5ce7; }}
.note {{ color: #555; font-size: 13px; }} .ai {{ background: #f4f1ff; padding: 12px; border-left: 4px solid #6c5ce7; }}
@media print {{ body {{ margin: 16px; }} }}
</style></head><body>
<h1>Memory Audit Report</h1>
<p>Dataset: <strong>{_e(wc.name)}</strong> &middot; {findings['total']} active memories
({findings['archived']} archived in the working copy)</p>
<p class="note">Every finding in this report comes from deterministic checks over the
imported data. Findings are <strong>potential issues for human review</strong>, not verified
facts. Imported content was treated as untrusted text throughout.</p>
<p>Memory Health Score</p>
<p class="score">{findings['health']['score']} / 100</p>
<table><tr><th>Component</th><th>Weight</th><th>Value</th><th>Detail</th></tr>{comp_rows}</table>
<h2>Possible duplicates ({len(findings['duplicates'])} pairs)</h2><ul>{dup_items or '<li>None found.</li>'}</ul>
<h2>Possible contradictions ({len(findings['contradictions'])})</h2><ul>{contra_items or '<li>None found.</li>'}</ul>
<h2>Possibly outdated ({len(findings['stale'])})</h2><ul>{stale_items or '<li>None found.</li>'}</ul>
<h2>Pollution scanner flags ({len(findings['pollution'])})</h2><ul>{poll_items or '<li>None found.</li>'}</ul>
<h2>Recommended improvements</h2><ul>{rec_items or '<li>None.</li>'}</ul>
{ai_block}
</body></html>"""
