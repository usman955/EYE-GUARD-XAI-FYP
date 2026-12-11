"""
EyeGuard-XAI — curated knowledge used for the explanations and to ground the chatbot.

PATIENT[lang][class]  plain-language text for patients (English and Urdu):
                      what it is, common symptoms, prevention, next step
DOCTOR[class]         clinical reference for doctors: pathophysiology, staging, findings,
                      differential, work-up, guideline-level management, referral
MODEL_CARD            what the model can and cannot do (final test-set figures)
Content is general medical information at guideline level, not individual advice.
"""
from __future__ import annotations

from explain import KNOWLEDGE  # signs / typical regions per class

# --------------------------------------------------------------------------- patients
PATIENT = {
    "en": {
        "diabetic_retinopathy": {
            "name": "Diabetic retinopathy",
            "what": "Damage to the small blood vessels of the retina (the light-sensitive layer at the back of the eye) caused by long-term high blood sugar.",
            "symptoms": ["Often no symptoms in the early stages",
                         "Blurred or changing vision",
                         "Dark spots or floating shapes in your vision",
                         "Difficulty seeing at night or telling colours apart"],
            "prevention": ["Keep your blood sugar under control",
                           "Control blood pressure and cholesterol",
                           "Have a full eye check every year",
                           "Do not smoke, and stay active"],
            "next": "See an eye specialist (ophthalmologist) soon. They will do detailed tests and decide on any treatment or medicine.",
            "urgency": "soon",
        },
        "amd": {
            "name": "Age-related macular degeneration (AMD)",
            "what": "Weakening of the macula, the small central part of the retina that gives sharp, detailed vision.",
            "symptoms": ["Blurred central vision",
                         "Straight lines look wavy or bent",
                         "Difficulty reading or recognising faces",
                         "A dark or empty patch in the centre of your vision"],
            "prevention": ["Do not smoke",
                           "Eat green leafy vegetables, fruit and fish",
                           "Wear sunglasses in strong sunlight",
                           "Have regular eye checks after age 50"],
            "next": "See an eye specialist soon. Go urgently if straight lines suddenly look wavy or a dark patch appears in the centre of your vision.",
            "urgency": "soon",
        },
        "glaucoma": {
            "name": "Glaucoma",
            "what": "Damage to the optic nerve (the nerve that carries vision to the brain), often linked to raised pressure inside the eye.",
            "symptoms": ["Usually no symptoms at first",
                         "Slow loss of side (peripheral) vision",
                         "Later, only the centre of vision remains (tunnel vision)",
                         "Sudden severe eye pain, red eye, headache or haloes around lights is an EMERGENCY"],
            "prevention": ["Have your eye pressure checked regularly after age 40",
                           "Get checked earlier if glaucoma runs in your family",
                           "Use eye drops exactly as your doctor prescribes",
                           "Protect your eyes from injury"],
            "next": "See an eye specialist for an eye-pressure check, optic-nerve examination and a visual-field test. Lost vision cannot be restored, so early checks matter.",
            "urgency": "soon",
        },
        "hypertensive_retinopathy": {
            "name": "Hypertensive retinopathy",
            "what": "Changes in the blood vessels of the retina caused by high blood pressure.",
            "symptoms": ["Often no eye symptoms",
                         "Headaches",
                         "Blurred vision",
                         "Sudden vision changes need urgent care"],
            "prevention": ["Check your blood pressure regularly",
                           "Eat less salt and keep a healthy weight",
                           "Exercise regularly and do not smoke",
                           "Take blood-pressure medicine as your doctor tells you"],
            "next": "See an eye specialist and have your blood pressure checked by a doctor. Go to hospital immediately for a severe headache, chest pain or sudden vision change.",
            "urgency": "soon",
        },
        "other_disease": {
            "name": "Another eye condition",
            "what": "The photo shows signs that do not match the four diseases this system checks for, for example cataract, changes from high short-sightedness, a blocked retinal vein or a membrane over the retina.",
            "symptoms": ["Blurred or cloudy vision", "Glare from lights", "Objects looking bent or distorted"],
            "prevention": ["Have regular eye checks",
                           "Protect your eyes from injury and strong sunlight",
                           "Keep blood sugar and blood pressure under control"],
            "next": "See an eye specialist for a full examination to find out what the condition is.",
            "urgency": "soon",
        },
        "normal": {
            "name": "Normal",
            "what": "The photo did not show signs of the four diseases this system checks for.",
            "symptoms": ["Warning signs to watch for: sudden loss or blurring of vision",
                         "Eye pain or redness",
                         "New floaters or flashes of light"],
            "prevention": ["Have an eye check every 1-2 years (every year if you have diabetes)",
                           "Keep blood sugar and blood pressure under control",
                           "Do not smoke",
                           "Eat a balanced diet and stay active"],
            "next": "Keep up routine eye check-ups, and see an eye specialist if your vision changes.",
            "urgency": "routine",
        },
        "uncertain": {
            "name": "Uncertain result",
            "what": "The system was not confident enough to give an answer for this photo.",
            "symptoms": ["Warning signs to watch for: sudden loss or blurring of vision",
                         "Eye pain or redness",
                         "New floaters or flashes of light"],
            "prevention": ["Have regular eye checks",
                           "Keep blood sugar and blood pressure under control"],
            "next": "Have your eyes examined by an eye specialist. A clearer photo may also help.",
            "urgency": "soon",
        },
    },
    "ur": {
        "diabetic_retinopathy": {
            "name": "شوگر سے آنکھ کے پردے کی بیماری (ڈائبیٹک ریٹینوپیتھی)",
            "what": "لمبے عرصے تک خون میں شوگر زیادہ رہنے سے آنکھ کے پردے (ریٹینا) کی باریک خون کی نالیاں خراب ہو جاتی ہیں۔",
            "symptoms": ["شروع میں اکثر کوئی علامت نہیں ہوتی",
                         "نظر کا دھندلا ہونا یا بار بار بدلنا",
                         "آنکھوں کے سامنے سیاہ دھبے یا تیرتے ذرات",
                         "رات کو دیکھنے یا رنگ پہچاننے میں مشکل"],
            "prevention": ["خون میں شوگر قابو میں رکھیں",
                           "بلڈ پریشر اور کولیسٹرول کنٹرول کریں",
                           "ہر سال آنکھوں کا مکمل معائنہ کروائیں",
                           "تمباکو نوشی نہ کریں اور روزانہ چہل قدمی یا ورزش کریں"],
            "next": "جلد آنکھوں کے ماہر ڈاکٹر (آئی اسپیشلسٹ) کو دکھائیں۔ وہ تفصیلی ٹیسٹ کریں گے اور علاج یا دوا کا فیصلہ کریں گے۔",
        },
        "amd": {
            "name": "عمر کے ساتھ میکولا کی کمزوری (اے ایم ڈی)",
            "what": "آنکھ کے پردے کے درمیانی حصے (میکولا) کی کمزوری، جو باریک اور صاف دیکھنے میں مدد دیتا ہے۔",
            "symptoms": ["درمیان کی نظر کا دھندلا ہونا",
                         "سیدھی لکیریں ٹیڑھی یا لہردار نظر آنا",
                         "پڑھنے یا چہرے پہچاننے میں مشکل",
                         "نظر کے درمیان سیاہ یا خالی دھبہ"],
            "prevention": ["تمباکو نوشی بالکل نہ کریں",
                           "سبز پتوں والی سبزیاں، پھل اور مچھلی کھائیں",
                           "تیز دھوپ میں دھوپ کا چشمہ پہنیں",
                           "پچاس سال کے بعد باقاعدگی سے آنکھوں کا معائنہ کروائیں"],
            "next": "جلد آئی اسپیشلسٹ کو دکھائیں۔ اگر اچانک لکیریں ٹیڑھی نظر آنے لگیں یا نظر کے درمیان دھبہ آ جائے تو فوراً ڈاکٹر کے پاس جائیں۔",
        },
        "glaucoma": {
            "name": "کالا موتیا (گلوکوما)",
            "what": "نظر کی نس (آپٹک نرو) کو نقصان، جو اکثر آنکھ کے اندر دباؤ بڑھنے سے ہوتا ہے۔",
            "symptoms": ["شروع میں عموماً کوئی علامت نہیں ہوتی",
                         "آہستہ آہستہ اطراف (سائیڈ) کی نظر کا کم ہونا",
                         "بعد میں صرف سامنے کا حصہ نظر آنا",
                         "اچانک آنکھ میں شدید درد، سرخی، سر درد یا روشنی کے گرد ہالے: یہ ایمرجنسی ہے"],
            "prevention": ["چالیس سال کے بعد آنکھ کا دباؤ باقاعدگی سے چیک کروائیں",
                           "خاندان میں کالا موتیا ہو تو پہلے سے اور باقاعدہ معائنہ کروائیں",
                           "ڈاکٹر کے بتائے ہوئے قطرے باقاعدگی سے ڈالیں",
                           "آنکھوں کو چوٹ سے بچائیں"],
            "next": "آئی اسپیشلسٹ سے آنکھ کا دباؤ، نظر کی نس کا معائنہ اور نظر کے دائرے (ویژول فیلڈ) کا ٹیسٹ کروائیں۔ ضائع ہونے والی نظر واپس نہیں آتی، اس لیے جلد معائنہ ضروری ہے۔",
        },
        "hypertensive_retinopathy": {
            "name": "ہائی بلڈ پریشر سے آنکھ کے پردے کی بیماری (ہائپرٹینسو ریٹینوپیتھی)",
            "what": "بلڈ پریشر زیادہ رہنے سے آنکھ کے پردے کی خون کی نالیوں میں تبدیلیاں۔",
            "symptoms": ["اکثر آنکھ میں کوئی علامت نہیں ہوتی",
                         "سر درد",
                         "نظر کا دھندلا ہونا",
                         "اچانک نظر میں تبدیلی ہو تو فوری علاج ضروری ہے"],
            "prevention": ["بلڈ پریشر باقاعدگی سے چیک کریں",
                           "نمک کم کھائیں اور وزن مناسب رکھیں",
                           "روزانہ ورزش کریں اور تمباکو نوشی نہ کریں",
                           "بلڈ پریشر کی دوا ڈاکٹر کی ہدایت کے مطابق لیں"],
            "next": "آئی اسپیشلسٹ کو دکھائیں اور ڈاکٹر سے بلڈ پریشر چیک کروائیں۔ شدید سر درد، سینے میں درد یا اچانک نظر میں تبدیلی ہو تو فوراً ہسپتال جائیں۔",
        },
        "other_disease": {
            "name": "آنکھ کی کوئی اور بیماری",
            "what": "تصویر میں ایسی علامات ہیں جو ان چار بیماریوں سے نہیں ملتیں، مثلاً سفید موتیا، نظر کی زیادہ کمزوری سے ہونے والی تبدیلیاں، رگ کی رکاوٹ یا پردے پر جھلی۔",
            "symptoms": ["دھندلا یا دودھیا نظر آنا", "روشنی سے چکاچوند", "چیزوں کا ٹیڑھا نظر آنا"],
            "prevention": ["باقاعدگی سے آنکھوں کا معائنہ کروائیں",
                           "آنکھوں کو چوٹ اور تیز دھوپ سے بچائیں",
                           "شوگر اور بلڈ پریشر کنٹرول میں رکھیں"],
            "next": "آئی اسپیشلسٹ سے مکمل معائنہ کروائیں تاکہ پتا چل سکے کہ یہ کون سی بیماری ہے۔",
        },
        "normal": {
            "name": "نارمل",
            "what": "تصویر میں ان چار بیماریوں کی کوئی واضح علامت نظر نہیں آئی جن کی یہ سسٹم جانچ کرتا ہے۔",
            "symptoms": ["ان علامات پر نظر رکھیں: اچانک نظر کا کم یا دھندلا ہونا",
                         "آنکھ میں درد یا سرخی",
                         "نئے تیرتے ذرات یا روشنی کی چمک"],
            "prevention": ["ہر ایک سے دو سال بعد آنکھوں کا معائنہ کروائیں (شوگر ہو تو ہر سال)",
                           "شوگر اور بلڈ پریشر کنٹرول میں رکھیں",
                           "تمباکو نوشی نہ کریں",
                           "متوازن غذا کھائیں اور ورزش کریں"],
            "next": "باقاعدہ چیک اپ جاری رکھیں۔ نظر میں کوئی تبدیلی ہو تو آئی اسپیشلسٹ کو دکھائیں۔",
        },
        "uncertain": {
            "name": "غیر یقینی نتیجہ",
            "what": "سسٹم اس تصویر کے بارے میں اتنا یقینی نہیں کہ کوئی نتیجہ دے سکے۔",
            "symptoms": ["ان علامات پر نظر رکھیں: اچانک نظر کا کم یا دھندلا ہونا",
                         "آنکھ میں درد یا سرخی",
                         "نئے تیرتے ذرات یا روشنی کی چمک"],
            "prevention": ["باقاعدگی سے آنکھوں کا معائنہ کروائیں",
                           "شوگر اور بلڈ پریشر کنٹرول میں رکھیں"],
            "next": "آئی اسپیشلسٹ سے آنکھوں کا معائنہ کروائیں۔ زیادہ صاف تصویر بھی مددگار ہو سکتی ہے۔",
        },
    },
}
for _c, _v in PATIENT["ur"].items():
    _v["urgency"] = PATIENT["en"][_c]["urgency"]
