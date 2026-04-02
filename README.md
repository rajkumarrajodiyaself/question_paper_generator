# CBSE Physics Paper Generator
### RAG-based predicted paper for 2025–26 from 10 years of PYQs

---

## Project Structure

```
physics_paper_generator/
├── main.py                   ← entry point, run this
├── config.py                 ← all settings (API key, blueprint, chapters)
├── requirements.txt
│
├── data/
│   ├── sample_pyqs.json      ← your PYQ data goes here
│   └── chroma_db/            ← auto-created vector store
│
├── ingestion/
│   └── parser.py             ← load + validate PYQ records
│
├── vectorstore/
│   └── store.py              ← ChromaDB + sentence-transformers
│
├── analysis/
│   └── scorer.py             ← frequency + gap scoring + blueprint filler
│
├── generation/
│   └── generator.py          ← RAG retrieval + Claude API calls
│
├── assembly/
│   └── assembler.py          ← format + export .docx paper
│
└── output/                   ← auto-created, final files saved here
    ├── physics_2026_question_paper.docx
    ├── physics_2026_answer_key.docx
    └── physics_2026_analysis.json
```

---

## Setup

### 1. Install dependencies
```bash
cd physics_paper_generator
pip install -r requirements.txt
```

### 2. Set your Anthropic API key
```bash
export ANTHROPIC_API_KEY="sk-ant-your-key-here"
```

### 3. Add your PYQ data
Edit `data/sample_pyqs.json` — add all 10 years of Physics PYQs.

Each record must have these fields:
```json
{
  "year": 2024,
  "set": "Set1",
  "chapter": "Current Electricity",
  "topic": "Wheatstone Bridge",
  "marks": 3,
  "type": "short_answer",
  "question": "State the principle of Wheatstone bridge...",
  "answer_hint": "When P/Q = R/S, no current flows..."
}
```

Valid `type` values:
- `mcq`
- `assertion_reason`
- `short_answer`
- `long_answer`
- `case_study`
- `numerical`

---

## Running the Pipeline

### Full pipeline (recommended first run)
```bash
python main.py
```

### Individual steps
```bash
python main.py --step ingest     # parse PYQs + build vector store
python main.py --step analyze    # frequency scoring + prediction
python main.py --step generate   # generate questions via RAG + LLM
python main.py --step assemble   # format + export to .docx
```

### Force rebuild vector store
```bash
python main.py --reset
```

---

## How the Scoring Works

Each topic gets a score between 0 and 1:

```
final_score = 0.40 × freq_score
            + 0.35 × gap_score
            + 0.25 × marks_score
```

- **freq_score**: How often did this topic appear in 10 years? (10/10 = 1.0)
- **gap_score**: How long since it last appeared? (4+ years gap = 1.0)
- **marks_score**: Average marks it was asked for (5 marks = 1.0)

High freq + high gap = most likely to appear next year.

---

## Adding More PYQ Data

For best predictions, add all available PYQ years:

```python
# You can also load PDFs with pdfplumber:
import pdfplumber

with pdfplumber.open("2024_physics_paper.pdf") as pdf:
    text = "\n".join(page.extract_text() for page in pdf.pages)
# Then parse the text and create records
```

---

## Output Files

| File | Description |
|------|-------------|
| `physics_2026_question_paper.docx` | Full CBSE-format paper ready to print |
| `physics_2026_answer_key.docx` | Teacher's answer key with prediction scores |
| `physics_2026_analysis.json` | Chapter/topic scores + full ranked list |

---

## Customisation

**Change the year being predicted:** Edit `CURRENT_YEAR` in `analysis/scorer.py`

**Change scoring weights:** Edit `WEIGHTS` dict in `analysis/scorer.py`

**Change CBSE blueprint:** Edit `CBSE_BLUEPRINT` in `config.py`

**Add more chapters/topics:** Edit `NCERT_CHAPTERS` in `config.py`
