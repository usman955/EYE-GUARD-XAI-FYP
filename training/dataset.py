"""
EyeGuard-XAI — PyTorch Dataset over the Phase 1 split manifest.

    from dataset import EyeGuardDataset, build_train_transform, make_weighted_sampler
    train_ds = EyeGuardDataset(manifest, data_root, "train", transform=build_train_transform())
    val_ds   = EyeGuardDataset(manifest, data_root, "val")      # deterministic eval pipeline
    loader   = DataLoader(train_ds, batch_size=32, sampler=make_weighted_sampler(train_ds))

val/test always use preprocessing.preprocess_eval — the same function the
FastAPI service will call — so evaluation and inference cannot drift apart.
Random augmentation exists only in build_train_transform() and is only meant
for the train split (Phase 2).
"""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Callable, Optional

import numpy as np
import torch
from torch.utils.data import Dataset, WeightedRandomSampler

try:
    from . import config as C
    from .preprocessing import load_rgb, prepare_geometry, to_normalized_chw, preprocess_eval
except ImportError:
    import config as C
    from preprocessing import load_rgb, prepare_geometry, to_normalized_chw, preprocess_eval


class EyeGuardDataset(Dataset):
    def __init__(self, manifest: str | Path, data_root: str | Path, split: str,
                 transform: Optional[Callable] = None, return_path: bool = False):
        if split not in ("train", "val", "test"):
            raise ValueError(split)
        if split != "train" and transform is not None:
            raise ValueError("val/test must use the deterministic eval pipeline (transform=None)")
        self.root = Path(data_root)
        # use the profile (preprocessing mode) the manifest was built with
        settings = Path(manifest).parent / "prepare_settings.json"
        self.profile = C.PROFILE
        if settings.exists():
            import json
            prof = json.loads(settings.read_text(encoding="utf-8")).get("profile")
            if prof:
                self.profile = prof
                if prof != C.PROFILE:
                    C.set_profile(prof)
        self.split = split
        self.transform = transform
        self.return_path = return_path
        with open(manifest, encoding="utf-8") as f:
            self.rows = [r for r in csv.DictReader(f) if r["split"] == split]
        if not self.rows:
            raise RuntimeError(f"no rows for split '{split}' in {manifest}")
        self.classes = list(C.TARGET_CLASSES)
        self.targets = [int(r["label_idx"]) for r in self.rows]

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, i):
        if C.PROFILE != self.profile:  # DataLoader workers on Windows re-import config
            C.set_profile(self.profile)
        r = self.rows[i]
        path = self.root / r["rel_path"]
        if self.transform is None:
            x = torch.from_numpy(preprocess_eval(path))
        else:
            x = self.transform(load_rgb(path))
        y = int(r["label_idx"])
        return (x, y, r["rel_path"]) if self.return_path else (x, y)

    def class_counts(self) -> list[int]:
        return np.bincount(self.targets, minlength=len(self.classes)).tolist()


def build_train_transform():
    """Training-only augmentation (Phase 2). Output matches preprocess_eval's layout
    and normalisation, so only the random part differs from evaluation."""
    from torchvision import transforms as T

    return T.Compose([
        T.Lambda(prepare_geometry),  # same deterministic crop/pad/resize as eval
        T.RandomHorizontalFlip(),
        T.RandomRotation(15, interpolation=T.InterpolationMode.BILINEAR),
        T.ColorJitter(brightness=0.15, contrast=0.15, saturation=0.1),
        T.Lambda(_to_tensor),
    ])


def _to_tensor(im):  # module-level so DataLoader workers can pickle it on Windows
    return torch.from_numpy(to_normalized_chw(im))


def class_weight_tensor(ds: EyeGuardDataset) -> torch.Tensor:
    counts = torch.tensor(ds.class_counts(), dtype=torch.float32)
    w = counts.sum() / (len(counts) * counts.clamp(min=1))
    return w


def make_weighted_sampler(ds: EyeGuardDataset, seed: int = C.SEED) -> WeightedRandomSampler:
    if ds.split != "train":
        raise ValueError("weighted sampling is for the train split only")
    counts = ds.class_counts()
    weights = [1.0 / counts[t] for t in ds.targets]
    g = torch.Generator().manual_seed(seed)
    return WeightedRandomSampler(weights, num_samples=len(weights), replacement=True, generator=g)
