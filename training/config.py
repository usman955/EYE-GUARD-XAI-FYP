"""
EyeGuard-XAI — Phase 1 configuration.

Everything that encodes a *decision* about the data lives here, so it can be
reviewed and changed without touching the scripts:

  * TARGET_CLASSES            the five training classes
  * SOURCES                   one entry per source folder found in the dataset root:
                              its role, how labels are read, how they map to the
                              target classes, whether it is used by default, and why
  * split / hashing / preprocessing parameters

Source registry was written after inspecting the actual folder
"Preprocess Data" (a 300x300 JPG copy of Desktop/FYP/datasets, see
preprocessing_report.csv in the dataset root). Paths are relative to the
dataset root and use forward slashes.
"""
from __future__ import annotations

import re
from pathlib import Path

# --------------------------------------------------------------------------
# Paths (all overridable from the command line)
# --------------------------------------------------------------------------
TRAINING_DIR = Path(__file__).resolve().parent
PROJECT_DIR = TRAINING_DIR.parent
REPORTS_DIR = TRAINING_DIR / "reports"
MANIFEST_PATH = TRAINING_DIR / "splits" / "manifest.csv"

# Directories under the dataset root that are never inventoried (our own output).
SKIP_DIR_NAMES = {"EyeGuard-XAI", ".ipynb_checkpoints", "__pycache__", ".cache"}

# Profile: "originals" = Desktop/FYP/datasets (original resolution + label files),
#          "copy"      = the 300x300 JPG copy in "Preprocess Data" (first Phase 1 run).
# Every script takes --profile; set_profile() at the bottom of this file applies it.
PROFILE = "originals"

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp"}
LABEL_FILE_EXTENSIONS = {".csv", ".xlsx", ".xls", ".json", ".txt", ".xml", ".mat"}

# --------------------------------------------------------------------------
# Target classes (fixed order = label index used by the model)
# --------------------------------------------------------------------------
TARGET_CLASSES = [
    "diabetic_retinopathy",
    "amd",
    "glaucoma",
    "hypertensive_retinopathy",
    "normal",
]
CLASS_TO_IDX = {c: i for i, c in enumerate(TARGET_CLASSES)}
OUT_OF_SCOPE = "__out_of_scope__"  # a real label that is not one of the 5 classes
UNCERTAIN = "__uncertain__"        # 'suspected ...' / glaucoma-suspect findings
MULTI_TARGET = "__multiple_targets__"  # one eye carries two or more of the 5 classes

# --------------------------------------------------------------------------
# Splitting
# --------------------------------------------------------------------------
SEED = 42
SPLIT_RATIOS = {"train": 0.70, "val": 0.15, "test": 0.15}

# Pre-augmented sources (several augmented copies of one eye): how many copies of
# the same eye may appear in val/test. 1 = only one copy per eye, so evaluation
# metrics are not inflated by near-identical copies. None = keep all.
EVAL_MAX_COPIES_PER_EYE = 1
TRAIN_MAX_COPIES_PER_EYE = None

# --------------------------------------------------------------------------
# Duplicate detection
# --------------------------------------------------------------------------
PHASH_SIZE = 8            # 8x8 low-frequency DCT -> 64-bit hash
PHASH_HIGHFREQ = 4        # image is shrunk to 32x32 before DCT
NEAR_DUP_MAX_HAMMING = 4  # <= 4 of 64 bits differ -> near-duplicate CANDIDATE
# pHash alone over-matches fundus photos (shared black border + bright disc), so every
# candidate pair is verified: correlation of the high-pass green channel (vessel detail)
# inside the common fundus mask. Checked visually on this dataset: different eyes
# mostly < 0.45; 0.5-0.7 are the same eye with a small shift / different enhancement;
# > 0.9 the same image re-encoded or re-filed. 0.5 errs towards grouping (leakage-safe).
NEAR_DUP_MIN_CORR = 0.50
LOW_INFO_STD = 8.0        # grayscale std below this -> flagged as near-blank (not auto-excluded)

