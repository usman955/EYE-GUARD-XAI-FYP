"""
EyeGuard-XAI — Phase 3: Grad-CAM for the torchvision EfficientNet-B3 classifier.

Grad-CAM (Selvaraju et al., 2017): the gradient of the target class score with
respect to the last convolutional feature map is averaged per channel to give
channel weights; the weighted sum of the feature maps, passed through ReLU and
up-sampled to the input size, shows which regions raised that class score.

Target layer: model.features[-1] — the final 1x1 conv + BN + SiLU block
(1536 channels, 10x10 for a 300x300 input), the last spatial layer before pooling.
"""
from __future__ import annotations

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image


class GradCAM:
    def __init__(self, model: torch.nn.Module, target_layer: torch.nn.Module | None = None):
        self.model = model
        self.layer = target_layer if target_layer is not None else model.features[-1]
        self._acts = None
        self._grads = None
        self._h1 = self.layer.register_forward_hook(self._save_acts)
        self._h2 = self.layer.register_full_backward_hook(self._save_grads)

    def _save_acts(self, _m, _inp, out):
        self._acts = out

    def _save_grads(self, _m, _gin, gout):
        self._grads = gout[0]

    def close(self):
        self._h1.remove()
        self._h2.remove()

    def __call__(self, x: torch.Tensor, class_idx: int | None = None):
        """x: (1,3,H,W). Returns (cam HxW in [0,1] as numpy, logits (K,) tensor)."""
        self.model.eval()
        x = x.requires_grad_(False)
        with torch.enable_grad():
            logits = self.model(x)
            idx = int(logits.argmax(1)) if class_idx is None else int(class_idx)
            self.model.zero_grad(set_to_none=True)
            logits[0, idx].backward()
        acts, grads = self._acts.detach(), self._grads.detach()
        weights = grads.mean(dim=(2, 3), keepdim=True)            # (1,C,1,1)
        cam = F.relu((weights * acts).sum(1, keepdim=True))       # (1,1,h,w)
        cam = F.interpolate(cam, size=x.shape[-2:], mode="bilinear", align_corners=False)[0, 0]
        cam = cam.cpu().numpy()
        cam = (cam - cam.min()) / (cam.max() - cam.min() + 1e-8)
        return cam, logits.detach()[0]


def _jet(v: np.ndarray) -> np.ndarray:
    """Map [0,1] -> RGB uint8 with a jet-like colormap (no matplotlib dependency)."""
    r = np.clip(1.5 - np.abs(4 * v - 3), 0, 1)
    g = np.clip(1.5 - np.abs(4 * v - 2), 0, 1)
    b = np.clip(1.5 - np.abs(4 * v - 1), 0, 1)
    return (np.stack([r, g, b], -1) * 255).astype(np.uint8)


def overlay(image: Image.Image, cam: np.ndarray, alpha: float = 0.45) -> Image.Image:
    """Blend the heatmap over the (preprocessed, 300x300) RGB image; black border stays dark."""
    base = np.asarray(image.convert("RGB").resize(cam.shape[::-1]), dtype=np.float32)
    heat = _jet(cam).astype(np.float32)
    a = alpha * cam[..., None] ** 0.5          # stronger where the model attends
    out = base * (1 - a) + heat * a
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))


def cam_inside_fundus(cam: np.ndarray, image: Image.Image, threshold: int = 15) -> float | None:
    """Fraction of Grad-CAM mass that lies on the retina (sanity metric; ~1.0 is expected).
    A low value means the model looks at the black border / corners — a red flag."""
    if cam.sum() < 1e-6:          # no positive evidence at all: metric undefined
        return None
    lum = np.asarray(image.convert("L").resize(cam.shape[::-1]))
    mask = lum > threshold
    return float(cam[mask].sum() / (cam.sum() + 1e-8))
