"""
EyeGuard-XAI — inference service used by the FastAPI backend.

Loads the trained checkpoint (best.pt from Phase 2) and applies EXACTLY the
training-time preprocessing:
  original image -> preprocessing.prepare_geometry (crop fundus, pad, 300x300)
  -> JPEG quality 95 / 4:4:4 round-trip (the training images were exported this way)
  -> ImageNet normalisation
then returns calibrated probabilities, an uncertainty decision and a Grad-CAM map.
"""
from __future__ import annotations

import io
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from PIL import Image
from torchvision.models import efficientnet_b3

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "training"))
import config as C                                   # noqa: E402
from preprocessing import load_rgb, prepare_geometry, to_normalized_chw   # noqa: E402
from gradcam import GradCAM, overlay, cam_inside_fundus                   # noqa: E402
from explain import build_explanation, draw_landmarks                      # noqa: E402

C.set_profile("originals")

DISPLAY_NAMES = {
    "diabetic_retinopathy": "Diabetic retinopathy",
    "amd": "Age-related macular degeneration (AMD)",
    "glaucoma": "Glaucoma",
    "hypertensive_retinopathy": "Hypertensive retinopathy",
    "normal": "Normal",
    "other_disease": "Other eye condition (not one of the four target diseases) — refer for specialist review",
}


@dataclass
class Settings:
    model_path: Path = HERE / "models" / "best.pt"
    calibration_path: Path = HERE / "models" / "calibration.json"
    # Below this calibrated confidence the answer is "Other / Uncertain".
    # Chosen on the validation set (model effb3_v1): at 0.60, 98% of images get an answer
    # and accuracy on those rises from 92.4% to 93.4%. calibration.json can override it.
    uncertainty_threshold: float = 0.60
    # Hybrid: the 6-class model (v2) only decides "other eye condition or not"; the 5-class
    # model (v1) names the disease. Validated on images neither model trained on:
    # 85.5% accuracy / macro-F1 0.65 vs 83.0% / 0.59 for v2 alone; 82% of "other" cases caught,
    # 3% false "other" on target-disease images (threshold 0.40).
    gate_path: Path = HERE / "models" / "other_gate.pt"
    other_threshold: float = 0.40
    # Screening sensitivity boost (log-odds added before softmax). On v1 validation, +2 for
    # hypertensive retinopathy raised its recall from 25% to 44% at unchanged accuracy (92.3%).
    # calibration.json "class_bias" can override it.
    class_bias: dict = field(default_factory=lambda: {"hypertensive_retinopathy": 2.0})
    # Glaucoma specialist (second EfficientNet-B3, 448 px, trained with EyePACS-AIROGS-light-V2). On 164
    # validation photos neither model trained on: AUC 0.89 vs 0.83 for the main model; at 0.50 it adds
    # glaucoma answers where the main model says normal/glaucoma/uncertain (5% false alarms on other images).
    glaucoma_path: Path = HERE / "models" / "glaucoma_specialist.pt"
    glaucoma_threshold: float = 0.50  # fallback only: the threshold saved in the model file (0.761) is used
    # HR specialist (448 px, trained on the HRDC 2023 challenge data + EyeGuard HR images). HRDC validation:
    # AUC 0.96, sensitivity 88%, specificity 96%. On 430 EyeGuard validation photos it never trained on:
    # AUC 0.98; at 0.80 it finds 12/16 HR with 2.4% false alarms. Below 0.80 but >= 0.60 a "normal"
    # answer gets an advisory warning only.
    hr_path: Path = HERE / "models" / "hr_specialist.pt"
    hr_threshold: float = 0.80
    hr_flag_threshold: float = 0.60
    min_fundus_fraction: float = 0.30   # share of the image that must be retina
    # On the same 206 ODIR eyes, 224x224 re-saved copies agreed with the original photo only 47% of the
    # time (normal answers rose from 9% to 39%), so small uploads get an advisory warning.
    min_resolution: int = 400
    min_gray_std: float = 8.0           # near-blank image check
    # Monte Carlo Dropout (Gal & Ghahramani, 2016): the classifier's own dropout layer (p = 0.3, used in
    # training) stays switched on at inference and the head is sampled mc_samples times on the same image
    # features. The spread of the samples measures how unsure the model is about THIS image.
    # mc_mi_threshold: mutual information above which the answer is reported as "uncertain"
    # (calibration.json "mc_mi_threshold" can override it; 0 disables the rule).
    # 0.0032 = 85th percentile on validation photos: flagged photos were right 45% of the time vs 79% for the rest.
    mc_samples: int = 30
    mc_mi_threshold: float = 0.0032