# --------------------------------------------------------------------------
# Preprocessing (must match the later inference pipeline exactly)
# --------------------------------------------------------------------------
# torchvision EfficientNet_B3_Weights.IMAGENET1K_V1 documents:
#   resize 320 (bicubic) -> center-crop 300 -> [0,1] -> ImageNet mean/std.
# All images in this dataset are already 300x300, and the fundus disc fills the
# frame, so a 320->300 centre crop would cut the retinal rim. We therefore resize
# directly to 300x300 (bicubic, a no-op for 300x300 inputs) with no crop and apply
# the same ImageNet normalisation. Documented deviation; see dataset_report.txt.
IMAGE_SIZE = 300
RESIZE_INTERPOLATION = "bicubic"
NORM_MEAN = (0.485, 0.456, 0.406)
NORM_STD = (0.229, 0.224, 0.225)

# --------------------------------------------------------------------------
# Source registry
# --------------------------------------------------------------------------
# role:
#   primary            labelled source, usable for training if include=True
#   derived_copy       a copy/re-export/merge of another source in this folder
#   unlabeled          disease images whose label file is NOT present here
#   non_fundus         not colour fundus photographs (OCT, ERG, masks, figures...)
#   not_disease_labeled fundus images without disease labels (segmentation/biometrics)
#   unknown_provenance labelled only by a folder name of unknown origin
#
# label: how the raw label is read
#   ("parent",)                  name of the image's parent folder
#   ("regex", pattern)           named group 'lab' from the file name
#   ("const", value)
#   None                         no label
#
# label_map: raw label -> target class / OUT_OF_SCOPE / "__non_fundus__"
#
# id: how the patient / eye / source-image identity is parsed from the name
#   "kaggle13", "odir", "aptos", None
NON_FUNDUS = "__non_fundus__"

DR = "diabetic_retinopathy"
HR = "hypertensive_retinopathy"

