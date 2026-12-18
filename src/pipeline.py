"""端到端：合同文本 → 字段 → 规则 → 条款审查 → 合并输出。

跑：python src/pipeline.py law/测试合同-02.txt
"""

import sys
from pathlib import Path

from extract import extract
from merge import merge
from reviewer import review_clause, split_clauses

PATH = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("law/测试合同-01.txt")

text = PATH.read_text(encoding="utf-8")
terms, _ = extract(text)

clauses = split_clauses(text)
reviews = []
for c in clauses:
    reviews.append({"clause": c["title"], "body": c["body"], "result": review_clause(c["body"])})

out = merge(terms, reviews, clauses)

if out["missing"]:
    print("【必须补充的信息】")
    for name in out["missing"]:
        print(f"  - {name}")
    print()

print(f"【规则引擎判定】{len(out['rule_hits'])} 条")
for v in out["rule_hits"]:
    print(f"  [{v.severity}] {v.article}  {v.rule_id}")
    if v.evidence:
        print(f"        原文：{v.evidence[:80]}")
    print(f"        {v.suggestion}")

print(f"\n【模型审查判定】{len(out['review_hits'])} 条")
for item in out["review_hits"]:
    r = item["result"]
    print(f"  [{r.get('severity')}] {r.get('article')}  {item['clause']}")
    print(f"        原文：{item['body'][:80]}")
    print(f"        {r.get('reason')}")
    if r.get("suggestion"):
        print(f"        建议：{r.get('suggestion')}")

if out["conflicts"]:
    print(f"\n【结论冲突，待人工复核】{len(out['conflicts'])} 条")
    for c in out["conflicts"]:
        print(f"  {c['article']}  规则={c['rule']}  模型={c['review']}")

print("\n本报告由系统自动生成，仅供参考，不构成法律意见。")