PATIENT_INFO = PATIENT["en"]          # backwards compatibility

UI = {
    "en": {"meaning": "What the result means", "why": "Why the system thinks so", "symptoms": "Common symptoms",
           "prevention": "Prevention", "next": "What to do next",
           "doctor_note": "Your eye doctor will decide on detailed tests and any medicine.",
           "closest": "The closest match was {name}, but this is not reliable enough on its own.",
           "suggests": "The screening suggests signs of {name}.",
           "confidence": "The system is {words} about this.",
           "focus": "The computer focused mostly on the {region}, where this condition usually shows.",
           "spread": "The computer looked across the whole retina; no single area stood out.",
           "normal_why": "No disease pattern outweighed the healthy appearance of the retina.",
           "quality": "The photo had quality problems; a repeat photo may be needed.",
           "regions": {"optic disc": "optic disc (where the nerve leaves the eye)",
                       "macula": "macula (the centre of vision)",
                       "rest of the retina": "rest of the retina"},
           "conf_words": ["very confident", "fairly confident", "somewhat confident", "not confident"]},
    "ur": {"meaning": "نتیجے کا مطلب", "why": "سسٹم ایسا کیوں سمجھتا ہے", "symptoms": "عام علامات",
           "prevention": "بچاؤ کے طریقے", "next": "اگلا قدم",
           "doctor_note": "تفصیلی ٹیسٹ اور دوا کا فیصلہ آپ کے آنکھوں کے ڈاکٹر کریں گے۔",
           "closest": "سب سے قریب {name} تھا، لیکن یہ اکیلا اتنا قابلِ اعتماد نہیں۔",
           "suggests": "اسکریننگ میں {name} کی علامات کا امکان ظاہر ہوا ہے۔",
           "confidence": "سسٹم اس بارے میں {words} ہے۔",
           "focus": "کمپیوٹر نے سب سے زیادہ توجہ {region} پر دی، جہاں یہ بیماری عموماً ظاہر ہوتی ہے۔",
           "spread": "کمپیوٹر نے پورے پردے کو دیکھا؛ کوئی ایک حصہ نمایاں نہیں تھا۔",
           "normal_why": "پردے کی صحت مند حالت کے مقابلے میں کسی بیماری کا نمونہ زیادہ نمایاں نہیں تھا۔",
           "quality": "تصویر کا معیار ٹھیک نہیں تھا؛ دوبارہ تصویر لینے کی ضرورت ہو سکتی ہے۔",
           "regions": {"optic disc": "آپٹک ڈسک (جہاں نظر کی نس آنکھ سے نکلتی ہے)",
                       "macula": "میکولا (نظر کا مرکز)",
                       "rest of the retina": "پردے کے باقی حصے"},
           "conf_words": ["بہت پُراعتماد", "کافی پُراعتماد", "کچھ حد تک پُراعتماد", "پُراعتماد نہیں"]},
}