SOURCES = [
    # ---------------- primary, labelled ----------------
    dict(
        name="kaggle_fundus13",
        prefix="Diabetic Retinopathy and Retinal Diseases Fundus I",
        role="primary", include=True, label=("parent",), id="kaggle13",
        label_map={
            "1.Dry AMD": "amd", "2.Wet AMD": "amd",
            "3.Mild DR": DR, "4.Moderate DR": DR, "5.Severe DR": DR,
            "6.Proliferate DR": DR, "12. Advanced PDR": DR, "13. Very Severe NPDR": DR,
            "10.Glaucoma": "glaucoma", "11.Normal Fundus": "normal",
            "8.Hypertensive Retinopathy": HR,
            "7.Cataract": OUT_OF_SCOPE, "9.Pathological Myopia": OUT_OF_SCOPE,
        },
        notes="Kaggle 13-class fundus set. AMD/glaucoma/HR/severe-DR folders are "
              "pre-augmented (name '<Class><id>_<eye>_0_<n>.jpg': several rotated, "
              "colour-enhanced copies of one ODIR eye). DR grades merged into one class.",
    ),
    dict(
        name="aptos_binary_dr",
        prefix="Diagnosis of Diabetic Retinopathy",
        role="primary", include=True, label=("parent",), id="aptos",
        label_map={"DR": DR, "No_DR": "normal"},
        notes="APTOS-2019-derived binary DR set (Roboflow export). 'No_DR' means no "
              "diabetic retinopathy; mapping it to 'normal' is an ASSUMPTION (other "
              "pathology was not graded). Toggle via APTOS_NO_DR_AS_NORMAL.",
    ),
    dict(
        name="amdnet23",
        prefix="AMDNet23 Fundus Image Dataset for  Age-Related Macular Degeneration Disease Detection",
        role="primary", include=True, label=("parent",), id=None,
        label_map={"amd": "amd", "normal": "normal", "diabetes": DR, "cataract": OUT_OF_SCOPE},
        notes="AMDNet23 (amd/cataract/diabetes/normal). 'diabetes' assumed = DR fundus.",
    ),
    dict(
        name="refuge_train",
        prefix="processed_glaucoma/train",
        role="primary", include=True, label=("regex", r"^(?P<lab>[gn])\d+"), id=None,
        label_map={"g": "glaucoma", "n": "normal"},
        notes="REFUGE training images: g####=glaucoma, n####=non-glaucoma. "
              "'Non-glaucoma' -> 'normal' is an ASSUMPTION.",
    ),
    dict(
        name="odir_processed",
        prefix="ODIR_Processed",
        role="primary", include=True, label=("parent",), id="odir",
        label_map={"A": "amd", "H": HR, "N": "normal"},
        notes="ODIR-5K eyes sorted into A/H/N folders by an earlier script. The ODIR "
              "annotation file itself is not in this folder, so the sort cannot be re-verified.",
    ),
    dict(
        name="amd_fundus_oct",
        prefix="data",
        role="primary", include=True,
        label=("regex", r"^(?P<lab>dryAMD_fp|wetAMD_fp|healthy_fp|dryAMD_oc|wetAMD_oc|healthy_oc)"),
        id=None,
        label_map={"dryAMD_fp": "amd", "wetAMD_fp": "amd", "healthy_fp": "normal",
                   "dryAMD_oc": NON_FUNDUS, "wetAMD_oc": NON_FUNDUS, "healthy_oc": NON_FUNDUS},
        notes="Paired fundus (fp) + OCT (oct) AMD set. Only fundus photos are used.",
    ),
    # ---------------- labelled only by a folder name of unknown origin ----------------
    dict(name="rfmid_hypertensive_folder", prefix="RFMID/Hypertensive", role="unknown_provenance",
         include=False, label=("const", "Hypertensive"), id=None,
         label_map={"Hypertensive": HR},
         notes="100 IM###### folders, each 1 fundus + artery/vein/vessel masks. Matches the "
               "'Data on Fundus Images for Vessels Segmentation, Detection of HR, DR and "
               "Papilledema' set; whether every image is HR is not verifiable here. Masks are non-fundus."),
    dict(name="normal_folder", prefix="normal", role="unknown_provenance", include=False,
         label=("const", "normal"), id=None, label_map={"normal": "normal"},
         notes="93 n####.jpg of unknown origin."),
    dict(name="amd_processed", prefix="AMD_Processed", role="unknown_provenance", include=False,
         label=("const", "A"), id=None, label_map={"A": "amd"},
         notes="129 '<n>_A.jpg' of unknown origin (possibly an earlier AMD extraction)."),
    # ---------------- copies / merges of sources above ----------------
    dict(name="retino_copy", prefix="retino", role="derived_copy", include=False, label=("parent",), id="aptos",
         label_map={"DR": DR, "No_DR": "normal"}, notes="Same file names as 'Diagnosis of Diabetic Retinopathy'."),
    dict(name="processed_dr_copy", prefix="Processed(DR)_dataset", role="derived_copy", include=False,
         label=("parent",), id="aptos", label_map={"DR": DR, "No_DR": "normal"},
         notes="Same file names as 'Diagnosis of Diabetic Retinopathy' (+11 No_DR in train)."),
    dict(name="archive3_copy", prefix="archive (3)", role="derived_copy", include=False, label=("parent",),
         id="aptos", label_map={"DR": DR, "No_DR": "normal"}, notes="Test split of the same APTOS set."),
    dict(name="eyeguard_combined", prefix="EyeGuard_Combined", role="derived_copy", include=False,
         label=("parent",), id=None, label_map={}, notes="Earlier project merge of other sources."),
    dict(name="separated", prefix="Separated", role="derived_copy", include=False, label=("parent",),
         id=None, label_map={}, notes="Earlier project merge of other sources."),
    # ---------------- disease images whose labels are missing here ----------------
    dict(name="odir5k_raw", prefix="ODIR/ODIR-5K", role="unlabeled", include=False, label=None, id="odir",
         label_map={}, notes="ODIR-5K images; annotation .xlsx/.csv not present in this folder."),
    dict(name="odir_preprocessed", prefix="ODIR/preprocessed_images", role="unlabeled", include=False,
         label=None, id="odir", label_map={}, notes="Kaggle ODIR preprocessed images; full_df.csv not present."),
    dict(name="rfmid", prefix="RFMID/Training_Set", role="unlabeled", include=False, label=None, id=None,
         label_map={}, notes="RFMiD; RFMiD_Training_Labels.csv not present."),
    dict(name="rfmid_test", prefix="RFMID/Test_Set", role="unlabeled", include=False, label=None, id=None,
         label_map={}, notes="RFMiD; labels CSV not present."),
    dict(name="rfmid_eval", prefix="RFMID/Evaluation_Set", role="unlabeled", include=False, label=None, id=None,
         label_map={}, notes="RFMiD; labels CSV not present."),
    dict(name="refuge_val_test", prefix="processed_glaucoma/val", role="unlabeled", include=False, label=None,
         id=None, label_map={}, notes="REFUGE validation; labels file not present."),
    dict(name="refuge_test", prefix="processed_glaucoma/test", role="unlabeled", include=False, label=None,
         id=None, label_map={}, notes="REFUGE test; labels file not present."),
    dict(name="unknown_train", prefix="train", role="unlabeled", include=False, label=None, id=None,
         label_map={}, notes="1,402 files (g#_#_.jpg, #_.jpg) of unknown origin and labels."),
    dict(name="unknown_test", prefix="test", role="unlabeled", include=False, label=None, id=None,
         label_map={}, notes="19 numeric files of unknown origin and labels."),
    # ---------------- out of scope for this task ----------------
    dict(name="rim_one_dl", prefix="RIM-ONE_DL_images", role="not_disease_labeled", include=False, label=None,
         id=None, label_map={}, notes="RIM-ONE DL optic-disc crops (not full fundus); only 'normal' half present; 1 source file failed conversion."),
    dict(name="csc", prefix="csc", role="not_disease_labeled", include=False, label=None, id=None, label_map={},
         notes="Central serous chorioretinopathy images — not a target class."),
    dict(name="ridb", prefix="RIDB", role="not_disease_labeled", include=False, label=None, id=None, label_map={},
         notes="Retinal identification database (biometrics), no disease labels."),
    dict(name="retina_blood_vessels", prefix="Retina Blood Vessels", role="not_disease_labeled", include=False,
         label=None, id=None, label_map={}, notes="Vessel-segmentation set, no disease labels."),
    dict(name="p3kyx6j42f", prefix="p3kyx6j42f-1", role="not_disease_labeled", include=False, label=None, id=None,
         label_map={}, notes="Mendeley dataset of unknown content/labels."),
    dict(name="rfmid_readme_images", prefix="RFMID/rm_images", role="non_fundus", include=False, label=None,
         id=None, label_map={}, notes="README figures."),
    dict(name="perg", prefix="a-comprehensive-dataset-of-pattern-electroretinograms", role="non_fundus",
         include=False, label=None, id=None, label_map={}, notes="Electroretinogram figure."),
    dict(name="rop_metabolomics", prefix="ROP (retinopathy of prematurity)", role="non_fundus", include=False,
         label=None, id=None, label_map={}, notes="Supplementary figures of a metabolomics paper."),
]

