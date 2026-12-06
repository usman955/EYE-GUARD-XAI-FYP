#!/usr/bin/env python3
"""
EyeGuard-XAI Phase 1 — Steps 3, 4 and 6: cleaning decisions, leakage-safe
splits and class-imbalance analysis. Works from reports/inventory.csv written
by inspect_dataset.py; it does NOT copy or modify any image.

Usage
-----
    python prepare_data.py "<dataset root>"
    python prepare_data.py "<dataset root>" --ratios 0.7 0.15 0.15 --seed 42
    python prepare_data.py "<dataset root>" --keep-near-dups
    python prepare_data.py "<dataset root>" --materialize "<out dir>"   # optional resized copies

Outputs
-------
    splits/manifest.csv            every INCLUDED image: path, label, split, group, patient, source
    reports/exclusions.csv         every image NOT included, with reason + detail
    reports/class_distribution.csv inspection rows (per source) + per-split rows
    reports/split_report.json/.txt split sizes, leakage checks, imbalance + class weights
    splits/prepare_settings.json   exact settings used (for reproduction)

Decision order for each image
-----------------------------
 1. unreadable / corrupted                     -> excluded
 2. source role is not 'primary' or not used   -> excluded (derived copy, unlabeled, ...)
 3. non-fundus image (OCT, vessel mask)        -> excluded
 4. label outside the 5 target classes         -> excluded (cataract, myopia, ...)
 5. no label                                   -> excluded
 6. duplicate cluster carrying >1 target label -> whole cluster excluded (label conflict)
 7. exact / near duplicate of a kept image     -> excluded, the kept copy is recorded
 8. remaining images are grouped (patient id, eye id, duplicate cluster) and the
    groups are split with a seeded, stratified greedy assignment
 9. in val/test, pre-augmented copies of the same eye are capped
    (config.EVAL_MAX_COPIES_PER_EYE) so evaluation is not inflated
Near-blank images are flagged in the manifest, never silently dropped.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C  # noqa: E402

SPLITS = ("train", "val", "test")
MANIFEST_FIELDS = ["rel_path", "label", "label_idx", "split", "group_id", "patient_id", "eye_id",
                   "source", "is_augmented_copy", "low_info", "sha256", "near_dup_cluster"]


def truthy(v) -> bool:
    return str(v).strip().lower() in ("true", "1", "yes")


def stable_rand(key: str, seed: int) -> float:
    h = hashlib.sha256(f"{seed}:{key}".encode()).hexdigest()
    return int(h[:12], 16) / float(1 << 48)


class UnionFind:
    def __init__(self):
        self.p = {}

    def find(self, x):
        self.p.setdefault(x, x)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            if ra > rb:
                ra, rb = rb, ra
            self.p[rb] = ra


def load_inventory(path: Path) -> list[dict]:
    if not path.exists():
        sys.exit(f"{path} not found — run inspect_dataset.py first.")
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


# --------------------------------------------------------------------------
def decide(rows: list[dict], keep_near_dups: bool):
    excluded: dict[str, tuple[str, str]] = {}
    cand = []
    used_sources = {s["name"] for s in C.SOURCES if s["include"] and s["role"] == "primary"}
    for r in rows:
        p = r["rel_path"]
        if not truthy(r["readable"]):
            excluded[p] = ("unreadable_or_corrupted", r["error"])
        elif r["source"] not in used_sources:
            excluded[p] = (f"source_not_used:{r['role']}", r["source"])
        elif r["target_label"] == C.NON_FUNDUS:
            excluded[p] = ("non_fundus_image", r["raw_label"])
        elif r["target_label"] == C.OUT_OF_SCOPE:
            excluded[p] = ("label_outside_target_classes", r["raw_label"])
        elif r["target_label"] == C.UNCERTAIN:
            excluded[p] = ("uncertain_label_suspected_disease", r["raw_label"])
        elif r["target_label"] == C.MULTI_TARGET:
            excluded[p] = ("multiple_target_diseases_same_eye", r["raw_label"])
        elif r["target_label"] not in C.CLASS_TO_IDX:
            excluded[p] = ("missing_label", r["raw_label"])
        else:
            cand.append(r)

    # label conflicts inside duplicate clusters (same picture, different target label)
    clusters = defaultdict(list)
    for r in cand:
        key = r["near_dup_cluster"] or r["exact_dup_cluster"]
        if key:
            clusters[key].append(r)
    conflict = set()
    for key, members in clusters.items():
        labs = {m["target_label"] for m in members}
        if len(labs) > 1:
            for m in members:
                conflict.add(m["rel_path"])
                excluded[m["rel_path"]] = ("label_conflict_in_duplicate_cluster",
                                           f"{key}: {'/'.join(sorted(labs))}")
    cand = [r for r in cand if r["rel_path"] not in conflict]

    # label conflicts for the same eye across sources (shared ODIR ids), judged against
    # EVERY labelled copy of that eye in the inventory, used or not
    eye_labels = defaultdict(set)
    for r in rows:
        if r["eye_id"].startswith("odir:") and r["target_label"] and truthy(r["readable"]) \
                and r["role"] == "primary":
            eye_labels[r["eye_id"]].add(r["target_label"])
    conflict = set()
    for r in cand:
        labs = eye_labels.get(r["eye_id"], set())
        if len(labs) > 1:
            conflict.add(r["rel_path"])
            excluded[r["rel_path"]] = ("label_conflict_same_eye_across_sources",
                                       f"{r['eye_id']}: {'/'.join(sorted(labs))}")
    cand = [r for r in cand if r["rel_path"] not in conflict]

    # duplicates: keep one representative per exact cluster (and per near cluster unless asked)
    prio = {s["name"]: i for i, s in enumerate(C.SOURCES)}

    def order(r):
        return (prio.get(r["source"], 999), r["rel_path"])

    kept = []
    groups = defaultdict(list)
    for r in cand:
        # near clusters already contain their exact clusters (inspect_dataset unions them)
        key = r["exact_dup_cluster"] if keep_near_dups else (r["near_dup_cluster"] or r["exact_dup_cluster"])
        if key:
            groups[key].append(r)
        else:
            kept.append(r)
    for key, members in groups.items():
        members.sort(key=order)
        kept.append(members[0])
        for m in members[1:]:
            kind = "exact_duplicate" if m["sha256"] == members[0]["sha256"] else "near_duplicate"
            excluded[m["rel_path"]] = (kind, f"kept {members[0]['rel_path']} ({key})")
    return kept, excluded


def build_groups(kept: list[dict]) -> dict[str, str]:
    uf = UnionFind()
    for r in kept:
        node = "img:" + r["rel_path"]
        uf.find(node)
        for k in ("patient_id", "eye_id", "near_dup_cluster", "exact_dup_cluster"):
            if r[k]:
                uf.union(node, f"{k}:{r[k]}")
    roots = {}
    out = {}
    for r in kept:
        root = uf.find("img:" + r["rel_path"])
        out[r["rel_path"]] = roots.setdefault(root, f"G{len(roots):06d}")
    return out


def split_groups(kept, group_of, ratios, seed):
    """Seeded stratified greedy assignment of whole groups to splits."""
    g_labels = defaultdict(Counter)
    for r in kept:
        g_labels[group_of[r["rel_path"]]][r["target_label"]] += 1
    total = Counter(r["target_label"] for r in kept)
    target = {s: {c: ratios[s] * total[c] for c in total} for s in SPLITS}
    cur = {s: Counter() for s in SPLITS}
    order = sorted(g_labels, key=lambda g: (-sum(g_labels[g].values()), stable_rand(g, seed)))
    assign = {}
    for g in order:
        lab = g_labels[g]
        best, best_cost = None, None
        for s in SPLITS:
            # fill fraction after assignment, weighted by the group's classes
            cost = sum(n * (cur[s][c] + n) / max(target[s][c], 1e-9) for c, n in lab.items())
            cost += 1e-6 * stable_rand(g + s, seed)
            if best_cost is None or cost < best_cost:
                best, best_cost = s, cost
        assign[g] = best
        cur[best].update(lab)
    warnings = []
    for c in C.TARGET_CLASSES:
        n_groups = sum(1 for g in g_labels if c in g_labels[g])
        biggest = max((g_labels[g][c] for g in g_labels), default=0)
        if total[c] and n_groups < 30:
            warnings.append(f"{c}: only {n_groups} independent groups — split ratios will be coarse")
        if total[c] and biggest > 0.15 * total[c]:
            warnings.append(f"{c}: one group holds {biggest}/{total[c]} images (>15%)")
    return assign, warnings


def cap_augmented(kept, split_of, seed, excluded):
    """Limit images of the same eye per split.
    val/test: EVAL_MAX_COPIES_PER_EYE images per eye across ALL sources (the original
    image is preferred over pre-augmented copies), so one eye is never counted twice.
    train: TRAIN_MAX_COPIES_PER_EYE pre-augmented copies (None = keep all)."""
    out = []
    by_eye = defaultdict(list)
    for r in kept:
        s = split_of[r["rel_path"]]
        if r["eye_id"] and (s != "train" or truthy(r["is_augmented_copy"])):
            by_eye[(s, r["eye_id"])].append(r)
        else:
            out.append(r)
    for (split, eye), members in by_eye.items():
        cap = C.TRAIN_MAX_COPIES_PER_EYE if split == "train" else C.EVAL_MAX_COPIES_PER_EYE
        members.sort(key=lambda m: (truthy(m["is_augmented_copy"]), stable_rand(m["rel_path"], seed)))
        keep = members if cap is None else members[:cap]
        out.extend(keep)
        for m in members[len(keep):]:
            excluded[m["rel_path"]] = (f"same_eye_copy_capped_in_{split}",
                                       f"{eye}: kept {keep[0]['rel_path']} ({len(keep)} of {len(members)})")
    return out


def class_weights(counts: Counter) -> dict:
    n = sum(counts.values())
    k = len(C.TARGET_CLASSES)
    inv = {c: (n / (k * counts[c])) if counts[c] else 0.0 for c in C.TARGET_CLASSES}
    beta = 0.999
    eff = {c: ((1 - beta) / (1 - beta ** counts[c])) if counts[c] else 0.0 for c in C.TARGET_CLASSES}
    s = sum(eff.values()) or 1
    eff = {c: v * k / s for c, v in eff.items()}
    return {"inverse_frequency": {c: round(v, 4) for c, v in inv.items()},
            "effective_number_beta_0.999": {c: round(v, 4) for c, v in eff.items()}}


# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dataset_root", type=Path)
    ap.add_argument("--profile", choices=["originals", "originals6", "copy"], default=C.PROFILE)
    ap.add_argument("--reports", type=Path, default=None, help="default: the profile's reports folder")
    ap.add_argument("--manifest", type=Path, default=None, help="default: the profile's splits/manifest.csv")
    ap.add_argument("--ratios", type=float, nargs=3, metavar=("TRAIN", "VAL", "TEST"),
                    default=[C.SPLIT_RATIOS[s] for s in SPLITS])
    ap.add_argument("--seed", type=int, default=C.SEED)
    ap.add_argument("--keep-near-dups", action="store_true",
                    help="keep every near-duplicate (they still share a group / split)")
    ap.add_argument("--materialize", type=Path, default=None,
                    help="optionally write resized RGB PNG copies of included images here")
    args = ap.parse_args()

    if abs(sum(args.ratios) - 1.0) > 1e-6 or min(args.ratios) <= 0:
        sys.exit("--ratios must be positive and sum to 1")
    ratios = dict(zip(SPLITS, args.ratios))
    root = args.dataset_root.resolve()
    C.set_profile(args.profile)
    C.set_data_root(root)
    args.reports = args.reports or C.REPORTS_DIR
    args.manifest = args.manifest or C.MANIFEST_PATH

    rows = load_inventory(args.reports / "inventory.csv")
    kept, excluded = decide(rows, args.keep_near_dups)
    group_of = build_groups(kept)
    assign, warnings = split_groups(kept, group_of, ratios, args.seed)
    split_of = {r["rel_path"]: assign[group_of[r["rel_path"]]] for r in kept}
    final = cap_augmented(kept, split_of, args.seed, excluded)
    final.sort(key=lambda r: (SPLITS.index(split_of[r["rel_path"]]), r["target_label"], r["rel_path"]))

    # ---- manifest
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    with args.manifest.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=MANIFEST_FIELDS)
        w.writeheader()
        for r in final:
            w.writerow({"rel_path": r["rel_path"], "label": r["target_label"],
                        "label_idx": C.CLASS_TO_IDX[r["target_label"]], "split": split_of[r["rel_path"]],
                        "group_id": group_of[r["rel_path"]], "patient_id": r["patient_id"],
                        "eye_id": r["eye_id"], "source": r["source"],
                        "is_augmented_copy": truthy(r["is_augmented_copy"]), "low_info": truthy(r["low_info"]),
                        "sha256": r["sha256"], "near_dup_cluster": r["near_dup_cluster"]})

    # ---- exclusions (every image not in the manifest has exactly one reason)
    inv = {r["rel_path"]: r for r in rows}
    with (args.reports / "exclusions.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["rel_path", "reason", "detail", "source", "role", "raw_label", "target_label"])
        for p, (reason, detail) in sorted(excluded.items(), key=lambda kv: (kv[1][0], kv[0])):
            r = inv[p]
            w.writerow([p, reason, detail, r["source"], r["role"], r["raw_label"], r["target_label"]])
    assert len(final) + len(excluded) == len(rows), "every image must be included or excluded"

    # ---- distributions
    per_split = {s: Counter() for s in SPLITS}
    per_split_groups = {s: set() for s in SPLITS}
    per_split_src = {s: defaultdict(Counter) for s in SPLITS}
    for r in final:
        s = split_of[r["rel_path"]]
        per_split[s][r["target_label"]] += 1
        per_split_groups[s].add(group_of[r["rel_path"]])
        per_split_src[s][r["source"]][r["target_label"]] += 1

    # rewrite class_distribution.csv = inspection rows + split rows
    cd_path = args.reports / "class_distribution.csv"
    insp = []
    if cd_path.exists():
        with cd_path.open(encoding="utf-8") as f:
            insp = [row for row in csv.reader(f)]
        insp = [insp[0]] + [row for row in insp[1:] if row and row[0] == "inspection"]
    labels_hdr = insp[0][4:-1] if insp else C.TARGET_CLASSES
    with cd_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if insp:
            w.writerows(insp)
        else:
            w.writerow(["stage", "source", "role", "include_default"] + labels_hdr + ["total"])
        for s in SPLITS:
            for src, c in sorted(per_split_src[s].items()):
                w.writerow([f"split:{s}", src, "primary", True] + [c.get(l, 0) for l in labels_hdr]
                           + [sum(c.values())])
            w.writerow([f"split:{s}", "ALL", "", ""] + [per_split[s].get(l, 0) for l in labels_hdr]
                       + [sum(per_split[s].values())])

    # ---- leakage checks
    def overlap(key):
        sets = {s: {r[key] for r in final if r[key] and split_of[r["rel_path"]] == s} for s in SPLITS}
        return {f"{a}&{b}": len(sets[a] & sets[b]) for i, a in enumerate(SPLITS) for b in SPLITS[i + 1:]}

    leakage = {k: overlap(k) for k in ("patient_id", "eye_id", "sha256", "near_dup_cluster")}
    gsets = per_split_groups
    leakage["group_id"] = {f"{a}&{b}": len(gsets[a] & gsets[b])
                           for i, a in enumerate(SPLITS) for b in SPLITS[i + 1:]}
    leak_ok = all(v == 0 for d in leakage.values() for v in d.values())

    train_counts = per_split["train"]
    nz = [v for v in train_counts.values() if v]
    report = {
        "generated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "dataset_root": str(root),
        "settings": {"profile": C.PROFILE, "preprocess_mode": C.PREPROCESS_MODE,
                     "ratios": ratios, "seed": args.seed, "keep_near_dups": args.keep_near_dups,
                     "eval_max_copies_per_eye": C.EVAL_MAX_COPIES_PER_EYE,
                     "train_max_copies_per_eye": C.TRAIN_MAX_COPIES_PER_EYE,
                     "aptos_no_dr_as_normal": C.APTOS_NO_DR_AS_NORMAL,
                     "refuge_non_glaucoma_as_normal": C.REFUGE_NON_GLAUCOMA_AS_NORMAL,
                     "sources_used": [s["name"] for s in C.SOURCES if s["include"] and s["role"] == "primary"]},
        "inventory_images": len(rows),
        "included_images": len(final),
        "excluded_images": len(excluded),
        "exclusions_by_reason": dict(Counter(v[0] for v in excluded.values()).most_common()),
        "split_sizes": {s: sum(per_split[s].values()) for s in SPLITS},
        "split_groups": {s: len(per_split_groups[s]) for s in SPLITS},
        "split_fraction_actual": {s: round(sum(per_split[s].values()) / max(len(final), 1), 4) for s in SPLITS},
        "class_counts_by_split": {s: {c: per_split[s].get(c, 0) for c in C.TARGET_CLASSES} for s in SPLITS},
        "source_by_split": {s: {src: dict(c) for src, c in per_split_src[s].items()} for s in SPLITS},
        "leakage_overlaps": leakage,
        "leakage_free": leak_ok,
        "split_warnings": warnings,
        "train_imbalance_ratio_max_over_min": round(max(nz) / min(nz), 2) if nz else None,
        "train_class_weights": class_weights(train_counts),
        "imbalance_recommendation": (
            "Use class-weighted cross-entropy with the inverse-frequency (or effective-number) weights "
            "computed from the TRAIN split above, or a WeightedRandomSampler over the train split "
            "(dataset.make_weighted_sampler). Apply random augmentation only to the train split "
            "(dataset.build_train_transform). Never resample or augment val/test. Report macro-F1, "
            "per-class recall and balanced accuracy, not only accuracy."),
    }
    (args.reports / "split_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    settings = {"argv": sys.argv, "dataset_root": str(root), **report["settings"],
                "manifest": str(args.manifest)}
    (args.manifest.parent / "prepare_settings.json").write_text(json.dumps(settings, indent=2), encoding="utf-8")
    write_text(args.reports / "split_report.txt", report)

    if args.materialize:
        from preprocessing import load_rgb, prepare_geometry as resize
        n_fail = 0
        for r in final:
            dst = args.materialize / split_of[r["rel_path"]] / r["target_label"] / (
                r["rel_path"].replace("/", "__").rsplit(".", 1)[0] + ".png")
            dst.parent.mkdir(parents=True, exist_ok=True)
            try:
                resize(load_rgb(root / r["rel_path"])).save(dst)
            except Exception as e:  # noqa: BLE001
                n_fail += 1
                print("materialize failed:", r["rel_path"], e)
        print(f"materialized {len(final) - n_fail} images into {args.materialize} ({n_fail} failures)")

    print(f"included {len(final)} / {len(rows)} images; excluded {len(excluded)}")
    print("split sizes:", report["split_sizes"], " leakage_free:", leak_ok)
    for wmsg in warnings:
        print("WARNING:", wmsg)
    return 0 if leak_ok else 1


def write_text(path: Path, r: dict):
    L = ["EyeGuard-XAI — Phase 1 split report", "=" * 60,
         f"Generated: {r['generated']}", f"Settings : {json.dumps(r['settings'])}", "",
         f"Inventory images: {r['inventory_images']}   included: {r['included_images']}   "
         f"excluded: {r['excluded_images']}", "", "Exclusions by reason:"]
    L += [f"  {n:7d}  {k}" for k, n in r["exclusions_by_reason"].items()]
    L += ["", "Class counts by split (images):",
          f"  {'class':<26}" + "".join(f"{s:>9}" for s in SPLITS) + f"{'total':>9}"]
    for c in C.TARGET_CLASSES:
        row = [r["class_counts_by_split"][s][c] for s in SPLITS]
        L.append(f"  {c:<26}" + "".join(f"{v:>9}" for v in row) + f"{sum(row):>9}")
    L.append(f"  {'TOTAL':<26}" + "".join(f"{r['split_sizes'][s]:>9}" for s in SPLITS)
             + f"{sum(r['split_sizes'].values()):>9}")
    L.append(f"  independent groups      " + "".join(f"{r['split_groups'][s]:>9}" for s in SPLITS))
    L.append(f"  actual fractions: {r['split_fraction_actual']}")
    L += ["", "Images per source in each split:"]
    for s in SPLITS:
        L.append(f"  [{s}]")
        for src, c in sorted(r["source_by_split"][s].items()):
            L.append(f"     {src:<22} {dict(c)}")
    L += ["", f"Leakage checks (overlapping ids between splits; all must be 0): "
              f"{'PASS' if r['leakage_free'] else 'FAIL'}"]
    for k, d in r["leakage_overlaps"].items():
        L.append(f"  {k:<18} {d}")
    if r["split_warnings"]:
        L += ["", "Split warnings:"] + [f"  - {w}" for w in r["split_warnings"]]
    L += ["", f"Train imbalance (max/min): {r['train_imbalance_ratio_max_over_min']}",
          f"Suggested class weights: {json.dumps(r['train_class_weights'], indent=2)}",
          "", "Recommendation: " + r["imbalance_recommendation"]]
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
