"""
EyeGuard-XAI — deterministic image preprocessing shared by training, evaluation
and (Phase 4) the FastAPI inference service. Pure PIL + NumPy, so it can be
imported without PyTorch and gives identical output everywhere.

Pipeline (no random operations):
  1. open + fully decode (corrupt / truncated files raise). Large JPEGs are decoded
     with libjpeg DCT scaling to >= JPEG_DRAFT_SIZE px (same result every time; much
     faster for 3888x2592 ODIR / 2124x2056 Kaggle images; the output is 300 px anyway)
  2. EXIF orientation, convert to 3-channel RGB
  3. geometry, by config.PREPROCESS_MODE
       "crop_pad" (originals): crop to the bounding box of the fundus (pixels brighter
                   than CROP_THRESHOLD, rows/columns with >= 2% such pixels, +2% margin),
                   pad the shorter side with black to a square, resize to 300x300 bicubic.
                   Keeps the aspect ratio and the whole retina; only the black border is
                   removed. Falls back to pad-only if no fundus region is found.
       "resize"   (copy profile): resize to 300x300 (the images are already 300x300)
  4. [0,1] float32, ImageNet mean/std (EfficientNet-B3 IMAGENET1K_V1 weights)
  5. HWC -> CHW
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
from PIL import Image, ImageFile, ImageOps

try:
    from . import config as C  # type: ignore
except ImportError:  # running as a script from training/
    import config as C  # type: ignore

ImageFile.LOAD_TRUNCATED_IMAGES = False
Image.MAX_IMAGE_PIXELS = None

_INTERP = {"bicubic": Image.BICUBIC, "bilinear": Image.BILINEAR, "lanczos": Image.LANCZOS}
_MEAN = np.asarray(C.NORM_MEAN, dtype=np.float32).reshape(3, 1, 1)
_STD = np.asarray(C.NORM_STD, dtype=np.float32).reshape(3, 1, 1)

JPEG_DRAFT_SIZE = 1024
CROP_THRESHOLD = 15       # grey level (0-255) separating fundus from the black border
CROP_MIN_FRACTION = 0.02  # a row/column belongs to the fundus if >= 2% of it is brighter
CROP_MARGIN = 0.02


def load_rgb(path: str | Path) -> Image.Image:
    """Open, fully decode and return an RGB PIL image (raises on corrupt files)."""
    with Image.open(path) as im:
        if im.format == "JPEG" and max(im.size) > JPEG_DRAFT_SIZE:
            im.draft("RGB", (JPEG_DRAFT_SIZE, JPEG_DRAFT_SIZE))
        im.load()
        im = ImageOps.exif_transpose(im)
        return im.convert("RGB")


def fundus_crop_pad(img: Image.Image) -> Image.Image:
    w, h = img.size
    small = img.convert("L")
    scale = 1.0
    if max(w, h) > 512:
        scale = 512.0 / max(w, h)
        small = small.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.BILINEAR)
    m = np.asarray(small) > CROP_THRESHOLD
    rows = np.nonzero(m.mean(axis=1) >= CROP_MIN_FRACTION)[0]
    cols = np.nonzero(m.mean(axis=0) >= CROP_MIN_FRACTION)[0]
    if len(rows) and len(cols):
        y0, y1 = rows[0] / scale, (rows[-1] + 1) / scale
        x0, x1 = cols[0] / scale, (cols[-1] + 1) / scale
        my, mx = (y1 - y0) * CROP_MARGIN, (x1 - x0) * CROP_MARGIN
        box = (max(0, int(x0 - mx)), max(0, int(y0 - my)), min(w, int(np.ceil(x1 + mx))), min(h, int(np.ceil(y1 + my))))
        if (box[2] - box[0]) >= 0.2 * w and (box[3] - box[1]) >= 0.2 * h:
            img = img.crop(box)
    w, h = img.size
    s = max(w, h)
    if w != h:
        canvas = Image.new("RGB", (s, s), (0, 0, 0))
        canvas.paste(img, ((s - w) // 2, (s - h) // 2))
        img = canvas
    return img


def resize(img: Image.Image, size: int = C.IMAGE_SIZE) -> Image.Image:
    if img.size == (size, size):
        return img
    return img.resize((size, size), _INTERP[C.RESIZE_INTERPOLATION])


def prepare_geometry(img: Image.Image) -> Image.Image:
    """Deterministic geometry step (used by train AND eval, before any augmentation)."""
    if C.PREPROCESS_MODE == "crop_pad":
        img = fundus_crop_pad(img)
    return resize(img)


def to_normalized_chw(img: Image.Image) -> np.ndarray:
    arr = np.asarray(img, dtype=np.float32) / 255.0      # HWC, [0,1]
    arr = arr.transpose(2, 0, 1)                          # CHW
    return ((arr - _MEAN) / _STD).astype(np.float32)


def preprocess_eval(path: str | Path) -> np.ndarray:
    """Deterministic pipeline used for validation, test and inference."""
    return to_normalized_chw(prepare_geometry(load_rgb(path)))


def array_digest(arr: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(arr).tobytes()).hexdigest()


def preprocessing_spec() -> dict:
    geo = ("crop to fundus bounding box (grey > %d, rows/cols >= %.0f%%, +%.0f%% margin) -> pad to square "
           "with black -> resize" % (CROP_THRESHOLD, CROP_MIN_FRACTION * 100, CROP_MARGIN * 100)
           if C.PREPROCESS_MODE == "crop_pad" else "resize")
    return {
        "profile": C.PROFILE,
        "mode": C.PREPROCESS_MODE,
        "decode": f"full decode; JPEG > {JPEG_DRAFT_SIZE}px decoded with DCT scaling to >= {JPEG_DRAFT_SIZE}px",
        "color": "RGB (EXIF-transposed)",
        "geometry": f"{geo} {C.IMAGE_SIZE}x{C.IMAGE_SIZE} {C.RESIZE_INTERPOLATION}; aspect ratio preserved"
                    if C.PREPROCESS_MODE == "crop_pad" else f"resize {C.IMAGE_SIZE}x{C.IMAGE_SIZE}",
        "scale": "uint8 -> float32 / 255",
        "normalize_mean": list(C.NORM_MEAN),
        "normalize_std": list(C.NORM_STD),
        "layout": "CHW float32",
        "torchvision_reference": "EfficientNet_B3_Weights.IMAGENET1K_V1: resize 320 bicubic, "
                                 "center-crop 300, ImageNet mean/std",
        "deviation": "no 320->300 centre crop (it would cut the retinal rim); the fundus is cropped "
                     "to its own bounding box and padded instead",
    }


PREPROCESSING_SPEC = preprocessing_spec()  # backwards compatibility
