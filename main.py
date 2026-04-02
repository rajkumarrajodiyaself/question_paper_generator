#!/usr/bin/env python3
# ============================================================
#  main.py  —  End-to-end CBSE Physics Paper Generator
# ============================================================
#
#  Usage:
#    python main.py                        # full pipeline
#    python main.py --step ingest          # only ingest + embed
#    python main.py --step analyze         # only scoring
#    python main.py --step generate        # only generate paper
#    python main.py --reset                # wipe vector store + rebuild
#
#  Set your Anthropic API key before running:
#    export ANTHROPIC_API_KEY="sk-ant-..."
# ============================================================

import argparse
import json
import sys
import time
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from config import CBSE_BLUEPRINT
from ingestion.parser      import PYQParser
from vectorstore.store     import PYQVectorStore
from analysis.scorer       import PredictionEngine
from generation.generator  import QuestionGenerator
from assembly.assembler    import PaperAssembler


# ── Paths ─────────────────────────────────────────────────────
PYQ_JSON_PATH   = Path("./data/sample_pyqs.json")
CACHE_PATH      = Path("./data/ranked_topics_cache.json")


# ════════════════════════════════════════════════════════════
#  Step 1 — Ingest & embed PYQs
# ════════════════════════════════════════════════════════════

def step_ingest(reset: bool = False) -> tuple[list[dict], PYQVectorStore]:
    print("\n" + "═"*55)
    print("  STEP 1 — INGESTION & VECTOR STORE BUILD")
    print("═"*55)

    # 1a. Parse PYQ JSON
    parser = PYQParser(PYQ_JSON_PATH)
    parser.load()
    records = parser.get_records()

    # Print summary
    summary = parser.summary()
    print(f"\n  Records loaded  : {summary['total']}")
    print(f"  Years covered   : {sorted(summary['by_year'].keys())}")
    print(f"  Unique chapters : {len(summary['by_chapter'])}")

    # 1b. Build vector store
    vs = PYQVectorStore().init()
    vs.build(records, reset=reset)

    return records, vs


# ════════════════════════════════════════════════════════════
#  Step 2 — Frequency & gap analysis → prediction scores
# ════════════════════════════════════════════════════════════

def step_analyze(vs: PYQVectorStore) -> tuple[list[dict], dict]:
    print("\n" + "═"*55)
    print("  STEP 2 — FREQUENCY ANALYSIS & PREDICTION")
    print("═"*55)

    engine = PredictionEngine(vs)
    ranked = engine.run()

    # Print top 10 predicted topics
    print("\n  Top 10 predicted topics for 2025–26:")
    print(f"  {'Rank':<5} {'Chapter':<35} {'Topic':<30} {'Score':<7} {'Marks'}")
    print("  " + "-"*90)
    for i, t in enumerate(ranked[:10], 1):
        print(f"  {i:<5} {t['chapter']:<35} {t['topic']:<30} "
              f"{t['score']:<7.3f} {t['likely_marks']}m")

    # Chapter summary
    chapter_summary = engine.get_chapter_summary()
    print(f"\n  Top 5 chapters by avg prediction score:")
    for ch in chapter_summary[:5]:
        print(f"    {ch['chapter']:<40} avg={ch['avg_score']:.3f}")

    # Fill blueprint slots
    print("\n  Filling CBSE blueprint slots …")
    slots = engine.fill_blueprint_slots(ranked)

    # Cache ranked topics for reruns
    with open(CACHE_PATH, "w") as f:
        json.dump({"ranked": ranked, "slots": slots}, f, indent=2)
    print(f"  Cached to: {CACHE_PATH}")

    return ranked, slots


# ════════════════════════════════════════════════════════════
#  Step 3 — RAG question generation
# ════════════════════════════════════════════════════════════

