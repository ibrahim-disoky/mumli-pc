# -*- coding: utf-8 -*-
"""كتابة الناتج: ملف .txt بسيط وملف .docx عربي من اليمين لليسار."""
from __future__ import annotations

import os
import re

from transcriber import human_time

_ILLEGAL = re.compile(r'[\\/:*?"<>|]')


def safe_name(name: str) -> str:
    return _ILLEGAL.sub("_", name).strip() or "نص"


def _stamp(start: float, end: float) -> str:
    return f"[{human_time(start)} - {human_time(end)}] "


# ---------------- DOCX ----------------
def _set_rtl_paragraph(paragraph):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    pPr = paragraph._p.get_or_add_pPr()
    bidi = OxmlElement("w:bidi")
    pPr.append(bidi)


def _set_rtl_run(run, font: str, size_pt: int):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt
    rPr = run._r.get_or_add_rPr()
    rtl = OxmlElement("w:rtl")
    rPr.append(rtl)
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rFonts.set(qn(attr), font)
    run.font.size = Pt(size_pt)
    szCs = OxmlElement("w:szCs")
    szCs.set(qn("w:val"), str(int(size_pt * 2)))
    rPr.append(szCs)


def write_docx(path: str, segments, title: str = "", font: str = "Adwaa",
               size_pt: int = 14, timestamps: bool = False, rtl: bool = True,
               meta: str = ""):
    """segments: قائمة (start, end, text)."""
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt

    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = font
    style.font.size = Pt(size_pt)

    if title:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(title)
        run.bold = True
        run.font.size = Pt(size_pt + 4)
        if rtl:
            _set_rtl_paragraph(p)
            _set_rtl_run(run, font, size_pt + 4)

    if meta:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if rtl else WD_ALIGN_PARAGRAPH.LEFT
        run = p.add_run(meta)
        run.font.size = Pt(max(8, size_pt - 4))
        run.italic = True
        if rtl:
            _set_rtl_paragraph(p)
            _set_rtl_run(run, font, max(8, size_pt - 4))

    for start, end, text in segments:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if rtl else WD_ALIGN_PARAGRAPH.LEFT
        if rtl:
            _set_rtl_paragraph(p)
        p.paragraph_format.space_after = Pt(6)
        p.paragraph_format.line_spacing = 1.5
        body = (_stamp(start, end) if timestamps else "") + text
        run = p.add_run(body)
        if rtl:
            _set_rtl_run(run, font, size_pt)

    doc.save(path)



def merge_segments(segments, max_gap: float = 1.6, max_chars: int = 700):
    """يدمج المقاطع في فقرات مقروءة: فقرة جديدة عند صمت طويل أو طول زائد."""
    paras = []
    cur = []
    cur_len = 0
    prev_end = None
    for start, end, text in segments:
        text = (text or "").strip()
        if not text:
            continue
        if prev_end is not None and (start - prev_end) > max_gap and cur:
            paras.append((cur[0][0], prev_end, " ".join(t for _, _, t in cur)))
            cur, cur_len = [], 0
        cur.append((start, end, text))
        cur_len += len(text) + 1
        prev_end = end
        if cur_len >= max_chars:
            paras.append((cur[0][0], end, " ".join(t for _, _, t in cur)))
            cur, cur_len = [], 0
    if cur:
        paras.append((cur[0][0], prev_end, " ".join(t for _, _, t in cur)))
    return paras


def write_outputs(out_dir: str, stem: str, segments, cfg: dict,
                  duration: float = 0.0, detected_lang: str = "",
                  source_name: str = "") -> dict:
    """يكتب txt و/أو docx ويعيد المسارات.

    لو cfg['split_minutes'] > 0 والملف أطول من ذلك، يُقسم النص إلى أجزاء
    بحسب زمن كل مقطع، ويُكتب لكل جزء ملفاته.
    """
    os.makedirs(out_dir, exist_ok=True)
    base = os.path.join(out_dir, safe_name(stem))
    made = {}

    meta_bits = []
    if source_name:
        meta_bits.append("المصدر: " + source_name)
    if duration:
        meta_bits.append("المدة: " + human_time(duration))
    if detected_lang:
        meta_bits.append("اللغة: " + detected_lang)
    meta = " — ".join(meta_bits)

    segments = list(segments)
    split_min = int(cfg.get("split_minutes") or 0)
    parts = []
    if split_min > 0 and duration > split_min * 60 and segments:
        step = split_min * 60.0
        nparts = int(duration // step) + 1
        buckets = [[] for _ in range(nparts)]
        for seg in segments:
            idx = min(nparts - 1, int(seg[0] // step))
            buckets[idx].append(seg)
        parts = [b for b in buckets if b]

    merge = not cfg.get("timestamps")

    jobs = [(base, merge_segments(segments) if merge else segments)]
    if parts:
        jobs = [("%s - ج%d" % (base, i + 1), merge_segments(part) if merge else part)
                for i, part in enumerate(parts)]

    for job_base, segs in jobs:
        if cfg.get("txt", True):
            path = job_base + ".txt"
            with open(path, "w", encoding="utf-8-sig", newline="\r\n") as f:
                if meta:
                    f.write(meta + "\n\n")
                for start, end, text in segs:
                    f.write((_stamp(start, end) if cfg.get("timestamps") else "") + text + "\n")
            made["txt"] = path

        if cfg.get("docx", True):
            path = job_base + ".docx"
            write_docx(
                path, segs,
                title=os.path.basename(job_base),
                font=cfg.get("docx_font", "Adwaa"),
                size_pt=int(cfg.get("docx_size", 14)),
                timestamps=bool(cfg.get("timestamps")),
                rtl=bool(cfg.get("rtl", True)),
                meta=meta,
            )
            made["docx"] = path

    return made