# Behavioural switches for documented assumptions
APTOS_NO_DR_AS_NORMAL = True
REFUGE_NON_GLAUCOMA_AS_NORMAL = True

# --------------------------------------------------------------------------
# Identity parsing helpers (patient / eye / augmented-copy detection)
# --------------------------------------------------------------------------
KAGGLE13_EYEPACS_CLASSES = {"Severe DR", "Proliferate DR"}
_KAGGLE_AUG = re.compile(r"^(?P<cls>[A-Za-z ]+?)(?P<pid>\d+)_(?P<eye>left|right)_0_(?P<aug>\d+)\.\w+$")
_NUM_EYE = re.compile(r"^(?P<pid>\d+)_(?P<eye>left|right)\.\w+$")
_APTOS = re.compile(r"^(?P<iid>[0-9a-f]{12})_png\.rf\.[0-9a-f]+\.\w+$")


def parse_identity(id_kind: str | None, filename: str) -> dict:
    """Return patient_id, eye_id, is_augmented_copy for one file name.

    Numeric '<id>_<left|right>' names from the Kaggle-13 set and ODIR share one
    namespace ('num:<id>'). Some of those ids are ODIR patients and some come from
    other sources (e.g. EyePACS); sharing the namespace can only merge groups,
    which is the safe direction for leakage.
    """
    out = {"patient_id": "", "eye_id": "", "is_augmented_copy": False}
    if id_kind in ("kaggle13", "odir"):
        # Kaggle-13 augmented names carry ODIR patient ids (verified against the ODIR
        # labels in the inspection report), so they share the 'odir:' namespace.
        m = _KAGGLE_AUG.match(filename)
        if m:
            # Severe / Proliferate DR copies carry EyePACS ids (up to 44,249); the AMD,
            # glaucoma, HR, cataract and myopia copies carry ODIR ids (all <= 4,784).
            ns = "k13" if m["cls"].strip() in KAGGLE13_EYEPACS_CLASSES else "odir"
            out.update(patient_id=f"{ns}:{m['pid']}", eye_id=f"{ns}:{m['pid']}_{m['eye']}",
                       is_augmented_copy=True)
            return out
        m = _NUM_EYE.match(filename)
        if m:
            ns = "odir" if id_kind == "odir" else "k13"  # bare Kaggle-13 names: origin unknown
            out.update(patient_id=f"{ns}:{m['pid']}", eye_id=f"{ns}:{m['pid']}_{m['eye']}")
            return out
    if id_kind == "aptos":
        m = _APTOS.match(filename)
        if m:  # APTOS ids identify an image, not a patient
            out.update(eye_id=f"aptos:{m['iid']}")
    return out


