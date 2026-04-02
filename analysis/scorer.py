# ============================================================
#  analysis/scorer.py  —  Frequency, gap & prediction engine
# ============================================================
#
#  Pure Python — no ML, no embeddings.
#  Uses only metadata counts from the vector store.
#
#  Scoring formula per topic:
#    score = (0.40 × freq_score)
#           + (0.35 × gap_score)
#           + (0.25 × marks_weight_score)
#
#  Output: ranked list of topics with likely_marks for next year
# ============================================================

from dataclasses import dataclass, field
from collections import defaultdict

from config import NCERT_CHAPTERS, CBSE_BLUEPRINT


CURRENT_YEAR = 2025   # paper being predicted is for 2025-26


@dataclass
class TopicScore:
    chapter:      str
    topic:        str
    freq_score:   float = 0.0
    gap_score:    float = 0.0
    marks_score:  float = 0.0
    final_score:  float = 0.0
    likely_marks: int   = 3
    appearances:  int   = 0
    last_year:    int   = 0
    years:        list  = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "chapter":      self.chapter,
            "topic":        self.topic,
            "score":        round(self.final_score, 4),
            "freq_score":   round(self.freq_score, 4),
            "gap_score":    round(self.gap_score, 4),
            "marks_score":  round(self.marks_score, 4),
            "likely_marks": self.likely_marks,
            "appearances":  self.appearances,
            "last_year":    self.last_year,
            "years":        self.years,
        }


class PredictionEngine:
    """
    Analyses PYQ frequency patterns and returns
    a ranked prediction list for the next exam year.
    """

    WEIGHTS = {"freq": 0.40, "gap": 0.35, "marks": 0.25}
    YEARS_WINDOW = 10   # look at last 10 years

    def __init__(self, vector_store):
        self.vs = vector_store
        self._scored: list[TopicScore] = []

    # ── Main entry point ──────────────────────────────────────

    def run(self) -> list[dict]:
        """
        Run full prediction analysis.
        Returns sorted list of topic dicts with scores.
        """
        print("[Scorer] Running prediction analysis …")
        self._scored = []

        for chapter, topics in NCERT_CHAPTERS.items():
            for topic in topics:
                ts = self._score_topic(chapter, topic)
                self._scored.append(ts)

        # Sort by final score descending
        self._scored.sort(key=lambda x: x.final_score, reverse=True)

        ranked = [ts.to_dict() for ts in self._scored]
        print(f"[Scorer] Scored {len(ranked)} topics. "
              f"Top: {ranked[0]['topic']} ({ranked[0]['score']:.2f})")
        return ranked

    def get_chapter_summary(self) -> list[dict]:
        """Return aggregated scores per chapter."""
        chapter_totals = defaultdict(list)
        for ts in self._scored:
            chapter_totals[ts.chapter].append(ts.final_score)

        summary = []
        for chap, scores in chapter_totals.items():
            summary.append({
                "chapter":       chap,
                "avg_score":     round(sum(scores) / len(scores), 4),
                "max_score":     round(max(scores), 4),
                "topic_count":   len(scores),
            })
        summary.sort(key=lambda x: x["avg_score"], reverse=True)
        return summary

    # ── Slot filler (used by paper assembler) ─────────────────

    def fill_blueprint_slots(self, ranked: list[dict]) -> dict[str, list[dict]]:
        """
        Assign top-predicted topics to each blueprint section.
        Returns {section_key: [topic_dict, ...]}
        """
        slots = {}
        used_topics: set[str] = set()   # avoid repeating a topic across sections

        for section_key, section in CBSE_BLUEPRINT.items():
            target_marks = section["marks"]
            target_count = section["count"]

            # Find best-scoring topics matching this marks value
            candidates = [
                t for t in ranked
                if t["likely_marks"] == target_marks
                and t["topic"] not in used_topics
            ]

            # If not enough exact matches, loosen: take any nearby marks
            if len(candidates) < target_count:
                fallback = [
                    t for t in ranked
                    if abs(t["likely_marks"] - target_marks) <= 1
                    and t["topic"] not in used_topics
                    and t not in candidates
                ]
                candidates = candidates + fallback

            selected = candidates[:target_count]

            # For case study sections, pair two topics into one entry
            if section["type"] == "case_study":
                paired = []
                for i in range(0, min(len(selected), target_count * 2), 2):
                    pair = selected[i: i + 2]
                    if pair:
                        paired.append(pair[0])   # primary topic drives the case
                        if len(pair) > 1:
                            paired[len(paired)-1]["secondary_topic"] = pair[1]["topic"]
                selected = paired[:target_count]

            for t in selected:
                used_topics.add(t["topic"])

            slots[section_key] = selected
            print(f"[Scorer] {section_key}: assigned {len(selected)}/{target_count} topics")

        return slots

    # ── Scoring helpers ───────────────────────────────────────

    def _score_topic(self, chapter: str, topic: str) -> TopicScore:
        ts = TopicScore(chapter=chapter, topic=topic)

        records = self.vs.get_by_meta(chapter=chapter, topic=topic)
        if not records:
            ts.final_score = 0.0
            return ts

        years      = sorted(set(r["year"] for r in records))
        ts.years   = years
        ts.appearances = len(records)
        ts.last_year   = max(years) if years else 0

        # ── 1. Frequency score ────────────────────────────────
        # How often did this topic appear in the last N years?
        # Normalise to [0, 1] where 1 = appeared every year
        ts.freq_score = min(len(years) / self.YEARS_WINDOW, 1.0)

        # ── 2. Gap score ──────────────────────────────────────
        # How long since it last appeared? Longer gap → higher score
        gap = CURRENT_YEAR - ts.last_year
        # gap 0 = appeared very recently → low score (less likely to repeat)
        # gap 3+ = overdue → high score
        ts.gap_score = min(gap / 4.0, 1.0)   # saturates at 4-year gap

        # ── 3. Marks weight score ─────────────────────────────
        # Topics asked for more marks = more important
        mark_vals = [r["marks"] for r in records]
        avg_marks = sum(mark_vals) / len(mark_vals)
        ts.marks_score = min(avg_marks / 5.0, 1.0)    # 5 = max marks
        ts.likely_marks = self._predict_likely_marks(mark_vals)

        # ── Combined score ────────────────────────────────────
        ts.final_score = (
            self.WEIGHTS["freq"]  * ts.freq_score  +
            self.WEIGHTS["gap"]   * ts.gap_score   +
            self.WEIGHTS["marks"] * ts.marks_score
        )
        return ts

    @staticmethod
    def _predict_likely_marks(mark_vals: list[int]) -> int:
        """
        Predict the most likely marks value for next year.
        Strategy: mode of past values, tie-broken by recency.
        """
        from collections import Counter
        if not mark_vals:
            return 3
        counts = Counter(mark_vals)
        # Return the marks value that appeared most often
        return counts.most_common(1)[0][0]
