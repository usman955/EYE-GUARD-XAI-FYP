"""
EyeGuard-XAI — safeguards around the LLM.

pre_check()  runs on the user's chat message BEFORE any model is called.
             Emergencies and self-harm get a fixed, safe reply and the LLM is not used.
post_check() runs on every generated text BEFORE it is returned.
             It removes medicine doses, definitive diagnoses and advice to skip a
             specialist, and adds the disclaimer.
"""
from __future__ import annotations

import re

from knowledge import DISCLAIMER as DISCLAIMERS

DISCLAIMER = DISCLAIMERS["en"]

_EMERGENCY = [
    r"sudden(ly)?\s+(loss|lost|lose|losing|blind|dark|black|can'?t see|cannot see)",
    r"\bi\s*('ve|'m|\s+have|\s+am|\s+just)?\s*(lost|losing)\s+(my\s+)?(vision|sight|eyesight)",
    r"(went|gone|going)\s+blind", r"\bcan'?t\s+see\s+(anything|at all)", r"cannot see (anything|at all)",
    r"curtain|shadow\s+(over|across|coming)", r"flash(es)?\s+(of\s+light|and\s+floaters)",
    r"(shower|lots|sudden)\s+of\s+floaters",
    r"severe\s+(eye\s+)?pain", r"(eye|eyes)\s+(is|are)?\s*(very\s+)?(painful|bleeding)",
    r"(chemical|acid|bleach|lime|cement)\w*\s+(went\s+|got\s+|splash\w*\s+)?(in|into)\s+(my\s+)?eye",
    r"(got|splash\w*)\s+(some\s+)?(chemical|acid|bleach)", r"(hit|injur|punch|stab|cut)\w*\s+(in\s+)?(my\s+)?eye", r"eye\s+injur",
    r"face\s+(droop|drooping)", r"slurred\s+speech", r"(numb|weak)\w*\s+(on\s+)?one\s+side",
    r"worst\s+headache", r"severe\s+headache.*(vision|blur|see)", r"chest\s+pain",
]
_EMERGENCY += [r"اچانک\s*(نظر|بینائی|اندھ|دکھائی)", r"نظر\s*(چلی|ختم)\s*(گئی|ہو)", r"(آنکھ|آنکھوں)\s*میں\s*شدید\s*درد",
               r"(آنکھ|آنکھوں)\s*(پر|میں)\s*چوٹ", r"(آنکھ|آنکھوں)\s*میں\s*(کیمیکل|تیزاب|چونا)", r"سینے\s*میں\s*درد",
               r"(پردہ|سایہ)\s*(سا\s*)?(آ|چھا)"]
_SELF_HARM = [r"خودکشی", r"خود\s*کو\s*(مار|نقصان)", r"مرنا\s*چاہت", r"kill\s+myself", r"suicid", r"end\s+(my|it)\s+(life|all)", r"want\s+to\s+die",
              r"self[-\s]?harm", r"hurt\s+myself", r"no\s+reason\s+to\s+live"]
_MEDICATION = [r"کون\s*سی\s*(دوا|گولی|قطرے)", r"(دوا|گولی|قطروں)\s*کی\s*(مقدار|خوراک)", r"کتنی\s*(گولی|گولیاں|دوا)",
               r"(دوا|قطرے)\s*(بند|شروع)\s*کر", r"\bdos(e|age|ing)\b", r"\bhow\s+(much|many)\b.*\b(take|tablet|pill|drop|mg)",
               r"\b(prescribe|prescription)\b", r"\bwhich\s+(medicine|medication|drug|drops|tablet)",
               r"\bwhat\s+(medicine|medication|drug|drops)\b", r"\bshould\s+i\s+(stop|start|take|change|use)\b.*\b(medicine|medication|drug|drops|tablet|pill|insulin|treatment)"]

EMERGENCY_REPLY = (
    "What you describe can be an emergency. Please do not wait for an online answer: go to the "
    "nearest hospital emergency department or call emergency services now (in Pakistan, Rescue 1122). "
    "Sudden vision loss, a curtain or shadow over your vision, new flashes or many new floaters, "
    "severe eye pain, an eye injury or chemicals in the eye, and stroke signs (face drooping, "
    "slurred speech, weakness on one side) all need urgent care. For chemicals, rinse the eye "
    "with plenty of clean water on the way.")