def match_source(rel_path: str) -> dict | None:
    """Longest-prefix match of a relative posix path against SOURCES."""
    best = None
    for s in SOURCES:
        p = s["prefix"].rstrip("/")
        if rel_path == p or rel_path.startswith(p + "/") or (
                rel_path.startswith(p) and "/" not in p and rel_path.split("/")[0].startswith(p)):
            if best is None or len(p) > len(best["prefix"]):
                best = s
    return best


def raw_label_for(source: dict, rel_path: str) -> str | None:
    spec = source.get("label")
    if not spec:
        return None
    parts = rel_path.split("/")
    if spec[0] == "parent":
        return parts[-2] if len(parts) >= 2 else None
    if spec[0] == "regex":
        m = re.match(spec[1], parts[-1])
        return m["lab"] if m else None
    if spec[0] == "const":
        return spec[1]
    if spec[0] == "table":
        return label_tables().get(spec[1], {}).get(parts[-1])
    return None


def map_label(source: dict, raw: str | None, filename: str) -> str | None:
    if raw is None:
        return None
    if callable(source["label_map"]):
        return source["label_map"](raw)
    if source["name"] == "rfmid_hypertensive_folder" and "--" in filename:
        return NON_FUNDUS  # artery / vein / vessel masks
    lab = source["label_map"].get(raw)
    if lab == OUT_OF_SCOPE and OTHER_CLASS_ENABLED and source["name"] in ("kaggle_fundus13", "amdnet23"):
        return OTHER  # cataract, pathological myopia
    if lab == "normal" and source["name"] == "aptos_binary_dr" and not APTOS_NO_DR_AS_NORMAL:
        return OUT_OF_SCOPE
    if lab == "normal" and source["name"] == "refuge_train" and not REFUGE_NON_GLAUCOMA_AS_NORMAL:
        return OUT_OF_SCOPE
    return lab


# ==========================================================================
# Label files (originals profile) and profile switching
# ==========================================================================
DATA_ROOT: Path | None = None
_TABLES: dict | None = None

