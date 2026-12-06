"""
EyeGuard-XAI — plain-language explanation of a prediction.

It combines three things the system can actually measure:
  1. the class probabilities (how strongly each disease was scored),
  2. WHERE the Grad-CAM attention lies, relative to automatically located
     landmarks: optic disc, macula and the rest of the retina,
  3. a fixed medical knowledge base: which signs define each disease and in
     which region they usually appear.

Important: the model does not detect individual lesions. The text therefore says
where the model looked and which signs are typical there; it never claims that
a specific lesion was found.
"""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

KNOWLEDGE = {
    "diabetic_retinopathy": {
        "name": "Diabetic retinopathy",
        "signs": "microaneurysms, dot/blot haemorrhages, hard exudates and cotton-wool spots",
        "regions": ("macula", "rest of the retina"),
        "where": "spread across the central retina and around the macula",
    },
    "amd": {
        "name": "Age-related macular degeneration",
        "signs": "drusen, pigment changes, atrophy or new vessels at the macula",
        "regions": ("macula",),
        "where": "at the macula (centre of vision)",
    },
    "glaucoma": {
        "name": "Glaucoma",
        "signs": "an enlarged optic cup (high cup-to-disc ratio) and a thinned neuroretinal rim",
        "regions": ("optic disc",),
        "where": "at the optic disc",
    },
    "hypertensive_retinopathy": {
        "name": "Hypertensive retinopathy",
        "signs": "narrowed arteries, arteriovenous nicking, flame haemorrhages, cotton-wool spots and, in severe cases, optic-disc swelling",
        "regions": ("optic disc", "rest of the retina"),
        "where": "along the major blood vessels and around the optic disc",
    },
    "normal": {
        "name": "Normal",
        "signs": "a healthy optic disc, a clear macula and normal vessels without lesions",
        "regions": ("macula", "optic disc", "rest of the retina"),
        "where": "across the whole retina",
    },
    "other_disease": {
        "name": "Other eye condition",
        "signs": "findings that belong to none of the four target diseases, such as cataract haze, pathological myopia, retinal vein occlusion or epiretinal membrane",
        "regions": ("macula", "optic disc", "rest of the retina"),
        "where": "anywhere on the retina",
    },
}


def find_landmarks(img: Image.Image) -> dict:
    """Locate the fundus, optic disc (brightest blob) and macula (darkest area about
    2.5 disc diameters from the disc, towards the image centre). Heuristic, 300x300 input."""
    a = np.asarray(img.convert("RGB"), dtype=np.float32)
    h, w = a.shape[:2]
    lum = a.mean(2)
    mask = lum > 15
    ys, xs = np.nonzero(mask)
    if len(xs) < 100:
        return {"ok": False}
    cy, cx = float(ys.mean()), float(xs.mean())
    R = float(np.sqrt(mask.sum() / np.pi))              # fundus radius in px
    yy, xx = np.mgrid[0:h, 0:w]
    inner = ((yy - cy) ** 2 + (xx - cx) ** 2) < (0.92 * R) ** 2   # ignore the bright rim
    blur = np.asarray(Image.fromarray(lum.astype(np.uint8)).filter(ImageFilter.GaussianBlur(R / 12)), dtype=np.float32)
    b = np.where(inner, blur, -1)
    dy, dx = (int(v) for v in np.unravel_index(int(b.argmax()), b.shape))
    disc_r = 0.15 * R
    # macula: ~2.5 disc diameters from the disc, on the line from the disc towards the
    # fundus centre (temporal side). Search the darkest spot in a narrow corridor there;
    # fall back to the expected position when no clear dark spot exists.
    vx, vy = cx - dx, cy - dy
    n = float(np.hypot(vx, vy))
    if n < 0.1 * R:                       # disc near the centre: direction unknown, assume horizontal
        vx, vy, n = (1.0 if dx < cx else -1.0), 0.0, 1.0
    ux, uy = vx / n, vy / n
    t = (xx - dx) * ux + (yy - dy) * uy               # distance along the disc->centre line
    p = np.abs(-(xx - dx) * uy + (yy - dy) * ux)      # distance from that line
    central = ((yy - cy) ** 2 + (xx - cx) ** 2) < (0.70 * R) ** 2
    cand = (t > 0.30 * R) & (t < 0.65 * R) & (p < 0.18 * R) & central
    blur2 = np.asarray(Image.fromarray(lum.astype(np.uint8)).filter(ImageFilter.GaussianBlur(R / 10)), dtype=np.float32)
    ex, ey = dx + ux * 0.45 * R, dy + uy * 0.45 * R    # expected position
    mx, my = int(ex), int(ey)
    if cand.sum() >= 20:
        m = np.where(cand, blur2, 1e9)
        y0, x0 = (int(v) for v in np.unravel_index(int(m.argmin()), m.shape))
        if blur2[y0, x0] < np.median(blur2[cand]) - 3:   # a genuinely darker spot
            mx, my = x0, y0
    return {"ok": True, "fundus": (cx, cy, R), "disc": (dx, dy, disc_r), "macula": (mx, my, 0.30 * R), "mask": mask}


