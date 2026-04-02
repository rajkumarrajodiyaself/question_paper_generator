# ============================================================
#  assembly/assembler.py  —  Format & export the generated paper
# ============================================================
#
#  Takes the raw paper dict from QuestionGenerator and produces:
#    1. A formatted .docx  (python-docx)
#    2. An answer key .docx
#    3. A metadata JSON (chapter → topic → score)
# ============================================================

import json
from pathlib import Path
from datetime import datetime

from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

from config import CBSE_BLUEPRINT


OUTPUT_DIR = Path("./output")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


class PaperAssembler:
    """Formats the generated paper into Word documents."""

    def __init__(self, paper: dict, ranked_topics: list[dict]):
        self.paper  = paper          # {section_key: [q_dict, ...]}
        self.ranked = ranked_topics  # from PredictionEngine.run()

    # ── Public methods ────────────────────────────────────────

    def export_all(self, prefix: str = "physics_2026") -> dict[str, Path]:
        """Export question paper, answer key and analysis JSON."""
        paths = {}
        paths["paper"]      = self.export_question_paper(prefix)
        paths["answer_key"] = self.export_answer_key(prefix)
        paths["analysis"]   = self.export_analysis_json(prefix)
        print(f"\n[Assembler] Exports written to: {OUTPUT_DIR.resolve()}")
        return paths

    def export_question_paper(self, prefix: str) -> Path:
        """Build and save the question paper .docx."""
        doc = Document()
        self._set_margins(doc)
        self._add_paper_header(doc)
        self._add_general_instructions(doc)

        q_number = 1
        for section_key, questions in self.paper.items():
            if not questions:
                continue
            cfg = CBSE_BLUEPRINT[section_key]
            self._add_section_header(doc, cfg["label"], cfg["instructions"])
            for q in questions:
                self._add_question(doc, q_number, q["question"], q["marks"])
                q_number += 1

        self._add_footer(doc)
        path = OUTPUT_DIR / f"{prefix}_question_paper.docx"
        doc.save(path)
        print(f"[Assembler] Question paper saved: {path.name}")
        return path

    def export_answer_key(self, prefix: str) -> Path:
        """Build and save the answer key .docx (for teachers)."""
        doc = Document()
        self._set_margins(doc)

        heading = doc.add_heading("ANSWER KEY — PREDICTED CBSE PHYSICS 2025–26", level=1)
        heading.runs[0].font.color.rgb = RGBColor(0x18, 0x5F, 0xA5)
        heading.alignment = WD_ALIGN_PARAGRAPH.CENTER

        doc.add_paragraph(
            f"Generated: {datetime.now().strftime('%B %d, %Y')}",
        ).alignment = WD_ALIGN_PARAGRAPH.CENTER
        doc.add_paragraph()

        q_number = 1
        for section_key, questions in self.paper.items():
            if not questions:
                continue
            cfg = CBSE_BLUEPRINT[section_key]
            p = doc.add_heading(cfg["label"], level=2)
            p.runs[0].font.color.rgb = RGBColor(0x0F, 0x6E, 0x56)

            for q in questions:
                # Question
                qp = doc.add_paragraph(style="List Number")
                run = qp.add_run(f"Q{q_number}. [{q['chapter']} | {q['topic']} | {q['marks']}m]")
                run.bold = True
                run.font.size = Pt(10)
                run.font.color.rgb = RGBColor(0x53, 0x4A, 0xB7)

                doc.add_paragraph(q["question"]).runs[0].font.size = Pt(10)

                # Answer hint
                hint_para = doc.add_paragraph()
                hint_run  = hint_para.add_run(f"Answer: {q.get('answer_hint','—')}")
                hint_run.font.size   = Pt(10)
                hint_run.font.color.rgb = RGBColor(0x0F, 0x6E, 0x56)
                hint_run.italic = True

                # Prediction info
                score_para = doc.add_paragraph()
                score_run  = score_para.add_run(
                    f"Prediction score: {q.get('prediction_score', 0):.2f}   "
                    f"| Based on {len(q.get('similar_pyqs', []))} similar PYQs"
                )
                score_run.font.size  = Pt(9)
                score_run.font.color.rgb = RGBColor(0x88, 0x87, 0x80)

                doc.add_paragraph()
                q_number += 1

        path = OUTPUT_DIR / f"{prefix}_answer_key.docx"
        doc.save(path)
        print(f"[Assembler] Answer key saved:    {path.name}")
        return path

    def export_analysis_json(self, prefix: str) -> Path:
        """Save full prediction analysis as JSON."""
        analysis = {
            "generated_for":   "CBSE Class 12 Physics 2025–26",
            "generated_at":    datetime.now().isoformat(),
            "top_chapters":    self._chapter_summary(),
            "ranked_topics":   self.ranked[:30],   # top 30
            "paper_summary":   self._paper_summary(),
        }
        path = OUTPUT_DIR / f"{prefix}_analysis.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(analysis, f, indent=2, ensure_ascii=False)
        print(f"[Assembler] Analysis JSON saved: {path.name}")
        return path

    # ── Document formatting helpers ───────────────────────────

    def _add_paper_header(self, doc: Document):
        """Add CBSE-style paper header."""
        # School name line (blank for student use)
        p = doc.add_paragraph()
        run = p.add_run("Roll No. ________________")
        run.font.size = Pt(10)
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT

        # Main title
        title = doc.add_heading("PHYSICS", level=1)
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        title.runs[0].font.size = Pt(18)

        # Sub-title
        sub = doc.add_paragraph("CBSE Class XII Board Examination — Predicted Paper 2025–26")
        sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
        sub.runs[0].font.size = Pt(11)
        sub.runs[0].font.color.rgb = RGBColor(0x53, 0x4A, 0xB7)

        # Meta row
        meta = doc.add_paragraph()
        meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
        meta.add_run("Time Allowed: 3 Hours").bold = True
        meta.add_run("          ")
        meta.add_run("Maximum Marks: 70").bold = True

        # Separator line
        self._add_horizontal_line(doc)

    def _add_general_instructions(self, doc: Document):
        """Add standard CBSE general instructions."""
        doc.add_heading("General Instructions", level=3)
        instructions = [
            "This question paper contains 35 questions. All questions are compulsory.",
            "Section A: Q1–Q18 (1 mark each).  Section B: Q19–Q23 (2 marks each).",
            "Section C: Q24–Q30 (3 marks each).  Section D: Q31–Q32 (4 marks each).",
            "Section E: Q33–Q35 (5 marks each). Internal choice is provided in Q33–Q35.",
            "Use of calculator is not allowed. Draw neat labelled diagrams wherever required.",
        ]
        for instr in instructions:
            p = doc.add_paragraph(instr, style="List Bullet")
            p.runs[0].font.size = Pt(10)
        doc.add_paragraph()

    def _add_section_header(self, doc: Document, label: str, instructions: str):
        """Add a section heading with instructions."""
        doc.add_heading(label, level=2).runs[0].font.color.rgb = RGBColor(0x0F, 0x6E, 0x56)
        p = doc.add_paragraph(instructions)
        p.runs[0].font.size = Pt(10)
        p.runs[0].italic = True
        doc.add_paragraph()

    def _add_question(self, doc: Document, number: int, text: str, marks: int):
        """Add a numbered question with marks indicator."""
        para = doc.add_paragraph()
        # Question number + marks
        num_run = para.add_run(f"Q{number}.  ")
        num_run.bold = True
        num_run.font.size = Pt(11)
        # Question text
        q_run = para.add_run(text)
        q_run.font.size = Pt(11)
        # Marks indicator (right-aligned is tricky in docx; add inline)
        marks_run = para.add_run(f"  [{marks}]")
        marks_run.bold = True
        marks_run.font.size = Pt(10)
        marks_run.font.color.rgb = RGBColor(0x18, 0x5F, 0xA5)
        doc.add_paragraph()   # spacing

    def _add_footer(self, doc: Document):
        self._add_horizontal_line(doc)
        p = doc.add_paragraph(
            "*** This paper is AI-generated using CBSE PYQ frequency analysis. "
            "Verify against official CBSE sample papers before use. ***"
        )
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.runs[0].font.size = Pt(9)
        p.runs[0].font.color.rgb = RGBColor(0x88, 0x87, 0x80)

    @staticmethod
    def _set_margins(doc: Document, margin_in: float = 1.0):
        """Set document margins in inches."""
        for section in doc.sections:
            section.top_margin    = Inches(margin_in)
            section.bottom_margin = Inches(margin_in)
            section.left_margin   = Inches(margin_in)
            section.right_margin  = Inches(margin_in)

    @staticmethod
    def _add_horizontal_line(doc: Document):
        """Insert a horizontal rule paragraph."""
        p = doc.add_paragraph()
        pPr = p._p.get_or_add_pPr()
        pBdr = OxmlElement("w:pBdr")
        bottom = OxmlElement("w:bottom")
        bottom.set(qn("w:val"),   "single")
        bottom.set(qn("w:sz"),    "6")
        bottom.set(qn("w:space"), "1")
        bottom.set(qn("w:color"), "888780")
        pBdr.append(bottom)
        pPr.append(pBdr)

    # ── Summary helpers ───────────────────────────────────────

    def _chapter_summary(self) -> list[dict]:
        from collections import defaultdict
        totals = defaultdict(list)
        for t in self.ranked:
            totals[t["chapter"]].append(t["score"])
        out = [
            {"chapter": ch, "avg_score": round(sum(s)/len(s), 3)}
            for ch, s in totals.items()
        ]
        return sorted(out, key=lambda x: x["avg_score"], reverse=True)

    def _paper_summary(self) -> dict:
        total_q = sum(len(v) for v in self.paper.values())
        marks_dist = {}
        for sec_key, qs in self.paper.items():
            cfg = CBSE_BLUEPRINT[sec_key]
            marks_dist[sec_key] = {
                "questions": len(qs),
                "marks_each": cfg["marks"],
                "subtotal": len(qs) * cfg["marks"],
            }
        total_marks = sum(v["subtotal"] for v in marks_dist.values())
        return {
            "total_questions": total_q,
            "total_marks":     total_marks,
            "sections":        marks_dist,
        }