ODIR_KEYWORD_TO_CLASS = {
    "mild nonproliferative retinopathy": DR, "moderate non proliferative retinopathy": DR,
    "severe nonproliferative retinopathy": DR, "proliferative diabetic retinopathy": DR,
    "severe proliferative diabetic retinopathy": DR, "diabetic retinopathy": DR,
    "dry age-related macular degeneration": "amd", "wet age-related macular degeneration": "amd",
    "age-related macular degeneration": "amd",
    "glaucoma": "glaucoma",
    "hypertensive retinopathy": HR,
}
# image-quality remarks, not findings
ODIR_QUALITY_KEYWORDS = {"lens dust", "low image quality", "image offset",
                         "optic disk photographically invisible"}
ODIR_NON_FUNDUS_KEYWORDS = {"no fundus image", "anterior segment image"}
_TARGET_WORDS = ("glaucoma", "diabetic", "retinopathy", "macular degeneration", "hypertensive")


def odir_keywords_to_label(raw: str) -> str:
    """Per-eye ODIR diagnostic keywords -> one target class, or a documented sentinel.
    Rules: exactly one target disease -> that class (other, non-target findings allowed);
    two or more -> MULTI_TARGET; any 'suspected/suspicious <target disease>' -> UNCERTAIN;
    'normal fundus' with only quality remarks -> normal; anything else -> OUT_OF_SCOPE."""
    kws = [k.strip().lower() for k in re.split(r"[,，]", str(raw)) if k.strip()]
    if any(k in ODIR_NON_FUNDUS_KEYWORDS for k in kws):
        return NON_FUNDUS
    targets, uncertain, other, normal = set(), False, False, False
    for k in kws:
        if k in ODIR_QUALITY_KEYWORDS:
            continue
        if k.startswith(("suspected", "suspicious")):
            if any(w in k for w in _TARGET_WORDS):
                uncertain = True
            else:
                other = True
            continue
        if k == "normal fundus":
            normal = True
            continue
        t = ODIR_KEYWORD_TO_CLASS.get(k)
        if t:
            targets.add(t)
        else:
            other = True
    if len(targets) > 1:
        return MULTI_TARGET
    if uncertain:
        return UNCERTAIN
    if len(targets) == 1:
        return targets.pop()
    if normal and not other:
        return "normal"
    return OUT_OF_SCOPE


def rfmid_to_label(raw: str) -> str:
    """raw = 'NORMAL' (Disease_Risk 0) or '+'-joined positive RFMiD columns.
    RFMiD 'HR' = haemorrhagic retinopathy (NOT hypertensive); 'ODC' = optic-disc
    cupping (glaucoma suspect, not a confirmed diagnosis)."""
    if raw == "NORMAL":
        return "normal"
    pos = set(raw.split("+"))
    targets = ({DR} if "DR" in pos else set()) | ({"amd"} if "ARMD" in pos else set())
    if len(targets) > 1:
        return MULTI_TARGET
    if "ODC" in pos:
        return UNCERTAIN
    if targets:
        return targets.pop()
    return OUT_OF_SCOPE


# --------------------------------------------------------------------------
# 6th class "other_disease" (profile "originals6")
# --------------------------------------------------------------------------
OTHER = "other_disease"
OTHER_CLASS_ENABLED = False
# Findings that are early/related signs of a TARGET disease: never used as "other"
# (they would teach the model that e.g. drusen are not AMD). Such eyes are excluded.
ODIR_AMBIGUOUS_FOR_OTHER = {
    "drusen", "maculopathy", "laser spot", "post laser photocoagulation", "post retinal laser surgery",
    "fundus laser photocoagulation spots", "intraretinal hemorrhage", "intraretinal microvascular abnormality",
    "optic disc edema", "arteriosclerosis", "vessel tortuosity", "peripapillary atrophy", "white vessel",
    "macular pigmentation disorder", "depigmentation of the retinal pigment epithelium",
    "retinal pigment epithelium atrophy", "pigment epithelium proliferation", "abnormal pigment",
    "atrophic change", "atrophy", "optic nerve atrophy", "retinal pigmentation",
    "retinal pigment epithelial hypertrophy", "pigmentation disorder",
}
# RFMiD: DN drusen, LS laser scars, TV tortuous vessels, ODE disc oedema, CWS cotton-wool spots,
# HR haemorrhagic retinopathy, MCA macroaneurysm, RPEC RPE changes, ODP disc pallor, EDN exudation,
# CME cystoid macular oedema, PLQ plaque, HPED haemorrhagic PED
RFMID_AMBIGUOUS_FOR_OTHER = {"DN", "LS", "TV", "ODE", "CWS", "HR", "MCA", "RPEC", "ODP", "EDN", "CME", "PLQ", "HPED"}
RFMID_BENIGN_ONLY = {"TSLN"}   # tessellated fundus alone is a normal variant, not a disease