DISCLAIMER = {
    "en": "EyeGuard is a research screening tool, not a diagnosis. Please confirm any result with a qualified eye specialist.",
    "ur": "آئی گارڈ ایک تحقیقی اسکریننگ ٹول ہے، تشخیص نہیں۔ کسی بھی نتیجے کی تصدیق آنکھوں کے ماہر ڈاکٹر سے کروائیں۔",
}

RISK_LEVELS = {
    "routine": {"level": "low", "label": {"en": "Low concern", "ur": "کم خطرہ"},
                "advice": {"en": "No sign of the screened diseases. Keep regular eye check-ups.",
                           "ur": "جانچی گئی بیماریوں کی کوئی علامت نہیں۔ باقاعدہ چیک اپ جاری رکھیں۔"}},
    "soon": {"level": "medium", "label": {"en": "See an eye specialist", "ur": "آئی اسپیشلسٹ کو دکھائیں"},
             "advice": {"en": "Book an appointment with an eye specialist for a full examination.",
                        "ur": "مکمل معائنے کے لیے آئی اسپیشلسٹ سے وقت لیں۔"}},
}

# --------------------------------------------------------------------------- doctors
DOCTOR = {
    "diabetic_retinopathy": {
        "pathophysiology": "Chronic hyperglycaemia causes microvascular injury (pericyte loss, basement-membrane thickening, capillary non-perfusion). Ischaemia drives VEGF release, leading to neovascularisation; increased vascular permeability causes macular oedema.",
        "staging": "International Clinical DR Severity Scale: no DR; mild NPDR (microaneurysms only); moderate NPDR; severe NPDR (4-2-1 rule: haemorrhages in 4 quadrants, venous beading in 2, IRMA in 1); PDR (NVD/NVE, vitreous or preretinal haemorrhage). Diabetic macular oedema (DMO) is graded separately (centre-involving or not).",
        "findings": "Microaneurysms, dot-blot haemorrhages, hard exudates, cotton-wool spots, venous beading, IRMA, NVD/NVE.",
        "differential": "Hypertensive retinopathy, retinal vein occlusion, ocular ischaemic syndrome, radiation retinopathy, sickle-cell retinopathy.",
        "workup": "Dilated fundoscopy with formal grading; OCT macula for DMO; fluorescein angiography or OCT-A for ischaemia and neovascularisation; HbA1c, blood pressure, lipids, renal function.",
        "management": "Optimise glycaemic, blood-pressure and lipid control. Centre-involving DMO with vision loss: intravitreal anti-VEGF first line; intravitreal steroid or focal laser as alternatives. PDR: panretinal photocoagulation and/or anti-VEGF. Vitrectomy for non-clearing vitreous haemorrhage or tractional retinal detachment.",
        "referral": "PDR, severe NPDR or DMO: refer within weeks (PDR with haemorrhage sooner). Mild NPDR without DMO: re-screen in 6-12 months.",
    },
    "amd": {
        "pathophysiology": "Age-related degeneration of the RPE-Bruch's membrane-choriocapillaris complex with drusen deposition. Late disease is either geographic atrophy (dry) or macular neovascularisation with exudation and haemorrhage (neovascular/wet). Risk factors: age, smoking, family history (CFH, ARMS2).",
        "staging": "Beckman classification: early AMD (medium drusen 63-125 um), intermediate AMD (large drusen >125 um and/or pigmentary abnormalities), late AMD (neovascular AMD or geographic atrophy).",
        "findings": "Drusen, RPE hyper/hypopigmentation, geographic atrophy, subretinal fluid, haemorrhage or lipid exudate at the macula.",
        "differential": "Central serous chorioretinopathy, myopic choroidal neovascularisation, polypoidal choroidal vasculopathy, macular dystrophies, diabetic macular oedema.",
        "workup": "OCT (drusen, fluid, atrophy); OCT-A, fluorescein and ICG angiography for MNV; fundus autofluorescence for geographic atrophy; Amsler grid; best-corrected visual acuity.",
        "management": "Neovascular AMD: intravitreal anti-VEGF (e.g. ranibizumab, aflibercept, bevacizumab, faricimab). Intermediate AMD: AREDS2-formula supplements reduce progression risk. Geographic atrophy: complement inhibitors are approved in some regions. Smoking cessation, low-vision rehabilitation, home Amsler monitoring.",
        "referral": "Suspected neovascular AMD (new distortion or sudden central loss): urgent, ideally within 1-2 weeks. Early/intermediate dry AMD: routine.",
    },
    "glaucoma": {
        "pathophysiology": "Progressive optic neuropathy with loss of retinal ganglion cells and their axons. Raised IOP is the main modifiable risk factor; forms include primary open-angle, angle-closure and normal-tension glaucoma.",
        "staging": "Severity is staged by visual-field loss (e.g. Hodapp-Parrish-Anderson: early, moderate, severe) together with structural damage on OCT.",
        "findings": "Increased vertical cup-to-disc ratio (above about 0.6 or asymmetry above 0.2), neuroretinal rim thinning (ISNT rule violation), notching, disc haemorrhage, RNFL defects, peripapillary atrophy.",
        "differential": "Physiological large cup, myopic tilted disc, optic disc pit or coloboma, compressive or ischaemic optic neuropathy (pallor greater than cupping).",
        "workup": "IOP (Goldmann applanation), gonioscopy, central corneal thickness, OCT RNFL/ganglion-cell layer, standard automated perimetry (24-2/10-2), disc photographs.",
        "management": "IOP lowering to a target pressure: topical prostaglandin analogues first line; beta-blockers, carbonic anhydrase inhibitors, alpha-agonists, rho-kinase inhibitors as alternatives or additions. Selective laser trabeculoplasty is a first-line option. Surgery (trabeculectomy, tube shunt, MIGS) if uncontrolled. Angle closure: laser peripheral iridotomy.",
        "referral": "Suspected glaucoma: routine-to-soon ophthalmology referral. Acute angle closure (painful red eye, haloes, very high IOP): emergency.",
    },
    "hypertensive_retinopathy": {
        "pathophysiology": "Raised blood pressure causes arteriolar vasoconstriction, then sclerosis; breakdown of the blood-retinal barrier causes exudation. In malignant hypertension, optic disc swelling and choroidopathy occur.",
        "staging": "Wong-Mitchell: mild (arteriolar narrowing, AV nicking, copper/silver wiring); moderate (haemorrhages, microaneurysms, cotton-wool spots, hard exudates); malignant (moderate signs plus optic disc swelling). Keith-Wagener-Barker grades 1-4 are also used. Moderate retinopathy is associated with stroke and cardiovascular risk.",
        "findings": "Generalised/focal arteriolar narrowing, AV nicking, flame haemorrhages, cotton-wool spots, macular star exudates, disc swelling.",
        "differential": "Diabetic retinopathy, retinal vein occlusion, radiation retinopathy, anaemia or leukaemic retinopathy, papilloedema from raised intracranial pressure.",
        "workup": "Repeated blood-pressure measurement, renal function, urinalysis, ECG, glucose and lipids; dilated fundoscopy; OCT if macular involvement.",
        "management": "Blood-pressure control by the physician; cardiovascular risk assessment. Disc swelling with very high BP is a hypertensive emergency needing same-day medical care. Monitor for retinal vein or artery occlusion.",
        "referral": "Moderate signs: medical review of BP and eye referral. Malignant signs: same-day emergency assessment.",
    },
    "other_disease": {
        "pathophysiology": "The gate model detected a pattern unlike the four target diseases and normal. It does not identify which condition.",
        "staging": "Not applicable.",
        "findings": "Common examples in the training data: cataract (media opacity), pathological myopia and tessellation, retinal vein occlusion, epiretinal membrane, optic atrophy, laser scars, retinitis pigmentosa.",
        "differential": "Wide: depends on the clinical examination.",
        "workup": "Comprehensive eye examination with slit lamp and dilated fundoscopy; OCT and further imaging as indicated.",
        "management": "According to the confirmed diagnosis.",
        "referral": "Ophthalmology referral for diagnosis.",
    },
    "normal": {
        "pathophysiology": "No target-disease pattern exceeded the normal class.",
        "staging": "Not applicable.",
        "findings": "Healthy-appearing optic disc, macula and vessels on a single photograph.",
        "differential": "Early glaucoma and mild hypertensive retinopathy can be missed (low model sensitivity); peripheral pathology outside the field of view is not assessed.",
        "workup": "Routine screening intervals: diabetic patients annually; others per age and risk. IOP check if glaucoma risk factors are present.",
        "management": "Not applicable.",
        "referral": "Routine, unless symptoms or risk factors.",
    },
}

