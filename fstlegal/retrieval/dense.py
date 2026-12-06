"""Dense (embedding) search with exact cosine similarity (Decision D-004).

Embeddings come from any server with an OpenAI-compatible ``/v1/embeddings``
endpoint, such as ``llama-server --embedding``. Vectors are cached in a ``.npz``
file tied to the corpus hash and the model name, so they are recomputed only
when either changes.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

import httpx
import numpy as np

from .store import ChunkHit, Corpus


class Embedder(Protocol):
    name: str

    def embed(self, texts: list[str]) -> np.ndarray: ...


class HttpEmbedder:
    """Client for an OpenAI-compatible embeddings endpoint."""

    def __init__(self, base_url: str, name: str, batch_size: int = 16,
                 query_prefix: str = "", timeout: float = 300):
        self.base_url = base_url.rstrip("/")
        self.name = name
        self.batch_size = batch_size
        self.query_prefix = query_prefix
        self.client = httpx.Client(timeout=timeout)

    def embed(self, texts: list[str]) -> np.ndarray:
        out = []
        for i in range(0, len(texts), self.batch_size):
            batch = texts[i:i + self.batch_size]
            r = self.client.post(f"{self.base_url}/v1/embeddings",
                                 json={"input": batch, "model": self.name})
            r.raise_for_status()
            data = sorted(r.json()["data"], key=lambda d: d["index"])
            out.extend(d["embedding"] for d in data)
        return _normalize(np.asarray(out, dtype=np.float32))

    def embed_query(self, text: str) -> np.ndarray:
        return self.embed([self.query_prefix + text])[0]


def _normalize(v: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.maximum(norms, 1e-12)


# Qwen3-Embedding is trained with an instruction in front of each query (not of
# the documents); its model card reports 1-5% lower retrieval scores without one.
QWEN3_QUERY_PREFIX = ("Instruct: Given a legal question from a Pakistani service law "
                      "case, retrieve statute provisions and judgment passages that "
                      "answer it\nQuery:")

# Part of the cache name: bump when what is embedded changes
EMBED_SCHEME = "ctx2"
# Longest text sent for one chunk. Badly scanned judgments run to under 2 characters
# per token (one 21.6k-character chunk was 13.5k tokens), and the server refuses
# anything over its 8k-token slot. 8,000 characters stays under that; it cuts 0.1%
# of chunks, and only what is embedded, not the stored text.
EMBED_CHARS = 8000


def embedding_text(corpus: Corpus, chunk: dict) -> str:
    """What is embedded for a chunk. A judgment passage rarely says which case it
    is from or what the case is about, so its title and keywords go in front
    (statute chunks already start with their act and unit). The stored text,
    which is what the model reads, is unchanged."""
    if chunk["kind"] != "judgment":
        return chunk["text"][:EMBED_CHARS]
    j = corpus.judgment(chunk["source_id"])
    if not j:
        return chunk["text"][:EMBED_CHARS]
    head = f"{j['title']}. Subject: {', '.join(j['keywords'])}.\n\n"
    return (head + chunk["text"])[:EMBED_CHARS]


class VectorIndex:
    def __init__(self, ids: list[str], vectors: np.ndarray, meta: list[dict]):
        self.ids = ids
        self.vectors = vectors
        self.meta = meta

    @classmethod
    def build(cls, corpus: Corpus, embedder: Embedder, cache_dir: Path,
              collections: tuple[str, ...] | None = None) -> VectorIndex:
        """Embed every chunk, or only statutes and the judgments of ``collections``
        (embedding all 135k judgment chunks takes hours on one laptop GPU)."""
        safe = embedder.name.replace("/", "_").replace(":", "_")
        part = f"_{'-'.join(collections)}" if collections else ""
        path = cache_dir / (f"vectors_{safe}_{corpus.content_hash[:12]}_{EMBED_SCHEME}"
                            f"{part}.npz")
        chunks = corpus.chunks()
        if collections:
            keep = {j for c in collections for j in corpus.judgment_ids(c)}
            chunks = [c for c in chunks if c["kind"] != "judgment" or c["source_id"] in keep]
        if path.exists():
            data = np.load(path, allow_pickle=False)
            vectors = data["vectors"]
            ids = list(data["ids"])
        else:
            ids = [c["id"] for c in chunks]
            vectors = embedder.embed([embedding_text(corpus, c) for c in chunks])
            cache_dir.mkdir(parents=True, exist_ok=True)
            np.savez(path, ids=np.array(ids), vectors=vectors)
        by_id = {c["id"]: c for c in chunks}
        return cls(ids, vectors, [by_id[i] for i in ids])

    def search(self, query_vector: np.ndarray, k: int = 20, kind: str | None = None,
               exclude_sources: set[str] | None = None,
               allowed_sources: set[str] | None = None) -> list[ChunkHit]:
        """``allowed_sources``, if given, limits judgment chunks to those judgments."""
        scores = self.vectors @ query_vector
        hits = []
        for i in np.argsort(-scores):
            m = self.meta[i]
            if kind and m["kind"] != kind:
                continue
            if exclude_sources and m["source_id"] in exclude_sources:
                continue
            if (allowed_sources is not None and m["kind"] == "judgment"
                    and m["source_id"] not in allowed_sources):
                continue
            hits.append(ChunkHit(m["id"], m["kind"], m["source_id"], m["text"],
                                 float(scores[i]), m["para_from"], m["para_to"]))
            if len(hits) == k:
                break
        return hits
