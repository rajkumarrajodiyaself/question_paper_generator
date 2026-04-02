# ============================================================
#  vectorstore/store.py  —  Embed PYQs into ChromaDB
# ============================================================
#
#  Uses sentence-transformers (local, no internet at inference)
#  ChromaDB stores embeddings + full metadata on disk
#
#  Key operations:
#    build()   — embed all PYQs and persist to disk
#    query()   — find top-k similar questions by text
#    get_by_meta() — filter by metadata (chapter, year, type)
#    is_duplicate() — cosine similarity check
# ============================================================

import json
from pathlib import Path

import chromadb
from chromadb.config import Settings
from sentence_transformers import SentenceTransformer

from config import CHROMA_DB_PATH, COLLECTION_NAME, EMBEDDING_MODEL, DUPLICATE_THRESHOLD


class PYQVectorStore:
    """Manages ChromaDB collection of Physics PYQs."""

    def __init__(self):
        self.db_path   = Path(CHROMA_DB_PATH)
        self.db_path.mkdir(parents=True, exist_ok=True)
        self._client     = None
        self._collection = None
        self._embedder   = None

    # ── Initialise ────────────────────────────────────────────

    def init(self) -> "PYQVectorStore":
        """Load or create ChromaDB collection + embedding model."""
        print(f"[VectorStore] Loading embedding model: {EMBEDDING_MODEL}")
        self._embedder = SentenceTransformer(EMBEDDING_MODEL)

        print(f"[VectorStore] Opening ChromaDB at: {self.db_path}")
        self._client = chromadb.PersistentClient(
            path=str(self.db_path),
            settings=Settings(anonymized_telemetry=False),
        )
        self._collection = self._client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},   # cosine similarity
        )
        existing = self._collection.count()
        print(f"[VectorStore] Collection '{COLLECTION_NAME}' — {existing} docs loaded")
        return self

    # ── Build ─────────────────────────────────────────────────

    def build(self, records: list[dict], reset: bool = False) -> "PYQVectorStore":
        """
        Embed all records and store in ChromaDB.
        Set reset=True to wipe and rebuild from scratch.
        """
        if reset:
            self._client.delete_collection(COLLECTION_NAME)
            self._collection = self._client.get_or_create_collection(
                name=COLLECTION_NAME,
                metadata={"hnsw:space": "cosine"},
            )
            print("[VectorStore] Collection reset.")

        # Skip already-indexed IDs
        existing_ids = set(self._collection.get()["ids"])
        new_records  = [r for r in records if r["id"] not in existing_ids]

        if not new_records:
            print("[VectorStore] All records already indexed. Skipping.")
            return self

        print(f"[VectorStore] Embedding {len(new_records)} new records …")

        # Build text to embed: question + chapter + topic for richer semantic match
        texts = [
            f"{r['chapter']} | {r['topic']} | {r['question']}"
            for r in new_records
        ]
        embeddings = self._embedder.encode(texts, show_progress_bar=True).tolist()

        # Batch upsert (ChromaDB max batch = 5000; safe for our ~300 records)
        self._collection.upsert(
            ids        = [r["id"]       for r in new_records],
            embeddings = embeddings,
            documents  = [r["question"] for r in new_records],
            metadatas  = [
                {
                    "year":        r["year"],
                    "set":         r["set"],
                    "chapter":     r["chapter"],
                    "topic":       r["topic"],
                    "marks":       r["marks"],
                    "type":        r["type"],
                    "answer_hint": r.get("answer_hint", ""),
                }
                for r in new_records
            ],
        )
        print(f"[VectorStore] Indexed {len(new_records)} records. "
              f"Total: {self._collection.count()}")
        return self

    # ── Query ─────────────────────────────────────────────────

    def query(
        self,
        text:     str,
        n:        int  = 5,
        chapter:  str  = None,
        topic:    str  = None,
        marks:    int  = None,
        q_type:   str  = None,
    ) -> list[dict]:
        """
        Semantic similarity search with optional metadata filters.
        Returns list of dicts with question + metadata + distance.
        """
        where = self._build_where(chapter=chapter, topic=topic,
                                   marks=marks, q_type=q_type)
        embedding = self._embedder.encode([text]).tolist()

        kwargs = dict(
            query_embeddings = embedding,
            n_results        = min(n, self._collection.count()),
            include          = ["documents", "metadatas", "distances"],
        )
        if where:
            kwargs["where"] = where

        result = self._collection.query(**kwargs)
        return self._unpack(result)

    # ── Metadata-only fetch (no embeddings) ───────────────────

    def get_by_meta(
        self,
        chapter: str = None,
        topic:   str = None,
        marks:   int = None,
        q_type:  str = None,
        year:    int = None,
    ) -> list[dict]:
        """
        Pure metadata filter — returns ALL matching records.
        Used by the frequency analysis engine (no vector search needed).
        """
        where = self._build_where(chapter=chapter, topic=topic,
                                   marks=marks, q_type=q_type, year=year)
        kwargs = dict(include=["documents", "metadatas"])
        if where:
            kwargs["where"] = where

        result = self._collection.get(**kwargs)
        out = []
        for doc, meta in zip(result["documents"], result["metadatas"]):
            out.append({"question": doc, **meta})
        return out

    # ── Deduplication ─────────────────────────────────────────

    def is_duplicate(self, text: str, threshold: float = DUPLICATE_THRESHOLD) -> bool:
        """
        Returns True if `text` is too similar to an existing PYQ.
        Uses cosine similarity; threshold 0.85 means 85% similar.
        """
        if self._collection.count() == 0:
            return False
        results = self.query(text, n=1)
        if not results:
            return False
        # distance = 1 - cosine_similarity  →  similarity = 1 - distance
        similarity = 1 - results[0]["distance"]
        return similarity >= threshold

    # ── Count helpers ─────────────────────────────────────────

    def count_chapter(self, chapter: str) -> int:
        return len(self.get_by_meta(chapter=chapter))

    def count_topic(self, chapter: str, topic: str) -> int:
        return len(self.get_by_meta(chapter=chapter, topic=topic))

    def get_years_for_topic(self, chapter: str, topic: str) -> list[int]:
        recs = self.get_by_meta(chapter=chapter, topic=topic)
        return sorted(set(r["year"] for r in recs))

    # ── Internal helpers ──────────────────────────────────────

    @staticmethod
    def _build_where(**filters) -> dict | None:
        """Build ChromaDB `where` clause from keyword filters."""
        field_map = {
            "chapter": "chapter",
            "topic":   "topic",
            "marks":   "marks",
            "q_type":  "type",
            "year":    "year",
        }
        conditions = []
        for key, field in field_map.items():
            val = filters.get(key)
            if val is not None:
                conditions.append({field: {"$eq": val}})
        if not conditions:
            return None
        if len(conditions) == 1:
            return conditions[0]
        return {"$and": conditions}

    @staticmethod
    def _unpack(result: dict) -> list[dict]:
        """Flatten ChromaDB query result into list of dicts."""
        out = []
        ids       = result.get("ids",       [[]])[0]
        docs      = result.get("documents", [[]])[0]
        metas     = result.get("metadatas", [[]])[0]
        distances = result.get("distances", [[]])[0]
        for id_, doc, meta, dist in zip(ids, docs, metas, distances):
            out.append({"id": id_, "question": doc, "distance": dist, **meta})
        return out