@dataclass
class Prediction:
    label: str
    display_name: str
    confidence: float
    uncertain: bool
    probabilities: dict
    warnings: list = field(default_factory=list)
    gradcam_png: bytes | None = None
    preprocessed_png: bytes | None = None
    cam_on_retina: float | None = None
    top_class: str = ""
    explanation: dict | None = None
    checks: dict = field(default_factory=dict)
    mc_dropout: dict | None = None


class EyeGuardModel:
    def __init__(self, settings: Settings | None = None, device: str | None = None):
        self.s = settings or Settings()
        self.device = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
        if not self.s.model_path.exists():
            raise FileNotFoundError(f"model not found: {self.s.model_path} — copy best.pt from Phase 2 there")
        ck = torch.load(self.s.model_path, map_location="cpu", weights_only=True)   # data only: a tampered file cannot run code
        self.classes = list(ck.get("classes", C.TARGET_CLASSES))
        net = efficientnet_b3(weights=None)
        net.classifier[1] = nn.Linear(net.classifier[1].in_features, len(self.classes))
        net.load_state_dict(ck["model"])
        self.model = net.to(self.device).eval()
        self.meta = {"epoch": ck.get("epoch"), "val_macro_f1": ck.get("val_macro_f1")}
        self.meta["class_bias"] = None  # filled after settings are final
        self.temperature = 1.0
        if self.s.calibration_path.exists():
            cal = json.loads(self.s.calibration_path.read_text())
            self.temperature = float(cal.get("temperature", 1.0))
            if "uncertainty_threshold" in cal:
                self.s.uncertainty_threshold = float(cal["uncertainty_threshold"])
            if "class_bias" in cal:
                self.s.class_bias = dict(cal["class_bias"])
            if "mc_mi_threshold" in cal:
                self.s.mc_mi_threshold = float(cal["mc_mi_threshold"])
        self.bias = torch.tensor([float(self.s.class_bias.get(c, 0.0)) for c in self.classes])
        self.cam = GradCAM(self.model)
        self.meta["class_bias"] = self.s.class_bias
        # keep the pooled image features of the latest forward pass for Monte Carlo Dropout
        self._pooled = None
        self.model.avgpool.register_forward_hook(lambda m, i, o: setattr(self, "_pooled", o.detach().flatten(1)))
        drop = self.model.classifier[0]
        self.mc_p = float(drop.p) if isinstance(drop, nn.Dropout) else 0.0
        self.meta["mc_dropout"] = {"samples": self.s.mc_samples, "dropout_p": self.mc_p,
                                   "mi_threshold": self.s.mc_mi_threshold}
        self.gate = None
        self.disease_classes = list(self.classes)
        if self.s.gate_path.exists():
            g = torch.load(self.s.gate_path, map_location="cpu", weights_only=True)   # data only: a tampered file cannot run code
            gnet = efficientnet_b3(weights=None)
            gnet.classifier[1] = nn.Linear(gnet.classifier[1].in_features, len(g["classes"]))
            gnet.load_state_dict(g["model"])
            self.gate = gnet.to(self.device).eval()
            self.gate_other = list(g["classes"]).index("other_disease")
            self.gate_cam = GradCAM(self.gate)
            self.classes = self.disease_classes + ["other_disease"]
            self.meta["other_gate"] = {"epoch": g.get("epoch"), "classes": g["classes"]}
            if self.s.calibration_path.exists():
                cal = json.loads(self.s.calibration_path.read_text())
                self.s.other_threshold = float(cal.get("other_threshold", self.s.other_threshold))
        # specialist models: class -> (network, input size, threshold)
        self.specialists = {}
        for cls, path, thr, use_file_thr in (("glaucoma", self.s.glaucoma_path, self.s.glaucoma_threshold, True),
                                             ("hypertensive_retinopathy", self.s.hr_path, self.s.hr_threshold, False)):
            if not path.exists() or cls not in self.disease_classes:
                continue
            sk = torch.load(path, map_location="cpu", weights_only=True)   # data only: a tampered file cannot run code
            snet = efficientnet_b3(weights=None)
            snet.classifier[1] = nn.Linear(snet.classifier[1].in_features, 1)
            snet.load_state_dict(sk["model"])
            if use_file_thr and "threshold" in sk and thr == Settings.glaucoma_threshold:
                thr = float(sk["threshold"])
            self.specialists[cls] = (snet.to(self.device).eval(), int(sk.get("image_size", 448)), float(thr))
            self.meta[f"{cls}_specialist"] = {"epoch": sk.get("epoch"), "threshold": float(thr)}

    @staticmethod
    def _png(img: Image.Image) -> bytes:
        b = io.BytesIO()
        img.save(b, format="PNG")
        return b.getvalue()

    def preprocess(self, data: bytes) -> tuple[Image.Image, torch.Tensor, list]:
        warnings = []
        raw = load_rgb(io.BytesIO(data))
        self._last_size = raw.size
        img = prepare_geometry(raw)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=95, subsampling=0)   # identical to the training export
        img = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
        gray = np.asarray(img.convert("L"), dtype=np.float32)
        if gray.std() < self.s.min_gray_std:
            warnings.append("The image is almost blank; it is probably not a usable fundus photograph.")
        if (gray > 15).mean() < self.s.min_fundus_fraction:
            warnings.append("Very little retina is visible; check that this is a colour fundus photograph.")
        x = torch.from_numpy(to_normalized_chw(img)).unsqueeze(0).to(self.device)
        return img, x, warnings

    def specialist_probability(self, cls: str, img: Image.Image) -> float | None:
        """A specialist model on the same 300 px preprocessed image, resized to its input size (hflip TTA)."""
        if cls not in self.specialists:
            return None
        net, size, _ = self.specialists[cls]
        big = img.resize((size, size), Image.BICUBIC)
        x = torch.from_numpy(to_normalized_chw(big)).unsqueeze(0).to(self.device)
        with torch.no_grad():
            lo = (net(x) + net(torch.flip(x, dims=[3]))) / 2
        return float(torch.sigmoid(lo.float()).item())

    def mc_dropout(self, feats: torch.Tensor, seed: int = 0) -> dict:
        """Monte Carlo Dropout on the classifier head.

        feats: pooled features (1 x 1536) of one image. Returns the mean of mc_samples softmax outputs,
        the per-class standard deviation, predictive entropy, expected entropy and their difference,
        the mutual information (model / epistemic uncertainty, in nats)."""
        T, p = self.s.mc_samples, self.mc_p
        lin = self.model.classifier[1]
        g = torch.Generator().manual_seed(seed)                     # same image -> same numbers
        f = feats.float().cpu().repeat(T, 1)
        mask = torch.bernoulli(torch.full(f.shape, 1.0 - p), generator=g) / (1.0 - p) if p > 0 else torch.ones_like(f)
        with torch.no_grad():
            logits = (f * mask) @ lin.weight.float().cpu().T + lin.bias.float().cpu()
        probs = torch.softmax(logits / self.temperature + self.bias, 1)          # T x classes
        mean = probs.mean(0)
        ent = lambda q: float(-(q * torch.log(q.clamp_min(1e-12))).sum(-1).mean())
        h_pred, h_exp = ent(mean.unsqueeze(0)), ent(probs)
        k = int(mean.argmax())
        return {"samples": T, "dropout_p": p,
                "mean": {c: round(float(v), 4) for c, v in zip(self.disease_classes, mean)},
                "std": {c: round(float(v), 4) for c, v in zip(self.disease_classes, probs.std(0))},
                "top_class": self.disease_classes[k],
                "top_agreement": round(float((probs.argmax(1) == k).float().mean()), 3),   # share of samples voting top
                "predictive_entropy": round(h_pred, 4), "expected_entropy": round(h_exp, 4),
                "mutual_information": round(max(0.0, h_pred - h_exp), 4)}

    def glaucoma_probability(self, img: Image.Image) -> float | None:   # kept for older callers
        return self.specialist_probability("glaucoma", img)

    def predict(self, data: bytes, with_cam: bool = True) -> Prediction:
        img, x, warnings = self.preprocess(data)
        if with_cam:
            cam, logits = self.cam(x)
        else:
            with torch.no_grad():
                logits = self.model(x)[0]
            cam = None
        feats = self._pooled[:1].clone() if self._pooled is not None else None
        p5 = torch.softmax(logits.float().cpu() / self.temperature + self.bias, 0).numpy()
        k5 = int(p5.argmax())
        mc = self.mc_dropout(feats) if feats is not None and self.s.mc_samples > 0 else None
        p_other = 0.0
        if self.gate is not None:
            with torch.no_grad():
                p_other = float(torch.softmax(self.gate(x)[0].float(), 0)[self.gate_other])
            probs = np.append(p5 * (1.0 - p_other), p_other)   # combined, sums to 1
        else:
            probs = p5
        is_other = self.gate is not None and p_other >= self.s.other_threshold
        SPEC_TEXT = {
            "glaucoma": ("glaucoma check (a second model focused on the optic disc)",
                         "An optic-nerve examination is advised.",
                         "A second model specialised in glaucoma (trained on thousands of extra glaucoma photos, looking at the "
                         "optic disc in more detail) gave glaucoma {p}%."),
            "hypertensive_retinopathy": ("hypertensive retinopathy check (a second model trained on extra HR photos)",
                                         "A blood-pressure check and an eye examination are advised.",
                                         "A second model specialised in hypertensive retinopathy (trained on the HRDC challenge photos) "
                                         "gave hypertensive retinopathy {p}%."),
        }
        spec_p, spec_note = {}, {}
        for cls in ("glaucoma", "hypertensive_retinopathy"):
            pc = self.specialist_probability(cls, img)
            if pc is None:
                continue
            spec_p[cls] = pc
            thr = self.specialists[cls][2]
            if is_other or pc < thr:
                continue
            g = self.disease_classes.index(cls)
            top5 = self.disease_classes[k5]
            if top5 in ("normal", cls) or p5[k5] < self.s.uncertainty_threshold:
                new_g = max(float(p5[g]), pc)                       # specialist raises this class's score
                rest = 1.0 - float(p5[g])
                p5 = p5 * ((1.0 - new_g) / rest if rest > 0 else 0.0); p5[g] = new_g
                if k5 != g and with_cam:
                    cam, _ = self.cam(x, class_idx=g)
                k5 = int(p5.argmax())
                probs = np.append(p5 * (1.0 - p_other), p_other) if self.gate is not None else p5
                spec_note[cls] = "raised"
            else:
                warnings.append(f"The {SPEC_TEXT[cls][0]} also flagged possible {DISPLAY_NAMES[cls].lower()} "
                                f"({100 * pc:.0f}%). {SPEC_TEXT[cls][1]}")
                spec_note[cls] = "flagged"
        p_gl = spec_p.get("glaucoma")
        if is_other:
            k, conf = len(self.classes) - 1, p_other
            if with_cam:
                cam, _ = self.gate_cam(x, class_idx=self.gate_other)
        else:
            k, conf = k5, float(p5[k5])          # disease confidence from the 5-class model
        mc_flag = (mc is not None and self.s.mc_mi_threshold > 0 and not is_other and spec_note.get(self.classes[k]) != "raised"
                   and mc["mutual_information"] > self.s.mc_mi_threshold)
        uncertain = (not is_other and conf < self.s.uncertainty_threshold) or mc_flag or any(
            "blank" in w or "Very little retina" in w for w in warnings)
        if mc_flag:
            warnings.append(f"Monte Carlo Dropout: across {mc['samples']} repeated passes the model's own uncertainty was high "
                            f"(mutual information {mc['mutual_information']:.4f} > {self.s.mc_mi_threshold:.4f}), so the result is "
                            "marked uncertain and should be checked by an eye specialist.")
        w0, h0 = getattr(self, "_last_size", (9999, 9999))
        if min(w0, h0) < self.s.min_resolution:      # advisory only; does not force "uncertain"
            warnings.append(f"This photo is only {w0}x{h0} pixels. Small or re-saved copies lose detail and give less "
                            "reliable results, especially for glaucoma and hypertensive retinopathy. Upload the original "
                            "fundus photo from the camera if you have it.")
        pred = Prediction(
            label="uncertain" if uncertain else self.classes[k],
            display_name="Uncertain — refer for specialist review" if uncertain
            else DISPLAY_NAMES.get(self.classes[k], self.classes[k]),
            confidence=conf,
            uncertain=uncertain,
            probabilities={c: float(p) for c, p in zip(self.classes, probs)},
            warnings=warnings,
            preprocessed_png=self._png(img),
        )
        order = [i for i in np.argsort(-probs) if i != k]
        second = self.classes[int(order[0])] if order else None
        cam2 = None
        if cam is not None and second is not None and probs[int(order[0])] >= 0.05:
            if second == "other_disease":
                cam2, _ = self.gate_cam(x, class_idx=self.gate_other)
            else:
                cam2, _ = self.cam(x, class_idx=self.disease_classes.index(second))
        expl = build_explanation(pred.probabilities, self.classes[k], cam, second, cam2, img, uncertain)
        lm = expl.pop("_landmarks", {})
        for cls, pc in spec_p.items():
            pred.checks[f"{cls}_specialist"] = round(pc, 4)
            if spec_note.get(cls) == "raised" and self.classes[k] == cls:
                expl["why"].insert(1, SPEC_TEXT[cls][2].format(p=f"{100 * pc:.0f}"))
        p_hr = spec_p.get("hypertensive_retinopathy")
        if p_hr is not None and self.classes[k] == "normal" and not uncertain and \
                self.s.hr_flag_threshold <= p_hr < self.specialists["hypertensive_retinopathy"][2]:
            pred.warnings.append(f"The {SPEC_TEXT['hypertensive_retinopathy'][0]} found possible early signs of "
                                 f"hypertensive retinopathy ({100 * p_hr:.0f}%). Please have your blood pressure checked.")
        pred.explanation = expl
        if cam is not None:
            pred.gradcam_png = self._png(draw_landmarks(overlay(img, cam), lm))
            pred.cam_on_retina = cam_inside_fundus(cam, img)
            if pred.cam_on_retina is not None and pred.cam_on_retina < 0.5:  # uniform map ~0.78; v1 val mean 0.70
                pred.warnings.append("The model's attention is partly outside the retina; treat this result with caution.")
        pred.top_class = self.classes[k]
        pred.mc_dropout = mc
        return pred