def odir_keywords_to_label6(raw: str) -> str:
    base = odir_keywords_to_label(raw)
    if base != OUT_OF_SCOPE:
        return base
    kws = [k.strip().lower() for k in re.split(r"[,，]", str(raw)) if k.strip()]
    findings = [k for k in kws if k not in ODIR_QUALITY_KEYWORDS and k != "normal fundus"]
    if not findings:
        return OUT_OF_SCOPE                      # only image-quality remarks
    if any(k in ODIR_AMBIGUOUS_FOR_OTHER for k in findings):
        return UNCERTAIN
    return OTHER


def rfmid_to_label6(raw: str) -> str:
    base = rfmid_to_label(raw)
    if base != OUT_OF_SCOPE:
        return base
    if raw == "RISK_ONLY":
        return OUT_OF_SCOPE
    pos = set(raw.split("+"))
    if pos & RFMID_AMBIGUOUS_FOR_OTHER or pos <= RFMID_BENIGN_ONLY:
        return UNCERTAIN
    return OTHER


def set_data_root(root) -> None:
    global DATA_ROOT, _TABLES
    DATA_ROOT = Path(root)
    _TABLES = None


def label_tables() -> dict:
    """{table_name: {file_name: raw_label}} loaded from the label files under DATA_ROOT."""
    global _TABLES
    if _TABLES is not None:
        return _TABLES
    _TABLES = {}
    if DATA_ROOT is None:
        return _TABLES
    import pandas as pd
    x = DATA_ROOT / "ODIR/ODIR-5K/ODIR-5K/data.xlsx"
    if x.exists():
        df = pd.read_excel(x)
        t = {}
        for _, r in df.iterrows():
            t[str(r["Left-Fundus"]).strip()] = str(r["Left-Diagnostic Keywords"])
            t[str(r["Right-Fundus"]).strip()] = str(r["Right-Diagnostic Keywords"])
        _TABLES["odir_train"] = t
    for name, rel in (("rfmid_train", "RFMID/Training_Set/Training_Set/RFMiD_Training_Labels.csv"),
                      ("rfmid_val", "RFMID/Evaluation_Set/Evaluation_Set/RFMiD_Validation_Labels.csv"),
                      ("rfmid_test", "RFMID/Test_Set/Test_Set/RFMiD_Testing_Labels.csv")):
        p = DATA_ROOT / rel
        if not p.exists():
            continue
        df = pd.read_csv(p)
        cols = [c for c in df.columns if c not in ("ID", "Disease_Risk")]
        t = {}
        for _, r in df.iterrows():
            if int(r["Disease_Risk"]) == 0:
                raw = "NORMAL"
            else:
                raw = "+".join(c for c in cols if int(r[c]) == 1) or "RISK_ONLY"
            t[f"{int(r['ID'])}.png"] = raw
        _TABLES[name] = t
    return _TABLES


