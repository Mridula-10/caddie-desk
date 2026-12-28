"""Step 6: turn every chunk into a 384-number vector.

Usage:
    python -m src.embed           # embed chunks that have no vector yet
    python -m src.embed --all     # re-embed everything (for experiments)
"""
import sys

from sentence_transformers import SentenceTransformer

from src.config import EMBED_MODEL
from src.db import connect

QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
_model = None


def model():
    """Load the model once (about 130 MB, downloaded the first time)."""
    global _model
    if _model is None:
        _model = SentenceTransformer(EMBED_MODEL)
    return _model


def embed_passages(texts):
    """Chunks: NO prefix. Many at once (batching makes it fast)."""
    return model().encode(texts, batch_size=64, normalize_embeddings=True,
                          show_progress_bar=True)


def embed_query(question, prefix=True):
    """Questions: WITH the BGE query prefix (prefix=False only for the experiment)."""
    text = QUERY_PREFIX + question if prefix else question
    return model().encode(text, normalize_embeddings=True)


def build_embed_text(course_name, doc_type, heading_path, text):
    """What we EMBED (labelled) is different from what we SHOW (plain text)."""
    return f"{course_name} — {doc_type.replace('_', ' ')} — {heading_path}\n\n{text}"


def main():
    with connect() as conn, conn.cursor() as cur:
        if "--all" in sys.argv:
            cur.execute("UPDATE chunk SET embedding = NULL")
        cur.execute("""SELECT ch.chunk_id, c.name, ch.doc_type, ch.heading_path, ch.text
                       FROM chunk ch JOIN course c USING (course_id)
                       WHERE ch.embedding IS NULL
                       ORDER BY ch.chunk_id""")
        rows = cur.fetchall()
        if not rows:
            print("nothing to embed")
            return
        texts = [build_embed_text(name, dt, hp, txt) for _, name, dt, hp, txt in rows]
        vectors = embed_passages(texts)
        cur.executemany("UPDATE chunk SET embedding = %s WHERE chunk_id = %s",
                        [(vec, row[0]) for vec, row in zip(vectors, rows)])
        conn.commit()
    print(f"embedded {len(rows)} chunks")


if __name__ == "__main__":
    main()