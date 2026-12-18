"""建检索索引：按「款」切，一个自然段一个向量。

为什么不按条：
    第 26 条有三个子项，整条压成一个向量时主题是「合同无效」，
    「免除法定责任」这个子项被稀释，查不到。按款切后它能单独命中，
    距离从 0.35 降到 0.14。

    但引用时仍然按条取整条原文 —— 检索用细粒度，引用用粗粒度，
    两种粒度各管一头，不是二选一。

跑：python src/build_index.py
前置：ollama 在跑，且已 pull qwen3-embedding:0.6b
"""

import json
import os
from pathlib import Path

import chromadb
import requests

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "laws.jsonl"
DB = ROOT / "data" / "chroma"

OLLAMA_BASE = os.getenv("OLLAMA_BASE", "http://localhost:11434")
OLLAMA = f"{OLLAMA_BASE}/api/embed"
MODEL = os.getenv("EMBED_MODEL", "qwen3-embedding:0.6b")
COLLECTION = "laws_clause"


def embed(texts: list[str]) -> list[list[float]]:
    resp = requests.post(OLLAMA, json={"model": MODEL, "input": texts}, timeout=600)
    resp.raise_for_status()
    return resp.json()["embeddings"]


def split_chunks(recs: list[dict]) -> list[dict]:
    """一条法条 → 若干个上下文增强的 chunk。

    每个款都带上条首句。不然「（二）严重违反用人单位的规章制度的；」
    这十几个字单看不知道在讲什么，检索必然失手。
    """
    chunks = []
    for r in recs:
        paras = [p.strip() for p in r["text"].split("\n") if p.strip()]
        if not paras:
            continue
        head = paras[0]
        for i, para in enumerate(paras):
            body = para if para == head else f"{head} {para}"
            chunks.append({
                "id": f"{r['law']}_{r['article_no']}_{i}",
                "article_no": r["article_no"],
                "doc": f"{r['article']} {body}",
            })
    return chunks


def main() -> None:
    recs = [json.loads(l) for l in DATA.read_text(encoding="utf-8").splitlines() if l.strip()]
    chunks = split_chunks(recs)

    client = chromadb.PersistentClient(path=str(DB))
    for name in ("laws", "laws_clause"):        # 旧索引清掉，避免两套混用
        try:
            client.delete_collection(name)
        except Exception:
            pass

    col = client.create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})
    vectors = embed([c["doc"] for c in chunks])
    if len(vectors) != len(chunks):
        raise SystemExit(f"向量数 {len(vectors)} 与 chunk 数 {len(chunks)} 对不上")

    col.upsert(ids=[c["id"] for c in chunks],
               documents=[c["doc"] for c in chunks],
               embeddings=vectors,
               metadatas=[{"article_no": c["article_no"]} for c in chunks])

    print(f"条款 {len(recs)} 条 → chunk {len(chunks)} 个，维度 {len(vectors[0])}")
    print(f"集合 {COLLECTION} 现有 {col.count()} 条")


if __name__ == "__main__":
    main()