def _originals_sources() -> list[dict]:
    by = {s["name"]: dict(s) for s in COPY_SOURCES}
    by["odir_processed"].update(
        role="derived_copy", include=False,
        notes="224x224 A/H/N re-sort of ODIR made by an earlier script; superseded by the "
              "original ODIR images + data.xlsx labels.")
    by["odir_preprocessed"].update(
        role="derived_copy", notes="Kaggle 512x512 re-crop of the same ODIR images (full_df.csv); "
                                   "the original-resolution images are used instead.")
    by["amd_processed"].update(notes="129 '<n>_A.png' of unknown origin (likely an earlier ODIR AMD extraction).")
    del by["odir5k_raw"]
    new = [
        dict(name="odir5k_train", prefix="ODIR/ODIR-5K/ODIR-5K/Training Images", role="primary",
             include=True, label=("table", "odir_train"), id="odir", label_map=odir_keywords_to_label,
             notes="ODIR-5K original images, per-eye labels from data.xlsx diagnostic keywords "
                   "(see config.odir_keywords_to_label). Real patient ids."),
        dict(name="odir5k_test", prefix="ODIR/ODIR-5K/ODIR-5K/Testing Images", role="unlabeled",
             include=False, label=None, id="odir", label_map={},
             notes="ODIR-5K off-site test images; labels were never released."),
    ]
    for key, table, setname in (("rfmid", "rfmid_train", "training"), ("rfmid_eval", "rfmid_val", "validation"),
                                ("rfmid_test", "rfmid_test", "test")):
        by[key].update(role="primary", include=True, label=("table", table), label_map=rfmid_to_label,
                       notes=f"RFMiD {setname} set, labels from the official CSV (DR, ARMD, normal = "
                             f"Disease_Risk 0; ODC = glaucoma suspect -> excluded; no hypertensive label exists).")
    order = [s["name"] for s in COPY_SOURCES]
    out = []
    for n in order:
        if n == "odir5k_raw":
            out.extend(new)
        elif n in by:
            out.append(by[n])
    return out


COPY_SOURCES = SOURCES
PREPROCESS_MODE = "crop_pad"


BASE_CLASSES = list(TARGET_CLASSES)


def _six_class_sources() -> list[dict]:
    out = []
    for s in _originals_sources():
        s = dict(s)
        if s["name"] == "odir5k_train":
            s["label_map"] = odir_keywords_to_label6
            s["notes"] += " 6-class profile: eyes with only non-target findings -> other_disease."
        elif s["name"] in ("rfmid", "rfmid_eval", "rfmid_test"):
            s["label_map"] = rfmid_to_label6
            s["notes"] += " 6-class profile: other diseases -> other_disease."
        elif s["name"] in ("kaggle_fundus13", "amdnet23"):
            s["notes"] += " 6-class profile: cataract / pathological myopia -> other_disease."
        out.append(s)
    return out


def set_profile(name: str) -> None:
    """Switch every profile-dependent setting (sources, classes, output folders, preprocessing)."""
    global PROFILE, SOURCES, REPORTS_DIR, MANIFEST_PATH, PREPROCESS_MODE
    global TARGET_CLASSES, CLASS_TO_IDX, OTHER_CLASS_ENABLED
    TARGET_CLASSES = list(BASE_CLASSES)
    OTHER_CLASS_ENABLED = False
    if name == "originals6":
        TARGET_CLASSES = BASE_CLASSES + [OTHER]
        OTHER_CLASS_ENABLED = True
        SOURCES = _six_class_sources()
        REPORTS_DIR = TRAINING_DIR / "reports_originals6"
        MANIFEST_PATH = TRAINING_DIR / "splits_originals6" / "manifest.csv"
        PREPROCESS_MODE = "crop_pad"
        CLASS_TO_IDX = {c: i for i, c in enumerate(TARGET_CLASSES)}
        PROFILE = name
        return
    CLASS_TO_IDX = {c: i for i, c in enumerate(TARGET_CLASSES)}
    if name == "copy":
        SOURCES = COPY_SOURCES
        REPORTS_DIR = TRAINING_DIR / "reports"
        MANIFEST_PATH = TRAINING_DIR / "splits" / "manifest.csv"
        PREPROCESS_MODE = "resize"        # images are already 300x300
    elif name == "originals":
        SOURCES = _originals_sources()
        REPORTS_DIR = TRAINING_DIR / "reports_originals"
        MANIFEST_PATH = TRAINING_DIR / "splits_originals" / "manifest.csv"
        PREPROCESS_MODE = "crop_pad"      # crop black border -> pad to square -> resize
    else:
        raise ValueError(f"unknown profile {name!r}")
    PROFILE = name


set_profile(PROFILE)
