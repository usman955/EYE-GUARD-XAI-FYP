#!/usr/bin/env python3
"""
EyeGuard-XAI Phase 1 — Step 1: inspect an existing retinal dataset (read-only).

Usage
-----
    python inspect_dataset.py "C:/Users/<you>/OneDrive/Desktop/Preprocess Data"
    python inspect_dataset.py <root> --time-budget 160     # stop after ~160 s, rerun to resume
    python inspect_dataset.py <root> --report-only         # rebuild reports from the cache

What it does
------------
* walks the tree, classifies every file (image / label file / other)
* maps each image to a source in config.SOURCES and reads its label (or records why not)
* fully decodes every image: readable?, size, mode, format, near-blank?
* SHA-256 (exact duplicates) and 64-bit DCT perceptual hash (near-duplicates)
* parses patient / eye identifiers where file names carry them
* writes:
    reports/inventory.csv          one row per file (machine-readable)
    reports/duplicate_clusters.csv every exact / near-duplicate cluster
    reports/source_overlap.csv     how many images each pair of sources shares
    reports/dataset_report.json    all summary numbers
    reports/dataset_report.txt     human-readable inspection report
    reports/class_distribution.csv per-source x class counts (inspection stage)

The dataset itself is opened read-only and never modified.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image, ImageFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C  # noqa: E402

ImageFile.LOAD_TRUNCATED_IMAGES = False  # truncated files must be reported, not silently padded
Image.MAX_IMAGE_PIXELS = None

INVENTORY_FIELDS = [
    "rel_path", "source", "role", "include_default", "raw_label", "target_label",
    "patient_id", "eye_id", "is_augmented_copy", "ext", "file_size", "mtime_ns",
    "readable", "error", "format", "mode", "width", "height", "gray_std", "low_info",
    "sha256", "phash", "exact_dup_cluster", "near_dup_cluster",
]


# --------------------------------------------------------------------------
# hashing helpers
# --------------------------------------------------------------------------
def _dct_matrix(n: int) -> np.ndarray:
    k = np.arange(n)[:, None]
    i = np.arange(n)[None, :]
    m = np.cos(np.pi * (2 * i + 1) * k / (2 * n)) * np.sqrt(2.0 / n)
    m[0] /= np.sqrt(2.0)
    return m


_N = C.PHASH_SIZE * C.PHASH_HIGHFREQ
_D = _dct_matrix(_N)


def phash64(img: Image.Image) -> int:
    g = np.asarray(img.convert("L").resize((_N, _N), Image.LANCZOS), dtype=np.float64)
    d = _D @ g @ _D.T
    low = d[:C.PHASH_SIZE, :C.PHASH_SIZE].flatten()
    med = np.median(low[1:])
    bits = low > med
    return int("".join("1" if b else "0" for b in bits), 2)


def vessel_signature(path: Path):
    """High-pass green channel inside the eroded fundus mask (128x128)."""
    from PIL import ImageFilter
    from preprocessing import load_rgb, fundus_crop_pad
    im = load_rgb(path)
    if C.PREPROCESS_MODE == "crop_pad":  # compare fundus to fundus, independent of border/aspect
        im = fundus_crop_pad(im)
    im = im.resize((128, 128), Image.BILINEAR)
    g = im.split()[1]
    lum = np.asarray(im.convert("L"), np.float32)
    mask = np.asarray(Image.fromarray(((lum > 20) * 255).astype("uint8")).filter(ImageFilter.MinFilter(15))) > 0
    hp = np.asarray(g, np.float32) - np.asarray(g.filter(ImageFilter.GaussianBlur(3)), np.float32)
    v = hp[mask] if mask.any() else hp.ravel()
    return mask, (hp - v.mean()) / (v.std() + 1e-6)


def pair_corr(sig_a, sig_b) -> float:
    m = sig_a[0] & sig_b[0]
    if m.sum() < 500:
        return -1.0
    return float((sig_a[1][m] * sig_b[1][m]).mean())


def is_candidate(rec: dict) -> bool:
    return (str(rec["include_default"]) == "True" and str(rec["readable"]) == "True"
            and rec["target_label"] in C.CLASS_TO_IDX)


def inspect_image(path: Path) -> dict:
    data = path.read_bytes()
    rec = {"sha256": hashlib.sha256(data).hexdigest(), "readable": False, "error": "",
           "format": "", "mode": "", "width": "", "height": "", "gray_std": "",
           "low_info": False, "phash": ""}
    try:
        with Image.open(io.BytesIO(data)) as im:
            rec.update(format=im.format or "", mode=im.mode, width=im.width, height=im.height)
            if im.format == "JPEG" and max(im.size) > 1024:
                im.draft("RGB", (1024, 1024))  # DCT-scaled decode: still reads every byte
            im.load()  # full decode — catches truncation/corruption
            rgb = im.convert("RGB")
        if max(rgb.size) > 512:
            rgb.thumbnail((512, 512), Image.BILINEAR)
        std = float(np.asarray(rgb.convert("L"), dtype=np.float32).std())
        rec.update(readable=True, gray_std=round(std, 2), low_info=std < C.LOW_INFO_STD,
                   phash=f"{phash64(rgb):016x}")
    except Exception as e:  # noqa: BLE001 — every failure is recorded
        rec["error"] = f"{type(e).__name__}: {e}"[:200]
    return rec


# --------------------------------------------------------------------------
# walking
# --------------------------------------------------------------------------
def walk(root: Path):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in C.SKIP_DIR_NAMES)
        for f in sorted(filenames):
            yield Path(dirpath) / f


def classify_file(p: Path) -> str:
    ext = p.suffix.lower()
    if ext in C.IMAGE_EXTENSIONS:
        return "image"
    if ext in C.LABEL_FILE_EXTENSIONS:
        return "label_or_metadata"
    return "other"


def base_record(root: Path, p: Path, st: os.stat_result) -> dict:
    rel = p.relative_to(root).as_posix()
    src = C.match_source(rel)
    rec = {k: "" for k in INVENTORY_FIELDS}
    rec.update(rel_path=rel, ext=p.suffix.lower(), file_size=st.st_size, mtime_ns=st.st_mtime_ns)
    if src is None:
        rec.update(source="UNMAPPED", role="unmapped", include_default=False)
        return rec
    raw = C.raw_label_for(src, rel)
    tgt = C.map_label(src, raw, p.name)
    ident = C.parse_identity(src.get("id"), p.name)
    rec.update(source=src["name"], role=src["role"], include_default=bool(src["include"]),
               raw_label=raw or "", target_label=tgt or "", **ident)
    return rec


# --------------------------------------------------------------------------
# duplicate clustering
# --------------------------------------------------------------------------
class UnionFind:
    def __init__(self, n):
        self.p = list(range(n))

    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[max(ra, rb)] = min(ra, rb)


def near_duplicate_pairs(hashes: list[int], max_d: int):
    """Multi-index hashing: split 64 bits into max_d+1 bands; any pair within
    max_d bits must agree exactly on at least one band (pigeonhole)."""
    n_bands = max_d + 1
    widths = [64 // n_bands + (1 if i < 64 % n_bands else 0) for i in range(n_bands)]
    arr = np.array(hashes, dtype=np.uint64)
    seen = set()
    shift = 64
    for w in widths:
        shift -= w
        band = (arr >> np.uint64(shift)) & np.uint64((1 << w) - 1)
        buckets = defaultdict(list)
        for idx, b in enumerate(band.tolist()):
            buckets[b].append(idx)
        for members in buckets.values():
            if len(members) < 2:
                continue
            m = np.array(members)
            hv = arr[m]
            for j in range(len(m) - 1):
                x = hv[j] ^ hv[j + 1:]
                # popcount on uint64
                d = np.unpackbits(x.view(np.uint8).reshape(-1, 8), axis=1).sum(1)
                for k in np.nonzero(d <= max_d)[0]:
                    a, b = int(m[j]), int(m[j + 1 + k])
                    key = (a, b) if a < b else (b, a)
                    if key not in seen:
                        seen.add(key)
                        yield key[0], key[1], int(d[k])


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------
def load_cache(path: Path) -> dict:
    cache = {}
    if path.exists():
        with path.open(encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                    cache[r["rel_path"]] = r
                except json.JSONDecodeError:
                    pass  # partial last line from an interrupted run
    return cache


def run_scan(root: Path, out: Path, time_budget: float | None) -> tuple[bool, int, int]:
    cache_path = out / ".inspect_cache.jsonl"
    cache = load_cache(cache_path)
    t0 = time.time()
    done_now = 0
    total_images = 0
    complete = True
    with cache_path.open("a", encoding="utf-8") as cf:
        for p in walk(root):
            if classify_file(p) != "image":
                continue
            total_images += 1
            rel = p.relative_to(root).as_posix()
            if rel in cache:  # already hashed; delete reports/.inspect_cache.jsonl to force a rescan
                continue
            st = p.stat()
            if time_budget is not None and time.time() - t0 > time_budget:
                complete = False
                break  # resume on the next run
            rec = {"rel_path": rel, "file_size": st.st_size, "mtime_ns": st.st_mtime_ns}
            rec.update(inspect_image(p))
            cf.write(json.dumps(rec) + "\n")
            done_now += 1
            if done_now % 500 == 0:
                cf.flush()
                print(f"  hashed {done_now} new images ({time.time() - t0:.0f}s)", flush=True)
    return complete, done_now, total_images


def build_reports(root: Path, out: Path, time_budget: float | None = None) -> dict | None:
    """Returns None if near-duplicate verification ran out of time (rerun to resume)."""
    from types import SimpleNamespace
    t0 = time.time()
    cache = load_cache(out / ".inspect_cache.jsonl")
    records, non_images = [], []
    dir_counts = Counter()
    for p in walk(root):
        kind = classify_file(p)
        rel = p.relative_to(root).as_posix()
        if kind != "image":
            non_images.append({"rel_path": rel, "kind": kind, "file_size": p.stat().st_size})
            continue
        dir_counts[str(Path(rel).parent.as_posix())] += 1
        c = cache.get(rel)
        if c is None:
            raise SystemExit(f"Cache missing for {rel}; run the scan to completion first.")
        # size/mtime as recorded when the file was hashed (validate_prepared re-stats every file)
        rec = base_record(root, p, SimpleNamespace(st_size=c["file_size"], st_mtime_ns=c["mtime_ns"]))
        for k in ("sha256", "readable", "error", "format", "mode", "width", "height",
                  "gray_std", "low_info", "phash"):
            rec[k] = c[k]
        records.append(rec)

    # ---- exact duplicates
    by_sha = defaultdict(list)
    for i, r in enumerate(records):
        by_sha[r["sha256"]].append(i)
    exact_clusters = [v for v in by_sha.values() if len(v) > 1]
    for cid, members in enumerate(exact_clusters):
        for i in members:
            records[i]["exact_dup_cluster"] = f"E{cid:05d}"

    # ---- near duplicates among training candidates:
    #      pHash proposes pairs, the vessel-detail correlation confirms them
    reps, rep_idx = [], []
    seen_sha = set()
    for i, r in enumerate(records):
        if is_candidate(r) and r["sha256"] not in seen_sha and not r["low_info"]:
            seen_sha.add(r["sha256"])
            reps.append(int(r["phash"], 16))
            rep_idx.append(i)
    uf = UnionFind(len(records))
    for members in exact_clusters:
        for j in members[1:]:
            uf.union(members[0], j)
    cand_pairs = [(rep_idx[a], rep_idx[b], d)
                  for a, b, d in near_duplicate_pairs(reps, C.NEAR_DUP_MAX_HAMMING)]
    pc_path = out / ".pair_cache.jsonl"
    pair_cache = {}
    if pc_path.exists():
        for line in pc_path.open(encoding="utf-8"):
            try:
                o = json.loads(line)
                pair_cache[(o["a"], o["b"])] = o["corr"]
            except json.JSONDecodeError:
                pass
    sigs = {}
    with pc_path.open("a", encoding="utf-8") as pf:
        for n, (i, j, d) in enumerate(cand_pairs):
            key = (records[i]["rel_path"], records[j]["rel_path"])
            if key in pair_cache:
                continue
            if time_budget is not None and time.time() - t0 > time_budget:
                print(f"verified {n}/{len(cand_pairs)} candidate pairs — INCOMPLETE, rerun to continue")
                return None
            for k in (i, j):
                if k not in sigs:
                    sigs[k] = vessel_signature(root / records[k]["rel_path"])
            pair_cache[key] = round(pair_corr(sigs[i], sigs[j]), 4)
            pf.write(json.dumps({"a": key[0], "b": key[1], "d": d, "corr": pair_cache[key]}) + "\n")
    n_pairs = 0
    with (out / "near_duplicate_pairs.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["image_a", "image_b", "phash_hamming", "vessel_corr", "confirmed",
                    "label_a", "label_b", "source_a", "source_b"])
        for i, j, d in cand_pairs:
            corr = pair_cache[(records[i]["rel_path"], records[j]["rel_path"])]
            ok = corr >= C.NEAR_DUP_MIN_CORR
            w.writerow([records[i]["rel_path"], records[j]["rel_path"], d, corr, ok,
                        records[i]["target_label"], records[j]["target_label"],
                        records[i]["source"], records[j]["source"]])
            if ok:
                uf.union(i, j)
                n_pairs += 1
    n_candidate_pairs = len(cand_pairs)
    comp = defaultdict(list)
    for i in range(len(records)):
        comp[uf.find(i)].append(i)
    near_clusters = [m for m in comp.values() if len(m) > 1]
    for cid, members in enumerate(near_clusters):
        for i in members:
            records[i]["near_dup_cluster"] = f"N{cid:05d}"

    # ---- write inventory
    out.mkdir(parents=True, exist_ok=True)
    with (out / "inventory.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=INVENTORY_FIELDS)
        w.writeheader()
        w.writerows(records)

    # ---- duplicate clusters file
    with (out / "duplicate_clusters.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["cluster", "type", "size", "n_sources", "sources", "target_labels", "members"])
        for kind, clusters, key in (("exact", exact_clusters, "exact_dup_cluster"),
                                    ("near", near_clusters, "near_dup_cluster")):
            for members in clusters:
                rs = [records[i] for i in members]
                srcs = sorted({r["source"] for r in rs})
                labs = sorted({r["target_label"] or "-" for r in rs})
                w.writerow([rs[0][key], kind, len(rs), len(srcs), ";".join(srcs), ";".join(labs),
                            " | ".join(r["rel_path"] for r in rs[:50])])

    # ---- source overlap (near-dup clusters spanning sources)
    overlap = Counter()
    for members in near_clusters:
        srcs = sorted({records[i]["source"] for i in members})
        for a in range(len(srcs)):
            for b in range(a + 1, len(srcs)):
                overlap[(srcs[a], srcs[b])] += 1
    with (out / "source_overlap.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["source_a", "source_b", "shared_duplicate_clusters"])
        for (a, b), n in sorted(overlap.items(), key=lambda kv: -kv[1]):
            w.writerow([a, b, n])

    # ---- summaries
    def cnt(key, rs=records):
        return dict(Counter(str(r[key]) for r in rs).most_common())

    by_source = defaultdict(Counter)
    for r in records:
        by_source[r["source"]][r["target_label"] or "(no label)"] += 1
    unique_eyes = defaultdict(set)
    for r in records:
        if r["is_augmented_copy"] is True or r["is_augmented_copy"] == "True":
            unique_eyes[(r["source"], r["raw_label"])].add(r["eye_id"])
    aug_summary = {f"{s} / {lab}": {"images": sum(1 for r in records if r["source"] == s and r["raw_label"] == lab),
                                    "unique_eyes": len(e)} for (s, lab), e in sorted(unique_eyes.items())}

    # ---- the same eye labelled by more than one source (ODIR ids are shared by
    #      Kaggle-13 augmented copies, ODIR_Processed and the original ODIR images)
    eye_src = defaultdict(lambda: defaultdict(Counter))
    for r in records:
        if r["eye_id"].startswith("odir:") and r["target_label"]:
            eye_src[r["eye_id"]][r["source"]][r["target_label"]] += 1
    cross = Counter()
    disagree_examples = []
    for eye, by_src in eye_src.items():
        if len(by_src) < 2 or "odir5k_train" not in by_src:
            continue
        ref = by_src["odir5k_train"].most_common(1)[0][0]
        for src, labs in by_src.items():
            if src == "odir5k_train":
                continue
            lab = labs.most_common(1)[0][0]
            cross[(src, lab, ref)] += 1
            if lab != ref and len(disagree_examples) < 30:
                disagree_examples.append(f"{eye}: {src}={lab}  odir5k_train={ref}")
    cross_source_eye_labels = [{"source": s, "source_label": a, "odir_label": b, "eyes": n}
                               for (s, a, b), n in sorted(cross.items())]

    candidates = [r for r in records if r["include_default"] and r["readable"]
                  and r["target_label"] in C.CLASS_TO_IDX]
    class_counts = Counter(r["target_label"] for r in candidates)
    unique_candidates = Counter()
    seen = set()
    for r in candidates:
        key = r["near_dup_cluster"] or r["sha256"]
        if r["eye_id"] and (r["is_augmented_copy"] in (True, "True")):
            key = r["eye_id"]
        if (key, r["target_label"]) not in seen:
            seen.add((key, r["target_label"]))
            unique_candidates[r["target_label"]] += 1
    missing_classes = [c for c in C.TARGET_CLASSES if class_counts.get(c, 0) == 0]
    mx = max(class_counts.values()) if class_counts else 0
    mn = min(class_counts.values()) if class_counts else 0

    summary = {
        "dataset_root": str(root),
        "generated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "total_files": len(records) + len(non_images),
        "total_images": len(records),
        "non_image_files": non_images,
        "formats": cnt("format"), "modes": cnt("mode"), "extensions": cnt("ext"),
        "sizes": dict(Counter(f"{r['width']}x{r['height']}" for r in records).most_common(10)),
        "unreadable_images": [{"rel_path": r["rel_path"], "error": r["error"]} for r in records if not r["readable"]],
        "low_information_images": [r["rel_path"] for r in records if r["low_info"]],
        "images_by_role": cnt("role"),
        "images_by_source": cnt("source"),
        "source_x_label": {s: dict(c) for s, c in sorted(by_source.items())},
        "exact_duplicate_clusters": len(exact_clusters),
        "images_in_exact_duplicate_clusters": sum(len(m) for m in exact_clusters),
        "redundant_exact_copies": sum(len(m) - 1 for m in exact_clusters),
        "near_duplicate_candidate_pairs_phash": n_candidate_pairs,
        "near_duplicate_pairs_confirmed": n_pairs,
        "near_duplicate_clusters": len(near_clusters),
        "images_in_near_duplicate_clusters": sum(len(m) for m in near_clusters),
        "cross_source_overlap": {f"{a} <> {b}": n for (a, b), n in overlap.most_common()},
        "pre_augmented_sources": aug_summary,
        "profile": C.PROFILE,
        "cross_source_eye_labels_vs_odir": cross_source_eye_labels,
        "cross_source_eye_label_disagreement_examples": disagree_examples,
        "patient_ids_available": {s: sum(1 for r in records if r["source"] == s and r["patient_id"])
                                  for s in sorted({r["source"] for r in records})},
        "candidate_images_by_class": {c: class_counts.get(c, 0) for c in C.TARGET_CLASSES},
        "candidate_unique_images_by_class": {c: unique_candidates.get(c, 0) for c in C.TARGET_CLASSES},
        "missing_classes": missing_classes,
        "imbalance_ratio_max_over_min": round(mx / mn, 2) if mn else None,
        "directory_image_counts": dict(sorted(dir_counts.items())),
        "sources_config": [{k: s[k] for k in ("name", "prefix", "role", "include", "notes")} for s in C.SOURCES],
    }
    (out / "dataset_report.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    with (out / "class_distribution.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        labels = C.TARGET_CLASSES + [C.UNCERTAIN, C.MULTI_TARGET, C.OUT_OF_SCOPE, C.NON_FUNDUS, "(no label)"]
        w.writerow(["stage", "source", "role", "include_default"] + labels + ["total"])
        roles = {s["name"]: (s["role"], s["include"]) for s in C.SOURCES}
        for s, c in sorted(by_source.items()):
            role, inc = roles.get(s, ("unmapped", False))
            w.writerow(["inspection", s, role, inc] + [c.get(l, 0) for l in labels] + [sum(c.values())])

    write_text_report(out, summary, records)
    return summary


def write_text_report(out: Path, s: dict, records: list[dict]) -> None:
    L = []
    a = L.append
    a("EyeGuard-XAI — Phase 1 dataset inspection report")
    a("=" * 60)
    a(f"Dataset root : {s['dataset_root']}")
    a(f"Generated    : {s['generated']}")
    a(f"Total files  : {s['total_files']}   images: {s['total_images']}   "
      f"non-image: {len(s['non_image_files'])}")
    for f in s["non_image_files"]:
        a(f"   non-image: {f['rel_path']} ({f['kind']}, {f['file_size']} bytes)")
    a("")
    a("1. Directory structure (folders that directly contain images)")
    a("-" * 60)
    dirs = s["directory_image_counts"]
    collapsed = Counter()
    for d, n in dirs.items():
        parts = d.split("/")
        key = "/".join(parts[:2]) + ("/*" if d.startswith("RFMID/Hypertensive/") else "")
        if d.startswith("RFMID/Hypertensive/"):
            key = "RFMID/Hypertensive/IM*  (100 subfolders)"
        else:
            key = d
        collapsed[key] += n
    for d, n in collapsed.items():
        a(f"  {n:7d}  {d}")
    a("")
    a("2. Formats / colour modes / sizes")
    a("-" * 60)
    a(f"  formats   : {s['formats']}")
    a(f"  modes     : {s['modes']}")
    a(f"  extensions: {s['extensions']}")
    a(f"  sizes     : {s['sizes']}")
    a("")
    a("3. Sources, roles and label mapping")
    a("-" * 60)
    for sc in s["sources_config"]:
        n = s["images_by_source"].get(sc["name"], 0)
        a(f"  [{sc['role']:<19}] {'USE ' if sc['include'] else 'skip'} {n:6d}  {sc['prefix']}")
        a(f"        -> {sc['notes']}")
        lab = s["source_x_label"].get(sc["name"])
        if lab:
            a(f"        labels: {lab}")
    if "UNMAPPED" in s["images_by_source"]:
        a(f"  UNMAPPED images: {s['images_by_source']['UNMAPPED']}")
    a("")
    a("4. Data quality")
    a("-" * 60)
    a(f"  unreadable / corrupted images : {len(s['unreadable_images'])}")
    for u in s["unreadable_images"][:20]:
        a(f"     {u['rel_path']}: {u['error']}")
    a(f"  near-blank (low information)  : {len(s['low_information_images'])}")
    for u in s["low_information_images"][:20]:
        a(f"     {u}")
    a(f"  exact-duplicate clusters      : {s['exact_duplicate_clusters']} "
      f"({s['images_in_exact_duplicate_clusters']} images, {s['redundant_exact_copies']} redundant copies)")
    a(f"  near-duplicate check (training candidates): {s['near_duplicate_candidate_pairs_phash']} pHash "
      f"candidate pairs (Hamming <= {C.NEAR_DUP_MAX_HAMMING}), {s['near_duplicate_pairs_confirmed']} confirmed "
      f"by vessel-detail correlation >= {C.NEAR_DUP_MIN_CORR}")
    a(f"  duplicate clusters (exact, all images + confirmed near): {s['near_duplicate_clusters']} "
      f"({s['images_in_near_duplicate_clusters']} images)")
    a("  sources sharing duplicate clusters (top 15):")
    for k, n in list(s["cross_source_overlap"].items())[:15]:
        a(f"     {n:6d}  {k}")
    a("")
    a("5. Pre-augmented folders (several augmented copies of the same eye)")
    a("-" * 60)
    for k, v in s["pre_augmented_sources"].items():
        a(f"  {k:<55} images={v['images']:5d}  unique eyes={v['unique_eyes']:4d}  "
          f"(~{v['images'] / max(v['unique_eyes'], 1):.1f} copies/eye)")
    a("")
    if s.get("cross_source_eye_labels_vs_odir"):
        a("5b. Same eye in another source vs its original ODIR label (data.xlsx keywords)")
        a("-" * 60)
        for e in s["cross_source_eye_labels_vs_odir"]:
            flag = "" if e["source_label"] == e["odir_label"] else "   <-- disagrees"
            a(f"  {e['source']:<20} {e['source_label']:<26} ODIR: {e['odir_label']:<26} eyes={e['eyes']}{flag}")
        a("")
    a("6. Patient identifiers")
    a("-" * 60)
    for src, n in s["patient_ids_available"].items():
        if n:
            a(f"  {src:<28} {n} images carry a parsable patient id ('<id>_<left|right>')")
    a("  All other sources: no patient identifier in names or metadata; grouping falls back to")
    a("  image/eye identity + exact and perceptual-hash duplicate clusters.")
    a("")
    a("7. Target classes (sources marked USE, readable images)")
    a("-" * 60)
    for c in C.TARGET_CLASSES:
        a(f"  {c:<26} images={s['candidate_images_by_class'][c]:6d}   "
          f"independent (after collapsing dups/aug copies)={s['candidate_unique_images_by_class'][c]:6d}")
    a(f"  missing classes: {s['missing_classes'] or 'none'}")
    a(f"  imbalance (max/min images): {s['imbalance_ratio_max_over_min']}")
    a("")
    a("Full per-file details: inventory.csv; duplicate clusters: duplicate_clusters.csv")
    (out / "dataset_report.txt").write_text("\n".join(L) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dataset_root", type=Path)
    ap.add_argument("--profile", choices=["originals", "originals6", "copy"], default=C.PROFILE)
    ap.add_argument("--out", type=Path, default=None, help="default: the profile's reports folder")
    ap.add_argument("--time-budget", type=float, default=None,
                    help="seconds of hashing per run; rerun to resume (cache in <out>/.inspect_cache.jsonl)")
    ap.add_argument("--report-only", action="store_true")
    args = ap.parse_args()
    root = args.dataset_root.resolve()
    if not root.is_dir():
        sys.exit(f"Not a directory: {root}")
    C.set_profile(args.profile)
    C.set_data_root(root)
    args.out = args.out or C.REPORTS_DIR
    args.out.mkdir(parents=True, exist_ok=True)
    if not args.report_only:
        complete, n_new, n_total = run_scan(root, args.out, args.time_budget)
        print(f"scan: {n_new} images hashed this run, {n_total} images in tree, complete={complete}")
        if not complete:
            print("INCOMPLETE — rerun the same command to continue.")
            return 2
    s = build_reports(root, args.out, args.time_budget)
    if s is None:
        print("INCOMPLETE — rerun the same command to continue.")
        return 2
    print(f"reports written to {args.out}")
    print(f"images={s['total_images']} unreadable={len(s['unreadable_images'])} "
          f"exact-dup clusters={s['exact_duplicate_clusters']} near-dup clusters={s['near_duplicate_clusters']}")
    print("candidate images by class:", s["candidate_images_by_class"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