def region_shares(cam: np.ndarray, lm: dict) -> dict:
    """Share of Grad-CAM mass (on the retina) falling in each region, and how concentrated
    it is there (share / area share; 1.0 = no preference)."""
    if not lm.get("ok") or cam.sum() < 1e-6:
        return {}
    h, w = cam.shape
    yy, xx = np.mgrid[0:h, 0:w]
    mask = lm["mask"]
    def disk(c):
        x, y, r = c
        return ((xx - x) ** 2 + (yy - y) ** 2) < r ** 2
    disc = disk(lm["disc"]) & mask
    mac = disk(lm["macula"]) & mask & ~disc
    rest = mask & ~disc & ~mac
    total = cam[mask].sum() + 1e-8
    out = {}
    for name, reg in (("optic disc", disc), ("macula", mac), ("rest of the retina", rest)):
        share = float(cam[reg].sum() / total)
        area = float(reg.sum() / max(mask.sum(), 1))
        out[name] = {"share": share, "area": area, "concentration": share / max(area, 1e-6)}
    return out


def main_region(shares: dict) -> str | None:
    if not shares:
        return None
    # the region where attention is most concentrated relative to its size;
    # None when attention is spread fairly evenly (no region above 1.5x its area share)
    best = max(shares, key=lambda k: shares[k]["concentration"])
    return best if shares[best]["concentration"] >= 1.5 else None


def _pct(p: float) -> str:
    return f"{100 * p:.1f}%"


def build_explanation(probs: dict, top: str, cam_top: np.ndarray | None, second: str | None,
                      cam_second: np.ndarray | None, img: Image.Image, uncertain: bool) -> dict:
    lm = find_landmarks(img)
    sh_top = region_shares(cam_top, lm) if cam_top is not None else {}
    reg_top = main_region(sh_top)
    kb = KNOWLEDGE.get(top, {"name": top, "signs": "", "regions": (), "where": ""})

    why = [f"The model gave {kb['name']} the highest score ({_pct(probs[top])})."]
    if reg_top:
        s = sh_top[reg_top]
        why.append(f"Its attention was most concentrated on the {reg_top} "
                   f"({_pct(s['share'])} of the attention on {_pct(s['area'])} of the retina).")
        if top == "normal":
            why.append(f"No disease pattern outweighed the healthy appearance; a normal fundus shows {kb['signs']}.")
        elif reg_top in kb["regions"]:
            why.append(f"That fits {kb['name'].lower()}, whose typical signs appear {kb['where']}: {kb['signs']}.")
        else:
            why.append(f"This is not where {kb['name'].lower()} is usually seen ({kb['where']}), "
                       f"so treat the result with extra caution.")
    elif sh_top:
        why.append("Its attention was spread across the retina rather than focused on one region.")
        if top != "normal":
            why.append(f"Typical signs of {kb['name'].lower()} are {kb['signs']}, usually seen {kb['where']}.")
        else:
            why.append(f"No disease pattern outweighed the healthy appearance; a normal fundus shows {kb['signs']}.")
    if uncertain:
        why.append("The confidence is below the safety threshold, so the system does not give a diagnosis "
                   "and recommends specialist review.")

    why_not = []
    for c, p in sorted(probs.items(), key=lambda kv: -kv[1]):
        if c == top:
            continue
        kc = KNOWLEDGE.get(c, {"name": c, "signs": "", "where": ""})
        if c == second and cam_second is not None and p >= 0.05:
            sh2 = region_shares(cam_second, lm)
            r2 = main_region(sh2)
            txt = (f"Second most likely ({_pct(p)}). The model saw some evidence for it"
                   + (f", mainly around the {r2}" if r2 else "")
                   + f", but much less than for {kb['name'].lower()}.")
        elif c == "normal":
            txt = f"Scored {_pct(p)}: the image was not judged to look healthy."
        else:
            txt = (f"Scored only {_pct(p)}: the model did not find a pattern resembling its typical signs "
                   f"({kc['signs']}).")
        why_not.append({"class": c, "name": kc["name"], "probability": round(p, 4), "text": txt})

    return {
        "summary": why[0] if not reg_top else f"{why[0]} {why[1]}",
        "why": why,
        "why_not": why_not,
        "regions": {k: {kk: round(vv, 3) for kk, vv in v.items()} for k, v in sh_top.items()},
        "landmarks_found": bool(lm.get("ok")),
        "_landmarks": lm,
        "note": "Explanations describe where the model looked and which signs are typical there. "
                "The model does not detect individual lesions.",
    }


def draw_landmarks(img: Image.Image, lm: dict) -> Image.Image:
    """Mark the detected optic disc and macula on an image (for the Grad-CAM view)."""
    if not lm.get("ok"):
        return img
    out = img.copy()
    d = ImageDraw.Draw(out)
    for key, col in (("disc", (255, 255, 255)), ("macula", (200, 255, 255))):
        x, y, r = lm[key]
        d.ellipse((x - r, y - r, x + r, y + r), outline=col, width=1)
    return out
