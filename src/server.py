"""Web 入口：FastAPI + 单页 HTML。

断网可用：页面不引用任何外部 CDN、字体、图片。
模型调用是同步的，所以路由用 def（FastAPI 会在线程池里跑），不用 async。

补充信息流程：
    1. 抽取字段后，缺必填项 → 返回 need_info，不往下判
    2. 用户填完 → 带着 answers 再请求，写入 ContractTerms 后继续
    3. 用户跳过 → skip=1，照常出报告，缺项仍在「必须补充的信息」里

跑：python src/server.py
然后打开 http://127.0.0.1:8000
"""

import json
import os
import re
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, File, Form, Response, UploadFile
from fastapi.responses import HTMLResponse

from checks import REQUIRED, missing_fields
from extract import extract
from ingest import cn2int
from merge import merge
from retrieve import get_article
from reviewer import review_clause, split_clauses
from schema import ContractTerms

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "web" / "index.html"

app = FastAPI(title="劳动合同审查")


def _json(payload: dict) -> Response:
    """显式声明 charset，浏览器、curl、PowerShell 都能正确读中文。"""
    return Response(
        content=json.dumps(payload, ensure_ascii=False),
        media_type="application/json; charset=utf-8",
    )


def _article_no(article: str) -> int | None:
    """「第十九条」→ 19。格式不对返回 None。"""
    m = re.match(r"^第([一二三四五六七八九十百零〇\d]+)条$", (article or "").strip())
    if not m:
        return None
    return cn2int(m.group(1))


def _law_text(article: str) -> str | None:
    """按条号取法条原文，取不到返回 None。"""
    no = _article_no(article)
    if no is None:
        return None
    return get_article(no)


ARTICLE_REF_RE = re.compile(r"第[一二三四五六七八九十百零〇\d]+条")


def _referenced_articles(law_text: str, self_article: str) -> list[dict]:
    """从法条原文里找出被引用的其他条号，并取回它们的原文。

    例：第二十五条写「除本法第二十二条和第二十三条规定的情形外…」，
    这里把第二十二条、第二十三条的原文一起带出来。
    只展开一层引用，避免无限递归。
    """
    if not law_text:
        return []
    out = []
    seen = {self_article}
    for match in ARTICLE_REF_RE.finditer(law_text):
        label = match.group(0)
        if label in seen:
            continue
        seen.add(label)
        no = _article_no(label)
        if no is None:
            continue
        text = get_article(no)
        if text:
            out.append({"article": label, "text": text})
    return out


def _apply_answers(terms: ContractTerms, answers: dict) -> ContractTerms:
    """把用户补充的字段写进 ContractTerms。只认必填清单里的字段。"""
    if not answers:
        return terms
    data = asdict(terms)
    for field, value in answers.items():
        if field not in REQUIRED or value is None or str(value).strip() == "":
            continue
        if field == "duration_months":
            data[field] = int(float(value))
        elif field == "monthly_salary":
            data[field] = float(value)
        elif field == "work_location":
            data[field] = str(value)
    return ContractTerms(**data)


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return INDEX.read_text(encoding="utf-8")


@app.post("/api/review")
def review(
    text: str = Form(""),
    file: UploadFile | None = File(None),
    answers: str = Form(""),
    skip: str = Form(""),
) -> Response:
    if file is not None:
        content = file.file.read().decode("utf-8", errors="ignore")
        if content.strip():
            text = content

    if not text.strip():
        return _json({"error": "请粘贴合同文本，或上传 UTF-8 编码的 .txt 文件"})

    terms, _ = extract(text)

    parsed = {}
    if answers.strip():
        try:
            parsed = json.loads(answers)
        except json.JSONDecodeError:
            return _json({"error": "补充信息格式不对，请重试"})

    terms = _apply_answers(terms, parsed)

    missing = missing_fields(terms)
    if missing and skip != "1":
        return _json({
            "need_info": True,
            "missing_fields": missing,
            "missing_labels": {f: REQUIRED[f] for f in missing},
            "message": "以下信息缺失会影响判定，请补充后继续；也可以跳过，照常出报告",
        })

    clauses = split_clauses(text)
    reviews = [
        {"clause": c["title"], "body": c["body"], "result": review_clause(c["body"])}
        for c in clauses
    ]
    out = merge(terms, reviews, clauses)

    rule_hits = []
    for v in out["rule_hits"]:
        item = asdict(v)
        law_text = _law_text(v.article)
        item["law_text"] = law_text
        item["law_refs"] = _referenced_articles(law_text, v.article or "")
        rule_hits.append(item)

    review_hits = []
    for item in out["review_hits"]:
        entry = dict(item)
        law_text = _law_text(item["result"].get("article"))
        entry["law_text"] = law_text
        entry["law_refs"] = _referenced_articles(law_text, item["result"].get("article") or "")
        review_hits.append(entry)

    return _json({
        "missing": out["missing"],
        "rule_hits": rule_hits,
        "review_hits": review_hits,
        "conflicts": out["conflicts"],
    })


if __name__ == "__main__":
    import uvicorn

    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run(app, host=host, port=port, reload=False)
