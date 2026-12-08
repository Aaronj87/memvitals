"""Working copies.

Imported data is copied into a WorkingCopy held by the app. Every edit,
merge, archive, and delete happens here, in the app's own memory, never in
the imported file. Export writes a brand new file for the user to download.
"""

import copy
import itertools

from . import analysis

_counter = itertools.count(1)


class WorkingCopy:
    def __init__(self, name, records, info=None):
        self.id = f"ds-{next(_counter)}"
        self.name = name
        self.info = info or {}
        self.records = copy.deepcopy(records)
        self.applied_recommendations = set()

    def get(self, rid):
        for r in self.records:
            if r["id"] == rid:
                return r
        return None

    def edit(self, rid, fields):
        rec = self.get(rid)
        if rec is None:
            return None
        for key in ("content", "category", "subject", "source", "confidence"):
            if key in fields:
                rec[key] = fields[key]
        return rec

    def archive(self, rid):
        rec = self.get(rid)
        if rec is not None:
            rec["archived"] = True
        return rec

    def delete(self, rid):
        self.records = [r for r in self.records if r["id"] != rid]

    def merge(self, keep_id, drop_id):
        keep, drop = self.get(keep_id), self.get(drop_id)
        if keep is None or drop is None or keep_id == drop_id:
            return None
        for ent in drop.get("entities") or []:
            if ent not in keep["entities"]:
                keep["entities"].append(ent)
        for tag in drop.get("tags") or []:
            if tag not in keep["tags"]:
                keep["tags"].append(tag)
        for k, v in (drop.get("attributes") or {}).items():
            keep["attributes"].setdefault(k, v)
        if not keep.get("created_at") and drop.get("created_at"):
            keep["created_at"] = drop["created_at"]
        self.delete(drop_id)
        return keep

    def findings(self):
        return analysis.analyze(self.records)

    def apply_recommendation(self, rec_id):
        findings = self.findings()
        rec = next((r for r in findings["recommendations"] if r["id"] == rec_id), None)
        if rec is None or rec_id in self.applied_recommendations:
            return None
        if rec["action"] == "merge" and len(rec["memory_ids"]) == 2:
            self.merge(rec["memory_ids"][0], rec["memory_ids"][1])
        elif rec["action"] == "archive":
            for mid in rec["memory_ids"]:
                self.archive(mid)
        else:
            return None  # "review" items need a human decision, nothing to apply
        self.applied_recommendations.add(rec_id)
        return rec


class Store:
    def __init__(self):
        self.datasets = {}

    def create(self, name, records, info=None):
        wc = WorkingCopy(name, records, info)
        self.datasets[wc.id] = wc
        return wc

    def get(self, ds_id):
        return self.datasets.get(ds_id)
