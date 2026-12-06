#!/usr/bin/env python3
"""
EyeGuard-XAI — export the prepared dataset for cloud training (Google Colab).

Every manifest image is run through the SAME deterministic geometry used for
evaluation and inference (preprocessing.prepare_geometry: crop fundus -> pad to
square -> 300x300 bicubic) and saved as a high-quality JPEG (quality 95, 4:4:4
chroma, i.e. no colour subsampling). Images are packed into small zip "shards"
so the export can be resumed after an interruption and never leaves a
half-written archive behind. Normalisation is NOT baked in; it is applied at
training time exactly as in preprocessing.to_normalized_chw.

    python export_for_colab.py "C:/Users/<you>/OneDrive/Desktop/FYP/datasets" --profile originals
    (rerun until it prints COMPLETE; finished shards are skipped)

Output folder (default: EyeGuard-XAI/colab_export_<profile>/):
    shards/shard_000.zip ...     images as  images/<split>/<label>/<index>.jpg
    export_manifest.csv          one row per image: image path inside the shards + split,
                                 label, group/patient/eye ids, source, copies_of_eye_in_split
    export_info.json             classes, preprocessing spec, settings, counts
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import sys
import time
import zipfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C  # noqa: E402

SHARD_SIZE = 250


def _export_one(args):
    """Worker (top level so Windows/spawn can pickle it): returns (index, jpeg bytes | None, error)."""
    root, rel, idx, profile, quality = args
    if C.PROFILE != profile:
        C.set_profile(profile)
    from preprocessing import load_rgb, prepare_geometry
    try:
        img = prepare_geometry(load_rgb(Path(root) / rel))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality, subsampling=0, optimize=True)
        return idx, buf.getvalue(), ""
    except Exception as e:  # noqa: BLE001
        return idx, None, f"{type(e).__name__}: {e}"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dataset_root", type=Path)
    ap.add_argument("--profile", choices=["originals", "originals6", "copy"], default=C.PROFILE)
    ap.add_argument("--manifest", type=Path, default=None)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--quality", type=int, default=95)
    ap.add_argument("--workers", type=int, default=max(1, min(4, os.cpu_count() or 1)))
    ap.add_argument("--time-budget", type=float, default=None, help="seconds per run; rerun to resume")
    args = ap.parse_args()

    root = args.dataset_root.resolve()
    C.set_profile(args.profile)
    C.set_data_root(root)
    manifest = args.manifest or C.MANIFEST_PATH
    out = args.out or (C.PROJECT_DIR / f"colab_export_{args.profile}")
    (out / "shards").mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    with open(manifest, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for i, r in enumerate(rows):
        r["index"] = i
        r["image"] = f"images/{r['split']}/{r['label']}/{i:05d}.jpg"
    n_shards = (len(rows) + SHARD_SIZE - 1) // SHARD_SIZE

    # images of the same eye in the same split (train keeps pre-augmented copies)
    copies = Counter((r["split"], r["eye_id"] or r["rel_path"]) for r in rows)
    for r in rows:
        r["copies_of_eye_in_split"] = copies[(r["split"], r["eye_id"] or r["rel_path"])]

    failures = []
    from multiprocessing import Pool
    with Pool(args.workers) as pool:
        for s in range(n_shards):
            final = out / "shards" / f"shard_{s:03d}.zip"
            if final.exists() and final.stat().st_size > 0:
                continue
            if args.time_budget is not None and time.time() - t0 > args.time_budget:
                done = sum(1 for k in range(n_shards) if (out / "shards" / f"shard_{k:03d}.zip").exists())
                print(f"{done}/{n_shards} shards done — INCOMPLETE, rerun to continue")
                return 2
            part = rows[s * SHARD_SIZE:(s + 1) * SHARD_SIZE]
            jobs = [(str(root), r["rel_path"], r["index"], args.profile, args.quality) for r in part]
            tmp = out / "shards" / f"shard_{s:03d}.zip.tmp"
            with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_STORED) as z:
                for idx, data, err in pool.imap(_export_one, jobs, chunksize=4):
                    if data is None:
                        failures.append((rows[idx]["rel_path"], err))
                        continue
                    z.writestr(rows[idx]["image"], data)
            os.replace(tmp, final)
            print(f"shard {s + 1}/{n_shards} written ({time.time() - t0:.0f}s)", flush=True)

    # every image actually present in the shards (also covers failures from earlier runs)
    present = set()
    for z in sorted((out / "shards").glob("shard_*.zip")):
        with zipfile.ZipFile(z) as zz:
            present.update(zz.namelist())
    missing = [r for r in rows if r["image"] not in present]
    if missing:
        errs = dict(failures)
        with (out / "export_failures.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["rel_path", "error"])
            for r in missing:
                w.writerow([r["rel_path"], errs.get(r["rel_path"], "failed in an earlier run")])
        print(f"{len(missing)} images missing from the shards — see export_failures.csv")
    failures = [(r["rel_path"], "") for r in missing]

    fields = ["image", "rel_path", "label", "label_idx", "split", "group_id", "patient_id", "eye_id",
              "source", "is_augmented_copy", "copies_of_eye_in_split", "shard"]
    with (out / "export_manifest.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            if r["image"] not in present:
                continue
            w.writerow({**{k: r[k] for k in fields if k in r}, "shard": f"shard_{r['index'] // SHARD_SIZE:03d}.zip"})

    from preprocessing import preprocessing_spec
    settings_path = Path(manifest).parent / "prepare_settings.json"
    info = {
        "classes": C.TARGET_CLASSES,
        "image_size": C.IMAGE_SIZE,
        "normalize_mean": list(C.NORM_MEAN),
        "normalize_std": list(C.NORM_STD),
        "export_format": f"JPEG quality {args.quality}, 4:4:4, after prepare_geometry (not normalised)",
        "preprocessing": preprocessing_spec(),
        "prepare_settings": json.loads(settings_path.read_text(encoding="utf-8")) if settings_path.exists() else {},
        "counts": {s: dict(Counter(r["label"] for r in rows if r["split"] == s)) for s in ("train", "val", "test")},
        "n_images": len(rows) - len(failures),
        "n_shards": n_shards,
        "failures": len(failures),
    }
    (out / "export_info.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    size = sum(p.stat().st_size for p in (out / "shards").glob("*.zip")) / 1e9
    print(f"COMPLETE: {info['n_images']} images in {n_shards} shards ({size:.2f} GB) -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
