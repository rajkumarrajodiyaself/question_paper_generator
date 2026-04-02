# ============================================================
#  ingestion/parser.py  —  Load, validate & normalise PYQ data
# ============================================================
#
#  Input  : JSON file  OR  list[dict]  (from your own parser)
#  Output : list[dict]  with guaranteed keys
#
#  Each PYQ record must have:
#    year, chapter, topic, marks, type, question
#  Optional but recommended:
#    set, answer_hint
# ============================================================

import json
import re
from pathlib import Path
from typing import Union
from config import NCERT_CHAPTERS


# ── Valid values ─────────────────────────────────────────────
VALID_TYPES = {
    "mcq", "assertion_reason", "short_answer",
    "long_answer", "case_study", "numerical",
}
VALID_MARKS = {1, 2, 3, 4, 5}
VALID_CHAPTERS = set(NCERT_CHAPTERS.keys())


class PYQParser:
    """Loads, validates and normalises PYQ records."""

    def __init__(self, json_path: Union[str, Path] = None):
        self.json_path = Path(json_path) if json_path else None
        self.records: list[dict] = []
        self.errors: list[str] = []

    # ── Public API ────────────────────────────────────────────

    def load(self) -> "PYQParser":
        """Load records from JSON file."""
        if not self.json_path or not self.json_path.exists():
            raise FileNotFoundError(f"PYQ file not found: {self.json_path}")
        with open(self.json_path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        print(f"[Parser] Loaded {len(raw)} raw records from {self.json_path.name}")
        return self._process(raw)

    def load_from_list(self, records: list[dict]) -> "PYQParser":
        """Load from an already-parsed list of dicts."""
        return self._process(records)

    def get_records(self) -> list[dict]:
        """Return validated, normalised records."""
        if self.errors:
            print(f"[Parser] Warnings during loading ({len(self.errors)}):")
            for e in self.errors[:5]:
                print(f"         {e}")
            if len(self.errors) > 5:
                print(f"         ... and {len(self.errors)-5} more")
        return self.records

    def summary(self) -> dict:
        """Return counts by chapter, year, type."""
        from collections import Counter
        return {
            "total":    len(self.records),
            "by_year":  dict(Counter(r["year"]    for r in self.records)),
            "by_chapter": dict(Counter(r["chapter"] for r in self.records)),
            "by_type":  dict(Counter(r["type"]    for r in self.records)),
            "by_marks": dict(Counter(r["marks"]   for r in self.records)),
        }

    # ── Private helpers ───────────────────────────────────────

    def _process(self, raw: list[dict]) -> "PYQParser":
        self.records = []
        self.errors = []
        for i, rec in enumerate(raw):
            cleaned = self._validate_and_clean(rec, i)
            if cleaned:
                self.records.append(cleaned)
        print(f"[Parser] Validated {len(self.records)}/{len(raw)} records OK")
        return self

    def _validate_and_clean(self, rec: dict, idx: int) -> dict | None:
        """Validate required fields; return cleaned dict or None."""
        errors = []

        # Required fields
        for field in ["year", "chapter", "topic", "marks", "type", "question"]:
            if field not in rec or rec[field] is None:
                errors.append(f"Record {idx}: missing '{field}'")

        if errors:
            self.errors.extend(errors)
            return None

        # Type coercions
        try:
            year  = int(rec["year"])
            marks = int(rec["marks"])
        except (ValueError, TypeError):
            self.errors.append(f"Record {idx}: year/marks must be integers")
            return None

        # Domain checks (warn but don't reject — flexible for custom data)
        q_type  = str(rec["type"]).strip().lower().replace(" ", "_")
        chapter = str(rec["chapter"]).strip()
        topic   = str(rec["topic"]).strip()

        if q_type not in VALID_TYPES:
            self.errors.append(f"Record {idx}: unknown type '{q_type}' — keeping anyway")
        if marks not in VALID_MARKS:
            self.errors.append(f"Record {idx}: unusual marks value {marks}")
        if chapter not in VALID_CHAPTERS:
            self.errors.append(f"Record {idx}: chapter '{chapter}' not in NCERT list — keeping")

        question = self._clean_text(str(rec["question"]))

        return {
            "year":        year,
            "set":         str(rec.get("set", "Set1")),
            "chapter":     chapter,
            "topic":       topic,
            "marks":       marks,
            "type":        q_type,
            "question":    question,
            "answer_hint": self._clean_text(str(rec.get("answer_hint", ""))),
            # Unique ID for deduplication
            "id": f"{year}_{self._slug(chapter)}_{self._slug(topic)}_{idx}",
        }

    @staticmethod
    def _clean_text(text: str) -> str:
        """Strip excess whitespace, normalise quotes."""
        text = re.sub(r"\s+", " ", text.strip())
        text = text.replace("\u2018", "'").replace("\u2019", "'")
        text = text.replace("\u201c", '"').replace("\u201d", '"')
        return text

    @staticmethod
    def _slug(text: str) -> str:
        return re.sub(r"[^a-z0-9]", "_", text.lower())


# ── Convenience function ──────────────────────────────────────

def load_pyqs(json_path: str) -> list[dict]:
    """One-line helper: load and return validated records."""
    parser = PYQParser(json_path)
    parser.load()
    return parser.get_records()
