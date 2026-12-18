"""审查员：条款级定性判断。

和抽取器的区别：
    抽取器问「合同里写了什么」，输入整份合同，输出字段，要求稳。
    审查员问「这一条有没有问题」，输入一条条款 + 候选法条，输出判断。

为什么只给候选法条、不给全部 98 条：
    给全了模型会自己挑，挑错你也不知道错在哪。
    限定在检索返回的 5 条内，判错了能追到「检索没给对」还是「模型判错了」。
"""

import json
import os
import re
from pathlib import Path

import requests

from ingest import cn2int
from retrieve import get_article, search_law

OLLAMA_BASE = os.getenv("OLLAMA_BASE", "http://localhost:11434")
OLLAMA = f"{OLLAMA_BASE}/api/chat"
MODEL = os.getenv("LLM_MODEL", "qwen2.5:7b")
# 每个条款给模型几条候选法条。环境变量覆盖，方便做检索条数实验。
DEFAULT_K = int(os.getenv("TOP_K", "5"))

CLAUSE_RE = re.compile(
    r"^(?:(第[一二三四五六七八九十百零〇\d]+条)|([一二三四五六七八九十]+、))[\u3000\s]*(.*)$",
    re.S,
)


def _article_no(article: str) -> int | None:
    """把「第七十八条」变成 78。格式不对返回 None。"""
    m = re.match(r"^第([一二三四五六七八九十百零〇\d]+)条$", article.strip())
    if not m:
        return None
    return cn2int(m.group(1))

PROMPT = """你是劳动合同审查员。下面给你一条合同条款，以及可能相关的法律条文。

合同条款：
{clause}

候选法条：
{articles}

请判断这条合同约定是否违反上述任一法条。只能从候选法条里选编号引用，不要引入其他条文。

只输出 JSON：
{{"has_issue": true 或 false 或 null,
  "article": "只填一个法条编号，如「第三十九条」；不要用逗号列多个；没有填 null",
  "severity": "高 或 中 或 低；没有填 null",
  "reason": "为什么有问题，一句话；没有填 null",
  "suggestion": "怎么改，一句话；没有填 null"}}

规则：
1. 条款表述清楚时，必须回答 true（有问题）或 false（没问题），不许填 null。
2. 只有合同条款本身语义不清、读不懂它在讲什么时，才填 null。
3. 不要因为「不太确定法律适用」就填 null，这一栏就是要你给判断。
4. article 只能填**一条**法条编号，不要写成「第七十七条, 第七十八条」这种列表。"""


def split_clauses(text: str) -> list[dict]:
    """按「第X条」或「一、」把合同切成条款。条款标题和正文分开。"""
    clauses, cur = [], None
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        m = CLAUSE_RE.match(line)
        if m:
            if cur:
                clauses.append(cur)
            title = m.group(1) or (m.group(2) or "").rstrip("、")
            cur = {"title": title, "body": line}
        elif cur:
            cur["body"] += "\n" + line
    if cur:
        clauses.append(cur)
    return clauses


def review_clause(clause_text: str, k: int | None = None) -> dict:
    """对一条条款做判断。返回模型给的 JSON，外加检索到的法条编号。"""
    k = DEFAULT_K if k is None else k
    hits = search_law(clause_text, k=k)
    # 不能截断：第 24 条的「不得超过二年」在第二款，截断就丢了关键信息
    articles = "\n\n".join(f"{h['article']} {h['text']}" for h in hits)
    cited = [h["article"] for h in hits]

    resp = requests.post(
        OLLAMA,
        json={
            "model": MODEL,
            "messages": [{"role": "user", "content": PROMPT.format(clause=clause_text, articles=articles)}],
            "format": "json",
            "stream": False,
            "options": {"temperature": 0},
        },
        timeout=600,
    )
    resp.raise_for_status()
    result = json.loads(resp.json()["message"]["content"])
    result["_cited"] = cited

    # 硬校验：条号必须在候选内，且能按条号精确取到原文。
    # 取不到原文的条号不许进报告，宁可丢掉也不输出编造的依据。
    art = result.get("article")
    if not art:
        result["_citation_valid"] = None
    else:
        no = _article_no(art)
        result["_citation_valid"] = bool(
            art in cited and no is not None and get_article(no) is not None
        )
    return result


if __name__ == "__main__":
    import sys
    from pathlib import Path

    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("law/测试合同-01.txt")
    text = path.read_text(encoding="utf-8")
    bad = 0
    for c in split_clauses(text):
        r = review_clause(c["body"])
        flag = r.get("has_issue")
        mark = "!!" if flag is True else ("  " if flag is False else "??")
        valid = r.get("_citation_valid")
        tag = "" if valid is None else ("  [引用有效]" if valid else "  [引用无效]")
        if valid is False:
            bad += 1
        print(f"{mark} {c['title']}  has_issue={flag}  article={r.get('article')}{tag}")
        if flag is True:
            print(f"     {r.get('reason')}")
    print(f"\n引用无效 {bad} 条")
