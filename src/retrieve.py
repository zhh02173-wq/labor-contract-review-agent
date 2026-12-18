"""法条检索：款级索引找，条级返回。

为什么分两级：
    检索要细 —— 一条法条里的子项必须能单独命中，否则被主题稀释。
    引用要粗 —— 报告写「违反第二十六条」，附的必须是整条原文，不能只给半句。

所以：拿 k 个款级 chunk 去搜，去重成条号，再按条号取整条。
"""

import json
import os
from pathlib import Path

import chromadb
import requests

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "chroma"
DATA = ROOT / "data" / "laws.jsonl"

OLLAMA_BASE = os.getenv("OLLAMA_BASE", "http://localhost:11434")
OLLAMA = f"{OLLAMA_BASE}/api/embed"
MODEL = os.getenv("EMBED_MODEL", "qwen3-embedding:0.6b")
COLLECTION = "laws_clause"

_LAWS: dict[int, dict] | None = None


def _embed(text: str) -> list[list[float]]:
    resp = requests.post(OLLAMA, json={"model": MODEL, "input": text}, timeout=120)
    resp.raise_for_status()
    return resp.json()["embeddings"]


def _laws() -> dict[int, dict]:
    """98 条法条全量载入内存。数据量小，比反复查库快。"""
    global _LAWS
    if _LAWS is None:
        recs = [json.loads(l) for l in DATA.read_text(encoding="utf-8").splitlines() if l.strip()]
        _LAWS = {r["article_no"]: r for r in recs}
    return _LAWS


def _collection():
    return chromadb.PersistentClient(path=str(DB)).get_collection(COLLECTION)


def search_law(query: str, k: int = 5) -> list[dict]:
    """给一句合同条款，返回去重后的条文（整条原文）。

    内部取 k*2 个 chunk：同一条法条的多个款可能同时命中，去重后要够数。
    """
    res = _collection().query(query_embeddings=_embed(query), n_results=k * 2)
    laws = _laws()
    out, seen = [], set()
    for cid, dist in zip(res["ids"][0], res["distances"][0]):
        no = int(cid.split("_")[1])
        if no in seen:
            continue
        seen.add(no)
        r = laws[no]
        out.append({"article_no": no, "article": r["article"],
                    "text": r["text"], "distance": dist})
        if len(out) >= k:
            break
    return out


def get_article(article_no: int) -> str | None:
    """按条号精确取原文。取不到返回 None —— 报告里不许出现取不到的条文。"""
    r = _laws().get(article_no)
    return r["text"] if r else None


if __name__ == "__main__":
    for item in search_law("用人单位免除自己的法定责任、排除劳动者权利", k=3):
        print(f"{item['article']}  距离={item['distance']:.4f}")
        print(f"  {item['text'][:50]}")
