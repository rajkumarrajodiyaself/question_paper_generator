# ============================================================
#  config.py  —  Central configuration for the pipeline
# ============================================================

import os

# ── Anthropic API ────────────────────────────────────────────
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "your-api-key-here")
LLM_MODEL         = "claude-sonnet-4-20250514"
LLM_MAX_TOKENS    = 1024

# ── Embedding model (runs locally, no internet needed) ───────
EMBEDDING_MODEL   = "all-MiniLM-L6-v2"   # free, ~80MB, offline

# ── Vector store ─────────────────────────────────────────────
CHROMA_DB_PATH    = "./data/chroma_db"
COLLECTION_NAME   = "physics_pyqs"

# ── Deduplication threshold ───────────────────────────────────
DUPLICATE_THRESHOLD = 0.85   # cosine similarity; above = duplicate

# ── CBSE Class 12 Physics blueprint (2024 pattern) ───────────
# Each key maps to: count, marks per question, question type
CBSE_BLUEPRINT = {
    "A_mcq": {
        "label":        "Section A — Multiple Choice Questions",
        "instructions": "Choose the correct option. Each question carries 1 mark.",
        "count":        16,
        "marks":        1,
        "type":         "mcq",
    },
    "A_ar": {
        "label":        "Section A — Assertion & Reason",
        "instructions": "Select the correct assertion-reason option (a/b/c/d).",
        "count":        4,
        "marks":        1,
        "type":         "assertion_reason",
    },
    "B": {
        "label":        "Section B — Short Answer I",
        "instructions": "Answer in 2–3 sentences. Each question carries 2 marks.",
        "count":        5,
        "marks":        2,
        "type":         "short_answer",
    },
    "C": {
        "label":        "Section C — Short Answer II",
        "instructions": "Answer in 4–5 sentences. Each question carries 3 marks.",
        "count":        7,
        "marks":        3,
        "type":         "short_answer",
    },
    "D": {
        "label":        "Section D — Case Study",
        "instructions": "Read the passage and answer sub-questions. 4 marks each.",
        "count":        2,
        "marks":        4,
        "type":         "case_study",
    },
    "E": {
        "label":        "Section E — Long Answer",
        "instructions": "Detailed answer required. Each question carries 5 marks.",
        "count":        3,
        "marks":        5,
        "type":         "long_answer",
    },
}

# Total marks sanity check
TOTAL_MARKS = sum(v["count"] * v["marks"] for v in CBSE_BLUEPRINT.values())
assert TOTAL_MARKS == 70, f"Blueprint marks must sum to 70, got {TOTAL_MARKS}"

# ── NCERT Class 12 Physics — chapters + topics ────────────────
NCERT_CHAPTERS = {
    "Electric Charges and Fields": [
        "Coulomb's Law", "Electric Field Lines", "Gauss's Law",
        "Electric Dipole", "Continuous Charge Distribution",
    ],
    "Electrostatic Potential and Capacitance": [
        "Electric Potential", "Equipotential Surfaces", "Capacitors",
        "Energy Stored in Capacitor", "Dielectrics",
    ],
    "Current Electricity": [
        "Ohm's Law", "Kirchhoff's Laws", "Wheatstone Bridge",
        "Potentiometer", "Drift Velocity", "Resistivity",
    ],
    "Moving Charges and Magnetism": [
        "Biot-Savart Law", "Ampere's Law", "Force on Current",
        "Cyclotron", "Magnetic Dipole",
    ],
    "Magnetism and Matter": [
        "Bar Magnet", "Earth's Magnetism", "Para/Dia/Ferromagnetism",
        "Hysteresis",
    ],
    "Electromagnetic Induction": [
        "Faraday's Law", "Lenz's Law", "Self Inductance",
        "Mutual Inductance", "Eddy Currents",
    ],
    "Alternating Current": [
        "RMS Values", "LC Oscillations", "LCR Circuit",
        "Resonance", "Power in AC", "Transformers",
    ],
    "Electromagnetic Waves": [
        "Displacement Current", "EM Spectrum", "Properties of EM Waves",
    ],
    "Ray Optics": [
        "Mirror Formula", "Refraction", "Total Internal Reflection",
        "Lens Formula", "Prism", "Optical Instruments",
    ],
    "Wave Optics": [
        "Huygens Principle", "Interference", "Young's Double Slit",
        "Diffraction", "Polarisation",
    ],
    "Dual Nature of Radiation and Matter": [
        "Photoelectric Effect", "de Broglie Wavelength",
        "Davisson-Germer Experiment",
    ],
    "Atoms": [
        "Rutherford Model", "Bohr Model", "Spectral Series",
        "Hydrogen Spectrum",
    ],
    "Nuclei": [
        "Nuclear Binding Energy", "Radioactivity", "Nuclear Fission",
        "Nuclear Fusion", "Half Life",
    ],
    "Semiconductor Electronics": [
        "p-n Junction", "Rectifier", "Zener Diode", "Transistor",
        "Logic Gates",
    ],
}
