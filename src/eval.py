"""三层评测。

层一：抽取字段准确率 —— 模型抽的 ContractTerms 和标注逐字段比
层二：法条引用 Hit@k —— 用标注里的 query 原文检索，看标注条号是否在 top-k
层三：风险判定 P / R —— 规则引擎判出的 rule_id 和标注比

注意：层一现在算的是 exact match 准确率，不是 token 级 F1。
      字段全是数字或短字符串，整字段对才算对；以后要细到 token 再改。

跑：python src/eval.py
"""

import json
from pathlib import Path

from extract import extract
from retrieve import search_law
from rules import run_rules
from schema import ContractTerms

ROOT = Path(__file__).resolve().parents[1]
LABELED = ROOT / "data" / "labeled"


def load_labels() -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(LABELED.glob("*.json"))]


def field_accuracy(pred: ContractTerms, gold: dict) -> tuple[int, int, list[tuple[str, object, object]]]:
    """返回 (对了几个, 总共几个, [(字段, 预测值, 标注值)])。"""
    wrong = []
    for k, v in gold.items():
        got = getattr(pred, k, None)
        if got != v:
            wrong.append((k, got, v))
    return len(gold) - len(wrong), len(gold), wrong


def risk_pr(pred_ids: set[str], gold_ids: set[str]) -> dict:
    tp = len(pred_ids & gold_ids)
    fp = len(pred_ids - gold_ids)
    fn = len(gold_ids - pred_ids)
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "p": p, "r": r, "f1": f}


def citation_eval(labels: list[dict]) -> dict:
    """层二：每条标注风险用 query 检索，看标注的条号有没有进 top-1 / top-3。"""
    hit1 = hit3 = total = 0
    for label in labels:
        for r in label["risks"]:
            if "query" not in r:
                continue
            total += 1
            nos = [x["article_no"] for x in search_law(r["query"], k=3)]
            if r["article_no"] == nos[0]:
                hit1 += 1
            if r["article_no"] in nos:
                hit3 += 1
    return {"total": total, "hit1": hit1, "hit3": hit3}


def qualitative_eval(labels: list[dict]) -> dict:
    """只对标注了 qualitative_risks 的合同跑模型审查，按条号算 P/R。"""
    from reviewer import review_clause, split_clauses

    tp = fp = fn = 0
    for label in labels:
        gold = {r["article"] for r in label.get("qualitative_risks", [])}
        if not gold:
            continue
        text = (ROOT / label["file"]).read_text(encoding="utf-8")
        pred = set()
        for c in split_clauses(text):
            r = review_clause(c["body"])
            if r.get("has_issue") is True and r.get("article"):
                pred.add(r["article"])
        tp += len(pred & gold)
        fp += len(pred - gold)
        fn += len(gold - pred)
        print(f"    定性: 漏={sorted(gold - pred)} 多={sorted(pred - gold)}")
    return {"tp": tp, "fp": fp, "fn": fn}


def main() -> None:
    labels = load_labels()
    total_correct = total_fields = 0
    all_tp = all_fp = all_fn = 0

    for label in labels:
        text = (ROOT / label["file"]).read_text(encoding="utf-8")
        pred, _ = extract(text)

        c, n, wrong = field_accuracy(pred, label["terms"])
        total_correct += c
        total_fields += n
        if wrong:
            print(f"    字段错: {wrong}")

        # 只把 hit 算作风险预测。unknown 是「判不了」，不是「判违规」，
        # 计进 P/R 会把信息不足算成误报。
        pred_ids = {v.rule_id for v in run_rules(pred) if v.status == "hit"}
        gold_ids = {r["rule_id"] for r in label["risks"]}
        pr = risk_pr(pred_ids, gold_ids)
        all_tp += pr["tp"]
        all_fp += pr["fp"]
        all_fn += pr["fn"]

        print(f"{label['file']}: 字段 {c}/{n}  "
              f"风险 P={pr['p']:.2f} R={pr['r']:.2f}  "
              f"漏={sorted(gold_ids - pred_ids)} 多={sorted(pred_ids - gold_ids)}")

    print(f"\n层一 字段准确率: {total_correct}/{total_fields} = {total_correct/total_fields:.2f}")
    p = all_tp / (all_tp + all_fp) if all_tp + all_fp else 0.0
    r = all_tp / (all_tp + all_fn) if all_tp + all_fn else 0.0
    print(f"层三 规则风险 P={p:.2f} R={r:.2f}  (TP={all_tp} FP={all_fp} FN={all_fn})")

    q = qualitative_eval(labels)
    qp = q["tp"] / (q["tp"] + q["fp"]) if q["tp"] + q["fp"] else 0.0
    qr = q["tp"] / (q["tp"] + q["fn"]) if q["tp"] + q["fn"] else 0.0
    if q["tp"] + q["fp"] + q["fn"]:
        print(f"层三 定性风险 P={qp:.2f} R={qr:.2f}  (TP={q['tp']} FP={q['fp']} FN={q['fn']})")
    else:
        print("层三 定性风险 无标注，跳过")

    ce = citation_eval(labels)
    if ce["total"]:
        print(f"层二 法条引用 Hit@1={ce['hit1']}/{ce['total']}={ce['hit1']/ce['total']:.2f} "
              f"Hit@3={ce['hit3']}/{ce['total']}={ce['hit3']/ce['total']:.2f}")
    else:
        print("层二 没有标注 query，跳过")


if __name__ == "__main__":
    main()