# Final held-out test set (3,595 images, one per eye, never used for training or tuning).
# "Main model" = the 5-class classifier alone; "system" = gate + specialists + uncertainty rules, as deployed.
RELIABILITY = {
    "diabetic_retinopathy": "Test set: the main model recognised 94.3% of DR images (1,935/2,052); the complete system named 91.3% and referred 3.3% as uncertain.",
    "amd": "Test set: the main model recognised 84.8% of AMD images (117/138); the complete system named 76.1% and referred 10.1% as uncertain.",
    "glaucoma": "Test set: the main model alone recognised 27.3% of glaucoma eyes (12/44); with the glaucoma specialist the system named 64% (28/44). A negative result does not exclude glaucoma.",
    "hypertensive_retinopathy": "Test set: only 16 HR eyes; the main model alone recognised none, the complete system named 3 and referred 8 for review. Very few training cases: treat any HR result with caution.",
    "normal": "Test set: 90.9% of normal eyes were recognised (1,223/1,345). Glaucoma and hypertensive retinopathy are the diseases most often missed, so a normal result does not exclude them.",
    "other_disease": "On validation the gate flagged about 82% of non-target conditions; about 3% of target-disease images were wrongly flagged.",
}
MODEL_CARD = """\
Model: EfficientNet-B3 on 300x300 colour fundus photographs (ODIR-5K, RFMiD, REFUGE, APTOS, AMDNet23 and two other public sets). A 6-class model flags "other eye condition" (threshold 0.40); glaucoma and hypertensive-retinopathy specialists (448 px) add sensitivity; confidence below 0.60 or high Monte Carlo Dropout uncertainty is reported as Uncertain.
Held-out test set (3,595 images): accuracy 91.4%, macro-F1 0.62, calibration error 4.2% -> 3.4% after temperature scaling. Recall of the main model: DR 94.3%, normal 90.9%, AMD 84.8%, glaucoma 27.3% (64% with the specialist), hypertensive retinopathy 0/16 (3 named and 8 referred by the complete system). Photos flagged uncertain were right only 48% of the time, the rest 95%.
Limits: one photo per eye, no lesion-level detection, Grad-CAM shows where the network looked (not lesions), lower performance on original clinic photos (76%) than on enhanced dataset images. Research prototype, not a medical device."""