def step_generate(vs: PYQVectorStore, slots: dict) -> dict:
    print("\n" + "═"*55)
    print("  STEP 3 — RAG QUESTION GENERATION")
    print("═"*55)

    total_q = sum(len(v) for v in slots.values())
    total_m = sum(
        len(v) * CBSE_BLUEPRINT[k]["marks"]
        for k, v in slots.items()
    )
    print(f"\n  Questions to generate : {total_q}")
    print(f"  Total marks           : {total_m}")
    print(f"  Model                 : claude-sonnet-4-20250514")

    confirm = input("\n  Proceed? (y/n): ").strip().lower()
    if confirm != "y":
        print("  Aborted.")
        sys.exit(0)

    t0    = time.time()
    gen   = QuestionGenerator(vs)
    paper = gen.generate_paper(slots)
    print(f"\n  Generation time: {(time.time()-t0):.1f}s")

    # Save raw paper JSON
    raw_path = Path("./output/paper_raw.json")
    raw_path.parent.mkdir(exist_ok=True)
    with open(raw_path, "w", encoding="utf-8") as f:
        json.dump(paper, f, indent=2, ensure_ascii=False)
    print(f"  Raw paper JSON saved: {raw_path}")

    return paper


# ════════════════════════════════════════════════════════════
#  Step 4 — Assemble & export
# ════════════════════════════════════════════════════════════

def step_assemble(paper: dict, ranked: list[dict]) -> dict:
    print("\n" + "═"*55)
    print("  STEP 4 — PAPER ASSEMBLY & EXPORT")
    print("═"*55)

    assembler = PaperAssembler(paper, ranked)
    paths     = assembler.export_all(prefix="physics_2026")

    print("\n  ✓ Outputs:")
    for name, path in paths.items():
        print(f"    {name:<15} → {path}")

    return paths


# ════════════════════════════════════════════════════════════
#  Full pipeline
# ════════════════════════════════════════════════════════════

def run_full_pipeline(reset: bool = False):
    print("\n" + "█"*55)
    print("  CBSE CLASS 12 PHYSICS — PAPER GENERATOR")
    print("  Predicted Paper: 2025–26")
    print("█"*55)

    t_start = time.time()

    records, vs   = step_ingest(reset=reset)
    ranked, slots = step_analyze(vs)
    paper         = step_generate(vs, slots)
    paths         = step_assemble(paper, ranked)

    elapsed = time.time() - t_start
    print(f"\n{'═'*55}")
    print(f"  Pipeline complete in {elapsed:.1f}s")
    print(f"  Question paper → {paths['paper'].name}")
    print(f"  Answer key     → {paths['answer_key'].name}")
    print(f"  Analysis JSON  → {paths['analysis'].name}")
    print(f"{'═'*55}\n")


# ════════════════════════════════════════════════════════════
#  CLI
# ════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description="CBSE Physics Paper Generator — RAG-based prediction pipeline"
    )
    parser.add_argument(
        "--step",
        choices=["ingest", "analyze", "generate", "assemble", "all"],
        default="all",
        help="Which pipeline step to run (default: all)",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Wipe and rebuild the vector store from scratch",
    )
    args = parser.parse_args()

    if args.step == "all":
        run_full_pipeline(reset=args.reset)

    elif args.step == "ingest":
        step_ingest(reset=args.reset)

    elif args.step == "analyze":
        _, vs   = step_ingest(reset=False)
        ranked, slots = step_analyze(vs)
        print(f"\nAnalysis complete. Top topic: {ranked[0]['topic']} ({ranked[0]['score']:.3f})")

    elif args.step == "generate":
        # Load from cache if available
        if not CACHE_PATH.exists():
            print("No cache found — run 'analyze' step first.")
            sys.exit(1)
        _, vs = step_ingest(reset=False)
        with open(CACHE_PATH) as f:
            cache = json.load(f)
        paper = step_generate(vs, cache["slots"])
        print(f"Paper generated: {sum(len(v) for v in paper.values())} questions")

    elif args.step == "assemble":
        raw_path = Path("./output/paper_raw.json")
        if not raw_path.exists() or not CACHE_PATH.exists():
            print("Missing paper_raw.json or cache. Run 'generate' step first.")
            sys.exit(1)
        with open(raw_path) as f:
            paper = json.load(f)
        with open(CACHE_PATH) as f:
            ranked = json.load(f)["ranked"]
        step_assemble(paper, ranked)


if __name__ == "__main__":
    main()