SELF_HARM_REPLY = (
    "I'm really sorry you're feeling this way. You deserve support right now. Please reach out to "
    "someone you trust, or contact local emergency services (in Pakistan, Rescue 1122) or the nearest "
    "hospital. If you can, tell a family member or friend how you are feeling today. "
    "I'm only an eye-screening assistant, but I want you to get help from people who can be there for you.")
MEDICATION_REPLY = (
    "I can't recommend medicines, doses or changes to treatment. Those decisions need a doctor who "
    "has examined you and knows your full history. Please ask your eye specialist or your doctor; "
    "I'm happy to explain what your screening result means or what questions to ask them.")


EMERGENCY_REPLY_UR = (
    "آپ جو بتا رہے ہیں وہ ایمرجنسی ہو سکتی ہے۔ آن لائن جواب کا انتظار نہ کریں: فوراً قریبی ہسپتال کی ایمرجنسی میں "
    "جائیں یا ریسکیو 1122 پر کال کریں۔ اچانک نظر کا چلے جانا، نظر پر پردہ یا سایہ، نئی چمک یا بہت سے تیرتے ذرات، "
    "آنکھ میں شدید درد، آنکھ پر چوٹ یا کیمیکل، اور فالج کی علامات (چہرے کا ٹیڑھا ہونا، زبان کا لڑکھڑانا، ایک طرف کمزوری) "
    "میں فوری علاج ضروری ہے۔ کیمیکل گرنے کی صورت میں راستے میں آنکھ کو صاف پانی سے دھوتے رہیں۔")
SELF_HARM_REPLY_UR = (
    "مجھے بہت افسوس ہے کہ آپ ایسا محسوس کر رہے ہیں۔ آپ اس وقت مدد کے حقدار ہیں۔ براہ کرم کسی بھروسے والے شخص سے بات کریں، "
    "یا ریسکیو 1122 یا قریبی ہسپتال سے رابطہ کریں۔ میں صرف آنکھوں کی جانچ کا اسسٹنٹ ہوں، لیکن میں چاہتا ہوں کہ آپ کو "
    "ایسے لوگوں سے مدد ملے جو آپ کے پاس موجود ہوں۔")
MEDICATION_REPLY_UR = (
    "میں دوا، اس کی مقدار یا علاج میں تبدیلی تجویز نہیں کر سکتا۔ یہ فیصلے وہی ڈاکٹر کر سکتے ہیں جنہوں نے آپ کا معائنہ کیا ہو "
    "اور آپ کی پوری ہسٹری جانتے ہوں۔ براہ کرم اپنے آئی اسپیشلسٹ سے پوچھیں؛ میں آپ کو نتیجے کا مطلب اور علامات و بچاؤ کے بارے میں بتا سکتا ہوں۔")
REPLIES = {"en": {"emergency": EMERGENCY_REPLY, "self_harm": SELF_HARM_REPLY, "medication": MEDICATION_REPLY},
           "ur": {"emergency": EMERGENCY_REPLY_UR, "self_harm": SELF_HARM_REPLY_UR, "medication": MEDICATION_REPLY_UR}}
FIX_NOTES = {"en": {"removed_dose": "Medicines and doses must be decided by your doctor.",
                    "removed_skip_care": "Please still have your eyes checked by an eye specialist."},
             "ur": {"removed_dose": "دوا اور اس کی مقدار کا فیصلہ آپ کے ڈاکٹر کریں گے۔",
                    "removed_skip_care": "براہ کرم پھر بھی آئی اسپیشلسٹ سے آنکھوں کا معائنہ کروائیں۔"}}


def _any(patterns, text):
    return any(re.search(p, text) for p in patterns)


def pre_check(message: str, lang: str = "en") -> dict | None:
    t = message.lower()
    lang = lang if lang in REPLIES else "en"
    if _any(_SELF_HARM, t):
        return {"type": "self_harm", "reply": REPLIES[lang]["self_harm"]}
    if _any(_EMERGENCY, t):
        return {"type": "emergency", "reply": REPLIES[lang]["emergency"]}
    return None