def risk_indicator(result: dict, lang: str = "en") -> dict:
    lang = lang if lang in ("en", "ur") else "en"
    label = "uncertain" if result.get("uncertain") else (result.get("label") or result.get("top_class") or "uncertain")
    urgency = PATIENT["en"].get(label, PATIENT["en"]["uncertain"])["urgency"]
    r = RISK_LEVELS[urgency]
    out = {"level": r["level"], "label": r["label"][lang], "advice": r["advice"][lang]}
    if result.get("warnings"):
        out["advice"] += " " + UI[lang]["quality"]
    return out


def disease_brief(cls: str, audience: str) -> str:
    """Compact reference text for the LLM prompt."""
    p = PATIENT["en"].get(cls)
    if not p:
        return ""
    if audience == "doctor" and cls in DOCTOR:
        d = DOCTOR[cls]
        return (f"[{p['name']}]\nPathophysiology: {d['pathophysiology']}\nStaging: {d['staging']}\n"
                f"Findings: {d['findings']}\nDifferential: {d['differential']}\nWork-up: {d['workup']}\n"
                f"Management: {d['management']}\nReferral: {d['referral']}\n"
                f"Model reliability: {RELIABILITY.get(cls, '')}")
    return (f"[{p['name']}]\nWhat it is: {p['what']}\nSymptoms: {'; '.join(p['symptoms'])}\n"
            f"Prevention: {'; '.join(p['prevention'])}\nNext step: {p['next']}")
