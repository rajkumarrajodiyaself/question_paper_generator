# ============================================================
#  generation/generator.py  —  RAG-powered question generator
# ============================================================
#
#  For each blueprint slot:
#    1. Retrieve top-k similar PYQs from vector store (RAG)
#    2. Build a detailed prompt with retrieved examples
#    3. Call Claude API to generate a new question
#    4. Deduplicate against existing PYQs
#    5. Return generated question with metadata
# ============================================================

import time
import anthropic

from config import (
    ANTHROPIC_API_KEY, LLM_MODEL, LLM_MAX_TOKENS,
    CBSE_BLUEPRINT, DUPLICATE_THRESHOLD,
)


class QuestionGenerator:
    """Generates new Physics questions using RAG + Claude API."""

    MAX_RETRIES = 3   # max regeneration attempts before giving up

    def __init__(self, vector_store):
        self.vs     = vector_store
        self.client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    # ── Main generation loop ──────────────────────────────────

    def generate_paper(self, blueprint_slots: dict[str, list[dict]]) -> dict:
        """
        Generate all questions for a full paper.

        Args:
            blueprint_slots: output of PredictionEngine.fill_blueprint_slots()

        Returns:
            paper: {section_key: [question_dict, ...]}
        """
        paper = {}
        total = sum(len(v) for v in blueprint_slots.values())
        done  = 0

        print(f"\n[Generator] Generating {total} questions …\n")

        for section_key, topics in blueprint_slots.items():
            section_cfg = CBSE_BLUEPRINT[section_key]
            paper[section_key] = []

            for topic_info in topics:
                done += 1
                print(f"  [{done}/{total}] {section_key} | "
                      f"{topic_info['chapter']} → {topic_info['topic']} "
                      f"({section_cfg['marks']}m {section_cfg['type']})")

                q_dict = self._generate_one(
                    topic_info = topic_info,
                    section    = section_cfg,
                )
                paper[section_key].append(q_dict)
                time.sleep(0.3)   # gentle rate limiting

        print(f"\n[Generator] Done — {done} questions generated.")
        return paper

    # ── Single question generation ────────────────────────────

    def _generate_one(self, topic_info: dict, section: dict) -> dict:
        """Generate one question with up to MAX_RETRIES attempts."""
        chapter     = topic_info["chapter"]
        topic       = topic_info["topic"]
        marks       = section["marks"]
        q_type      = section["type"]

        # Step 1 — RAG: retrieve similar past questions
        similar_pyqs = self.vs.query(
            text    = f"{chapter} {topic} {marks} marks {q_type}",
            n       = 3,
            chapter = chapter,
        )

        for attempt in range(1, self.MAX_RETRIES + 1):
            # Step 2 — Build prompt
            prompt = self._build_prompt(
                chapter     = chapter,
                topic       = topic,
                marks       = marks,
                q_type      = q_type,
                similar_pyqs= similar_pyqs,
                attempt     = attempt,
            )

            # Step 3 — Call LLM
            question_text, answer_hint = self._call_llm(prompt, q_type, marks)

            # Step 4 — Deduplication check
            if not self.vs.is_duplicate(question_text, threshold=DUPLICATE_THRESHOLD):
                return {
                    "chapter":      chapter,
                    "topic":        topic,
                    "marks":        marks,
                    "type":         q_type,
                    "question":     question_text,
                    "answer_hint":  answer_hint,
                    "similar_pyqs": [p["question"] for p in similar_pyqs[:2]],
                    "prediction_score": topic_info.get("score", 0),
                    "attempt":      attempt,
                }
            print(f"    Attempt {attempt}: duplicate detected — regenerating …")

        # All attempts failed dedup → return last generated (with warning)
        print(f"    WARNING: Could not generate non-duplicate after {self.MAX_RETRIES} tries")
        return {
            "chapter":     chapter,
            "topic":       topic,
            "marks":       marks,
            "type":        q_type,
            "question":    question_text,
            "answer_hint": answer_hint,
            "similar_pyqs":[],
            "prediction_score": topic_info.get("score", 0),
            "attempt":     self.MAX_RETRIES,
            "warning":     "May be similar to existing PYQ",
        }

    # ── Prompt builder ────────────────────────────────────────

    def _build_prompt(
        self,
        chapter:      str,
        topic:        str,
        marks:        int,
        q_type:       str,
        similar_pyqs: list[dict],
        attempt:      int = 1,
    ) -> str:
        """Build a detailed RAG prompt for the LLM."""

        # Format retrieved PYQs as numbered examples
        pyq_block = "\n".join(
            f"  Example {i+1} [{p.get('year','?')} | {p.get('marks','?')}m]: {p['question']}"
            for i, p in enumerate(similar_pyqs)
        ) if similar_pyqs else "  (No past examples found for this topic)"

        # Type-specific instructions
        type_instructions = {
            "mcq":
                "Write a 1-mark MCQ with EXACTLY 4 options labeled (a) (b) (c) (d). "
                "Only one option should be correct. Include the answer at the end as 'Answer: (x)'.",
            "assertion_reason":
                "Write an assertion-reason question. Format:\n"
                "Assertion (A): [statement]\n"
                "Reason (R): [statement]\n"
                "Options: (a) Both A and R are true, R is the correct explanation "
                "(b) Both true, R not correct explanation "
                "(c) A is true, R is false "
                "(d) A is false, R is false\n"
                "Include: Answer: (x)",
            "short_answer":
                f"Write a {marks}-mark short answer question. "
                "It should require 2–4 key points to answer fully. "
                "May include a numerical problem or derivation sub-part.",
            "long_answer":
                "Write a 5-mark long answer question. It should require a full derivation, "
                "explanation, or multi-part answer (e.g. 'state + derive + application'). "
                "Add 'OR' alternative sub-question if appropriate.",
            "case_study":
                "Write a 4-mark case study question. Include a short paragraph (3–4 lines) "
                "describing a real-world scenario, followed by exactly 4 sub-questions "
                "worth 1 mark each. Number them (i) to (iv).",
            "numerical":
                f"Write a {marks}-mark numerical problem. Give specific values, "
                "state what to find, and include the answer.",
        }
        type_instr = type_instructions.get(q_type, f"Write a {marks}-mark question.")

        # On retry, explicitly ask for something different
        retry_note = (
            f"\nIMPORTANT: This is attempt {attempt}. "
            "The previous attempt was too similar to past questions. "
            "Generate a clearly DIFFERENT question — change the scenario, values, or angle."
        ) if attempt > 1 else ""

        return f"""You are an experienced CBSE Class 12 Physics question paper setter for the 2025–26 board exam.

CHAPTER : {chapter}
TOPIC   : {topic}
MARKS   : {marks}
TYPE    : {q_type}

PAST CBSE QUESTIONS ON THIS TOPIC (for style and difficulty reference only — do NOT copy):
{pyq_block}

INSTRUCTIONS:
- {type_instr}
- Match CBSE board exam difficulty and language style exactly.
- Use proper Physics notation (e.g., μ₀, ε₀, λ, Φ).
- Do NOT start with "Generate" or "Write" — directly give the question.
- After the question, on a new line starting with "ANSWER HINT:", write a brief answer guide (key formulae, steps, final answer).
- Keep the answer hint concise — 1–3 lines.{retry_note}

OUTPUT FORMAT:
[The question text here]

ANSWER HINT: [key points / formula / final answer]"""

    # ── LLM call ─────────────────────────────────────────────

    def _call_llm(self, prompt: str, q_type: str, marks: int) -> tuple[str, str]:
        """
        Call Claude API and parse question + answer hint from response.
        Returns (question_text, answer_hint).
        """
        try:
            message = self.client.messages.create(
                model      = LLM_MODEL,
                max_tokens = LLM_MAX_TOKENS,
                system     = (
                    "You are a CBSE Class 12 Physics expert. "
                    "Generate questions strictly from the NCERT Class 12 Physics syllabus. "
                    "Be precise, accurate, and match board exam style. "
                    "Never mention that you are an AI."
                ),
                messages   = [{"role": "user", "content": prompt}],
            )
            raw = message.content[0].text.strip()
            return self._parse_response(raw)

        except Exception as e:
            print(f"    [LLM] API error: {e}")
            return (
                f"[Generation failed for {q_type} on {marks} marks — retry needed]",
                "N/A",
            )

    @staticmethod
    def _parse_response(raw: str) -> tuple[str, str]:
        """Split LLM response into (question, answer_hint)."""
        if "ANSWER HINT:" in raw:
            parts       = raw.split("ANSWER HINT:", 1)
            question    = parts[0].strip()
            answer_hint = parts[1].strip()
        else:
            # Fallback: assume last line is the hint if no marker found
            lines       = raw.strip().splitlines()
            question    = "\n".join(lines[:-1]).strip() if len(lines) > 1 else raw
            answer_hint = lines[-1].strip() if len(lines) > 1 else ""
        return question, answer_hint
