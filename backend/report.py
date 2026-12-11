"""
EyeGuard-XAI — PDF screening report (Phase 8), built with ReportLab.
"""
from __future__ import annotations

import io
from datetime import timezone
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)
from xml.sax.saxutils import escape  # nosec B406 - escapes text for the PDF, parses no XML

import llm
from knowledge import DISCLAIMER

INK = colors.HexColor("#12263F")
MUTED = colors.HexColor("#5A6B7F")
LINE = colors.HexColor("#D6DEE6")
AMBER = colors.HexColor("#B45309")
GREEN = colors.HexColor("#2F7D5B")

_ss = getSampleStyleSheet()
H1 = ParagraphStyle("h1", parent=_ss["Title"], fontName="Helvetica-Bold", fontSize=18, textColor=INK,
                    alignment=TA_LEFT, spaceAfter=2)
H2 = ParagraphStyle("h2", parent=_ss["Heading2"], fontName="Helvetica-Bold", fontSize=11.5, textColor=INK,
                    spaceBefore=9, spaceAfter=3)
BODY = ParagraphStyle("b", parent=_ss["BodyText"], fontName="Helvetica", fontSize=9.5, leading=13.5, textColor=INK)
SMALL = ParagraphStyle("s", parent=BODY, fontSize=8, leading=11, textColor=MUTED)
BIG = ParagraphStyle("big", parent=BODY, fontName="Helvetica-Bold", fontSize=15, leading=19)


def _p(text, style=BODY):
    return Paragraph(escape(str(text)).replace("\n", "<br/>"), style)


def _local(dt):
    return dt.astimezone(timezone.utc).strftime("%d %b %Y, %H:%M UTC") if dt else ""


def build_pdf(scan, audience: str, author_name: str) -> bytes:
    r = scan.result or {}
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=14 * mm,
                            bottomMargin=16 * mm, title=f"EyeGuard report #{scan.id}", author="EyeGuard-XAI")
    el = [_p("EyeGuard-XAI retinal screening report", H1),
          _p(f"Report #{scan.id}   |   Scan date {_local(scan.created_at)}   |   Prepared for {author_name}", SMALL),
          Spacer(1, 6)]

    rows = []
    if scan.patient:
        p = scan.patient
        hist = ", ".join(x for x, f in (("diabetes", p.diabetes), ("hypertension", p.hypertension)) if f) or "none recorded"
        rows += [["Patient", f"{p.name} ({p.code}{', MRN ' + p.mrn if p.mrn else ''})"],
                 ["Age / sex", f"{p.age if p.age is not None else '-'} / {p.sex or '-'}"],
                 ["History", hist]]
    else:
        rows += [["Account", scan.owner.name]]
    rows += [["Eye", scan.eye.capitalize()], ["Image file", scan.original_name or "-"]]
    t = Table([[_p(a, SMALL), _p(b)] for a, b in rows], colWidths=[32 * mm, None])
    t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    el += [t, Spacer(1, 8)]

    imgs = []
    for name, cap in (("preprocessed.png", "Fundus photograph (as analysed)"),
                      ("gradcam.png", "Grad-CAM: where the model looked")):
        f = Path(scan.folder) / name
        if f.exists():
            imgs.append([Image(str(f), width=72 * mm, height=72 * mm), _p(cap, SMALL)])
    if imgs:
        it = Table([[i[0] for i in imgs], [i[1] for i in imgs]], colWidths=[86 * mm] * len(imgs))
        it.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER")]))
        el += [it, Spacer(1, 6)]

    risk = llm.risk_indicator(r)
    verdict = [_p(r.get("display_name", scan.label), BIG),
               _p(("Below the confidence threshold. " if r.get("uncertain") else "")
                  + f"Confidence {100 * float(r.get('confidence', 0)):.1f}%.   Recommendation: {risk['label']}. {risk['advice']}")]
    vt = Table([[verdict]], colWidths=[None])
    vt.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 1, GREEN if risk["level"] == "low" else AMBER),
                            ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 6),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    el += [vt]

    probs = sorted((r.get("probabilities") or {}).items(), key=lambda kv: -kv[1])
    if probs:
        pt = Table([[_p("Class", SMALL), _p("Probability", SMALL)]] +
                   [[_p(llm._name(c)), _p(f"{100 * v:.1f}%")] for c, v in probs], colWidths=[110 * mm, 30 * mm])
        pt.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE), ("ALIGN", (1, 0), (1, -1), "RIGHT")]))
        pt.hAlign = "LEFT"
        el += [_p("Probabilities", H2), pt]

    for s in llm.explain(r, audience, "en")["sections"]:
        block = [_p(s["title"], H2)]
        if s.get("items"):
            block += [_p(f"•  {i}") for i in s["items"]]
        else:
            block.append(_p(s.get("text", "")))
        el.append(KeepTogether(block))

    if scan.doctor_notes:
        el += [_p("Doctor's notes", H2), _p(scan.doctor_notes)]
    if r.get("warnings"):
        el += [_p("Image quality warnings", H2)] + [_p(w) for w in r["warnings"]]
    el += [Spacer(1, 10), _p(DISCLAIMER["en"] + " EyeGuard-XAI is a final-year research prototype and not a medical device.", SMALL)]

    def footer(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(MUTED)
        canvas.drawString(16 * mm, 9 * mm, f"EyeGuard-XAI report #{scan.id}")
        canvas.drawRightString(A4[0] - 16 * mm, 9 * mm, f"Page {d.page}")
        canvas.restoreState()

    doc.build(el, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
