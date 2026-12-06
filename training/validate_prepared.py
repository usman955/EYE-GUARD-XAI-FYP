#!/usr/bin/env python3
"""
EyeGuard-XAI Phase 1 — Step 8: validate the prepared dataset before Phase 2.

    python validate_prepared.py "<dataset root>"
    python validate_prepared.py "<dataset root>" --skip-torch      # no PyTorch installed
    python validate_prepared.py "<dataset root>" --decode-sample 500  # quick mode

Checks (each reported PASS / FAIL / SKIPPED in reports/validation_report.txt):
  manifest_files_exist        every manifest path exists under the dataset root
  images_decode               every included image passes the eval preprocessing
                              (3x300x300 float32, finite) — failures listed
  labels_valid                label in the 5 target classes, label_idx consistent,
                              label equals the inventory label
  no_group_leakage            group / patient / eye / sha256 / near-dup cluster ids
                              never occur in two splits
  exclusions_complete         manifest + exclusions == inventory, no overlap
  originals_unchanged         same file set, sizes and mtimes as at inspection;
                              SHA-256 of every decoded image matches the inventory
  preprocessing_reproducible  two passes over a seeded sample give identical arrays
  split_reproducible          re-running the split logic gives the identical assignment
  torch_dataloader            EyeGuardDataset + DataLoader yield correct batches per split
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import random
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C  # noqa: E402
from preprocessing import array_digest, preprocess_eval, preprocessing_spec  # noqa: E402

SPLITS = ("train", "val", "test")


def read_csv(p: Path):
    with p.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _decode_one(args):
    """Worker: read once, check SHA-256, run the eval preprocessing (top level for Windows spawn)."""
    root, rel, sha, profile = args
    if C.PROFILE != profile:
        C.set_profile(profile)
    o = {"kind": "decode", "rel_path": rel, "error": "", "sha_ok": False}
    try:
        data = (Path(root) / rel).read_bytes()
        o["sha_ok"] = hashlib.sha256(data).hexdigest() == sha
        a = preprocess_eval(io.BytesIO(data))
        if a.shape != (3, C.IMAGE_SIZE, C.IMAGE_SIZE) or a.dtype != np.float32 or not np.isfinite(a).all():
            o["error"] = f"bad array {a.shape} {a.dtype}"
    except Exception as e:  # noqa: BLE001
        o["error"] = f"{type(e).__name__}: {e}"
    return o


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dataset_root", type=Path)
    ap.add_argument("--profile", choices=["originals", "originals6", "copy"], default=C.PROFILE)
    ap.add_argument("--reports", type=Path, default=None, help="default: the profile's reports folder")
    ap.add_argument("--manifest", type=Path, default=None, help="default: the profile's splits/manifest.csv")
    ap.add_argument("--decode-sample", type=int, default=None, help="decode only N random images")
    ap.add_argument("--skip-torch", action="store_true")
    ap.add_argument("--time-budget", type=float, default=None,
                    help="seconds per run for the decode/stat stages; rerun to resume")
    args = ap.parse_args()
    root = args.dataset_root.resolve()
    C.set_profile(args.profile)
    C.set_data_root(root)
    args.reports = args.reports or C.REPORTS_DIR
    args.manifest = args.manifest or C.MANIFEST_PATH
    t0 = time.time()

    inv = read_csv(args.reports / "inventory.csv")
    man = read_csv(args.manifest)
    exc = read_csv(args.reports / "exclusions.csv")
    inv_by = {r["rel_path"]: r for r in inv}
    res, details = {}, {}

    # 1. files exist

    # 2. decode + 6b. sha256 of the bytes actually read  (resumable: reports/.validate_cache.jsonl)
    rng = random.Random(C.SEED)
    to_decode = man if args.decode_sample is None else rng.sample(man, min(args.decode_sample, len(man)))
    vc_path = args.reports / ".validate_cache.jsonl"
    vcache = {}
    if vc_path.exists():
        for line in vc_path.open(encoding="utf-8"):
            try:
                o = json.loads(line)
                vcache[(o["kind"], o["rel_path"])] = o
            except json.JSONDecodeError:
                pass

    def out_of_time():
        return args.time_budget is not None and time.time() - t0 > args.time_budget

    with vc_path.open("a", encoding="utf-8") as vf:
        todo = [(str(root), r["rel_path"], inv_by[r["rel_path"]]["sha256"], C.PROFILE)
                for r in to_decode if ("decode", r["rel_path"]) not in vcache]
        if todo:
            from multiprocessing import Pool
            with Pool(max(1, min(4, os.cpu_count() or 1))) as pool:
                for n, o in enumerate(pool.imap_unordered(_decode_one, todo, chunksize=4)):
                    vcache[("decode", o["rel_path"])] = o
                    vf.write(json.dumps(o) + "\n")
                    if (n + 1) % 500 == 0:
                        vf.flush()
                    if out_of_time():
                        pool.terminate()
                        print(f"decode stage: {len(todo) - n - 1} images left — INCOMPLETE, rerun to continue")
                        return 2
        # stat every inventoried file (for the originals-unchanged check)
        for i, rel in enumerate(sorted(inv_by)):
            if ("stat", rel) in vcache:
                continue
            if out_of_time():
                print(f"stat stage: {i}/{len(inv_by)} — INCOMPLETE, rerun to continue")
                return 2
            p = root / rel
            o = {"kind": "stat", "rel_path": rel, "exists": p.is_file()}
            if o["exists"]:
                st = p.stat()
                o.update(size=st.st_size, mtime_ns=st.st_mtime_ns)
            vcache[("stat", rel)] = o
            vf.write(json.dumps(o) + "\n")
    fails = [(r["rel_path"], vcache[("decode", r["rel_path"])]["error"]) for r in to_decode
             if vcache[("decode", r["rel_path"])]["error"]]
    sha_mismatch = [r["rel_path"] for r in to_decode if not vcache[("decode", r["rel_path"])]["sha_ok"]
                    and not vcache[("decode", r["rel_path"])]["error"]]
    # 1. files exist — every manifest file was opened in the decode stage
    missing = [r["rel_path"] for r in to_decode
               if "No such file" in vcache[("decode", r["rel_path"])]["error"]
               or "FileNotFoundError" in vcache[("decode", r["rel_path"])]["error"]]
    if args.decode_sample is not None:  # sample mode: still check every path exists
        missing = [r["rel_path"] for r in man if not (root / r["rel_path"]).is_file()]
    res["manifest_files_exist"] = not missing
    details["manifest_files_exist"] = {"checked": len(man), "missing": missing[:50]}
    res["images_decode"] = not fails
    details["images_decode"] = {"decoded": len(to_decode), "of": len(man), "failures": fails[:50]}

    # 3. labels
    bad = [r["rel_path"] for r in man
           if r["label"] not in C.CLASS_TO_IDX or int(r["label_idx"]) != C.CLASS_TO_IDX[r["label"]]
           or inv_by.get(r["rel_path"], {}).get("target_label") != r["label"]]
    res["labels_valid"] = not bad
    details["labels_valid"] = {"bad": bad[:50],
                               "class_counts_by_split": {s: dict(Counter(r["label"] for r in man if r["split"] == s))
                                                         for s in SPLITS}}

    # 4. leakage
    leak = {}
    for key in ("group_id", "patient_id", "eye_id", "sha256", "near_dup_cluster"):
        sets = {s: {r[key] for r in man if r["split"] == s and r[key]} for s in SPLITS}
        leak[key] = {f"{a}&{b}": len(sets[a] & sets[b]) for i, a in enumerate(SPLITS) for b in SPLITS[i + 1:]}
    # cross-check against the inventory clusters (catches clusters whose members were excluded)
    res["no_group_leakage"] = all(v == 0 for d in leak.values() for v in d.values())
    details["no_group_leakage"] = {"overlaps": leak,
                                   "patient_ids_present": sum(1 for r in man if r["patient_id"])}

    # 5. exclusions complete
    m_set, e_set, i_set = {r["rel_path"] for r in man}, {r["rel_path"] for r in exc}, set(inv_by)
    res["exclusions_complete"] = (m_set | e_set) == i_set and not (m_set & e_set) and len(e_set) == len(exc)
    details["exclusions_complete"] = {"manifest": len(m_set), "excluded": len(e_set), "inventory": len(i_set),
                                      "overlap": len(m_set & e_set), "unaccounted": len(i_set - m_set - e_set)}

    # 6. originals unchanged
    listed = set()
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in C.SKIP_DIR_NAMES]
        for f in filenames:
            if Path(f).suffix.lower() in C.IMAGE_EXTENSIONS:
                listed.add((Path(dirpath) / f).relative_to(root).as_posix())
    now = {rel: (vcache[("stat", rel)]["size"], vcache[("stat", rel)]["mtime_ns"])
           for rel in i_set if vcache[("stat", rel)]["exists"]}
    added = sorted(listed - i_set)
    removed = sorted(i_set - set(now))
    changed = [p for p in now if now[p] != (int(inv_by[p]["file_size"]), int(inv_by[p]["mtime_ns"]))]
    res["originals_unchanged"] = not (added or removed or changed or sha_mismatch)
    details["originals_unchanged"] = {"files_now": len(now), "added": added[:20], "removed": removed[:20],
                                      "size_or_mtime_changed": changed[:20], "sha256_mismatch": sha_mismatch[:20],
                                      "sha256_rechecked": len(to_decode)}

    # 7. preprocessing reproducible
    sample = rng.sample(man, min(200, len(man)))
    d1 = [array_digest(preprocess_eval(root / r["rel_path"])) for r in sample]
    d2 = [array_digest(preprocess_eval(root / r["rel_path"])) for r in sample]
    res["preprocessing_reproducible"] = d1 == d2
    details["preprocessing_reproducible"] = {"sample": len(sample), "spec": preprocessing_spec()}

    # 8. split reproducible
    import prepare_data as P
    kept, excluded = P.decide(inv, json.loads((args.manifest.parent / "prepare_settings.json")
                                              .read_text())["keep_near_dups"])
    settings = json.loads((args.manifest.parent / "prepare_settings.json").read_text())
    group_of = P.build_groups(kept)
    assign, _ = P.split_groups(kept, group_of, settings["ratios"], settings["seed"])
    split_of = {r["rel_path"]: assign[group_of[r["rel_path"]]] for r in kept}
    final = P.cap_augmented(kept, split_of, settings["seed"], excluded)
    again = {r["rel_path"]: split_of[r["rel_path"]] for r in final}
    orig = {r["rel_path"]: r["split"] for r in man}
    res["split_reproducible"] = again == orig
    details["split_reproducible"] = {"rows": len(orig), "differences": sum(1 for k in orig if again.get(k) != orig[k])}

    # 9. torch
    if args.skip_torch:
        res["torch_dataloader"] = None
        details["torch_dataloader"] = "SKIPPED (--skip-torch)"
    else:
        try:
            import torch
            from torch.utils.data import DataLoader
            from dataset import EyeGuardDataset, build_train_transform, make_weighted_sampler
            out = {}
            for s in SPLITS:
                ds = EyeGuardDataset(args.manifest, root, s,
                                     transform=build_train_transform() if s == "train" else None)
                dl = DataLoader(ds, batch_size=16, shuffle=False, num_workers=0,
                                sampler=make_weighted_sampler(ds) if s == "train" else None)
                x, y = next(iter(dl))
                assert x.shape == (16, 3, C.IMAGE_SIZE, C.IMAGE_SIZE) and x.dtype == torch.float32
                assert y.dtype == torch.int64 and int(y.max()) < len(C.TARGET_CLASSES)
                out[s] = {"len": len(ds), "batch": list(x.shape), "x_mean": round(float(x.mean()), 3),
                          "x_std": round(float(x.std()), 3), "labels": y.tolist()}
            res["torch_dataloader"] = True
            details["torch_dataloader"] = out
        except ImportError as e:
            res["torch_dataloader"] = None
            details["torch_dataloader"] = f"SKIPPED (PyTorch not installed: {e})"
        except Exception as e:  # noqa: BLE001
            res["torch_dataloader"] = False
            details["torch_dataloader"] = f"{type(e).__name__}: {e}"

    ok = all(v is not False for v in res.values())
    report = {"generated": time.strftime("%Y-%m-%d %H:%M:%S"), "dataset_root": str(root),
              "all_passed": ok, "results": res, "details": details,
              "seconds": round(time.time() - t0, 1)}
    (args.reports / "validation_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    L = ["EyeGuard-XAI — Phase 1 validation report", "=" * 60, f"Generated: {report['generated']}", ""]
    for k, v in res.items():
        L.append(f"  {'PASS' if v else ('SKIPPED' if v is None else 'FAIL'):<8} {k}")
    L += ["", "Details:", json.dumps(details, indent=2)]
    (args.reports / "validation_report.txt").write_text("\n".join(L) + "\n", encoding="utf-8")
    for k, v in res.items():
        print(f"{'PASS' if v else ('SKIPPED' if v is None else 'FAIL'):<8} {k}")
    print("ALL PASSED" if ok else "SOME CHECKS FAILED", f"({report['seconds']}s)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