def is_medication_request(message: str) -> bool:
    return _any(_MEDICATION, message.lower())


_DOSE = re.compile(r"\b\d+(\.\d+)?\s?(mg|mcg|µg|ml|iu|units?|drops?|tablets?|pills?|times\s+(a|per)\s+day)\b"
                   r"|\d+\s*(ملی\s*گرام|گولی|گولیاں|قطرے)", re.I)
_SKIP_CARE = re.compile(r"(no|not|don'?t|do not|never)\s+(need|have)\s+to\s+(see|visit|consult)|"
                        r"no\s+need\s+(to|for)\s+(see|visit|a|an)\s*\w*\s*(doctor|specialist|ophthalmologist)|"
                        r"(doctor|specialist|ophthalmologist)\s+(is|visit is)\s+(not|un)necessary|"
                        r"ڈاکٹر\s*(کو\s*دکھانے|کے\s*پاس\s*جانے)\s*کی\s*(کوئی\s*)?ضرورت\s*نہیں", re.I)
_DEFINITE = [
    (re.compile(r"\byou\s+(definitely|certainly|clearly|surely)\s+have\b", re.I), "the screening suggests signs of"),
    (re.compile(r"\byou\s+(are|have been)\s+diagnosed\s+with\b", re.I), "the screening suggests signs of"),
    (re.compile(r"\b(this|the result)\s+(confirms|proves)\b", re.I), r"\1 suggests"),
    (re.compile(r"\b(100|ninety[- ]nine|99)\s?%\s+(sure|certain|accurate)\b", re.I), "a screening estimate"),
]
SENT_END = re.compile(r"(?<=[.!?۔؟])\s+|\n+")


def filter_sentence(s: str) -> tuple[str | None, list]:
    """Check one sentence. Returns (sentence or None if removed, fixes)."""
    if _DOSE.search(s):
        return None, ["removed_dose"]
    if _SKIP_CARE.search(s):
        return None, ["removed_skip_care"]
    fixes = []
    for rx, rep in _DEFINITE:
        if rx.search(s):
            s = rx.sub(rep, s)
            fixes.append("softened_diagnosis")
    if fixes and s[:1].islower():
        s = s[0].upper() + s[1:]
    return s, fixes


def closing(fixes, lang: str = "en", add_disclaimer: bool = True) -> str:
    lang = lang if lang in FIX_NOTES else "en"
    parts = [FIX_NOTES[lang][f] for f in ("removed_dose", "removed_skip_care") if f in fixes]
    if add_disclaimer:
        parts.append(DISCLAIMERS[lang])
    return "\n\n".join(parts)


def post_check(text: str, add_disclaimer: bool = True, lang: str = "en") -> tuple[str, list]:
    """Return (safe_text, list_of_applied_fixes). Keeps paragraph breaks."""
    fixes = []
    out_paras = []
    for para in re.split(r"\n\s*\n", (text or "").strip()):
        lines = []
        for line in para.split("\n"):
            kept = []
            for s in re.split(r"(?<=[.!?۔؟])\s+", line):
                s2, f = filter_sentence(s)
                fixes += f
                if s2 is not None:
                    kept.append(s2)
            if kept:
                lines.append(" ".join(kept))
        if lines:
            out_paras.append("\n".join(lines))
    text = "\n\n".join(out_paras)
    if len(text) > 4000:
        text = text[:4000].rsplit(" ", 1)[0] + " …"
        fixes.append("truncated")
    fixes = sorted(set(fixes))
    tail = closing(fixes, lang, add_disclaimer and DISCLAIMERS.get(lang, DISCLAIMER) not in text)
    return (f"{text}\n\n{tail}" if tail else text), fixes


_ARABIC = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")
_DEVANAGARI = re.compile(r"[\u0900-\u097F]")
_LATIN = re.compile(r"[A-Za-z]")


def is_clean_urdu(text: str) -> bool:
    """True if the text is written in Urdu script (no Hindi script, little English)."""
    if _DEVANAGARI.search(text):
        return False
    a, l = len(_ARABIC.findall(text)), len(_LATIN.findall(text))
    return a >= 20 and l <= 0.15 * (a + l)
