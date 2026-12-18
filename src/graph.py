"""LangGraph 编排：把流水线串成图。

节点就是现有函数，不重写逻辑：
    extract  模型抽字段
    check    必填检查
    rules    规则引擎（含 unknown）
    review   模型逐条审查 + 合并
    human    冲突或 unknown 时挂起等人确认（interrupt）
    report   组装报告

state 里只存 dict，不存 ContractTerms / Violation 对象：
    checkpoint 用 msgpack 序列化，自定义类会报「未注册类型」。
    对象在节点里临时还原，不进 checkpoint。

断点续跑靠 SQLite checkpointer：
    python src/graph.py <合同> <thread_id> run     走到挂起就停
    python src/graph.py <合同> <thread_id> resume  从断点继续
"""

import dataclasses
import sqlite3
import sys
from pathlib import Path
from typing import TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from checks import find_missing
from extract import extract
from merge import merge
from reviewer import review_clause, split_clauses
from rules import RULES
from schema import ContractTerms

DB = Path(__file__).resolve().parents[1] / "data" / "checkpoints.db"


class State(TypedDict, total=False):
    text: str
    terms: dict
    missing: list
    rule_hits: list
    unknown: list
    review_hits: list
    conflicts: list
    decision: str
    report: str


def _terms(state: State) -> ContractTerms:
    return ContractTerms(**state["terms"])


def extract_node(state: State) -> dict:
    terms, _ = extract(state["text"])
    return {"terms": dataclasses.asdict(terms)}


def check_node(state: State) -> dict:
    return {"missing": find_missing(_terms(state))}


def rules_node(state: State) -> dict:
    terms = _terms(state)
    clauses = split_clauses(state["text"])
    results = [r(terms) for r in RULES]
    results = [v for v in results if v is not None]

    # 规则只拿到字段值，原文片段要按 rule_id 的关键词回合同里找
    from merge import find_evidence
    for v in results:
        if v.status == "hit" and not v.evidence:
            v.evidence = find_evidence(v.rule_id, clauses)

    hits = [dataclasses.asdict(v) for v in results if v.status == "hit"]
    unknown = [dataclasses.asdict(v) for v in results if v.status == "unknown"]
    return {"rule_hits": hits, "unknown": unknown}


def review_node(state: State) -> dict:
    clauses = split_clauses(state["text"])
    reviews = [
        {"clause": c["title"], "body": c["body"], "result": review_clause(c["body"])}
        for c in clauses
    ]
    out = merge(_terms(state), reviews, clauses)
    return {"review_hits": out["review_hits"], "conflicts": out["conflicts"]}


def route_after_review(state: State) -> str:
    """有冲突，或者规则报 unknown（信息不够判不了），就挂起等人工。"""
    if state.get("conflicts") or state.get("unknown"):
        return "human"
    return "report"


def human_node(state: State) -> dict:
    """interrupt 让图在这里停住，状态存进 SQLite，等 resume 再继续。"""
    answer = interrupt({
        "question": "存在冲突或无法判定的项，请确认后继续出报告",
        "conflicts": state.get("conflicts", []),
        "unknown": [u["rule_id"] for u in state.get("unknown", [])],
    })
    return {"decision": str(answer)}


def report_node(state: State) -> dict:
    lines = []
    if state.get("missing"):
        lines.append("【必须补充的信息】")
        lines += [f"  - {m}" for m in state["missing"]]

    lines.append(f"【规则引擎判定】{len(state.get('rule_hits', []))} 条")
    for v in state.get("rule_hits", []):
        lines.append(f"  [{v.get('severity')}] {v.get('article')}  {v.get('rule_id')}")
        if v.get("evidence"):
            lines.append(f"        原文：{v['evidence'][:80]}")
        lines.append(f"        {v.get('suggestion')}")

    if state.get("unknown"):
        lines.append(f"【判不了（信息不足）】{len(state['unknown'])} 条")
        for v in state["unknown"]:
            lines.append(f"  {v.get('article')}  {v.get('rule_id')}")
            lines.append(f"        {v.get('suggestion')}")

    lines.append(f"【模型审查判定】{len(state.get('review_hits', []))} 条")
    for item in state.get("review_hits", []):
        r = item["result"]
        lines.append(f"  [{r.get('severity')}] {r.get('article')}  {item['clause']}")
        lines.append(f"        原文：{item['body'][:80]}")
        lines.append(f"        {r.get('reason')}")
        if r.get("suggestion"):
            lines.append(f"        建议：{r.get('suggestion')}")

    if state.get("conflicts"):
        lines.append(f"【冲突已人工确认】{state.get('decision')}")

    lines.append("本报告由系统自动生成，仅供参考，不构成法律意见。")
    return {"report": "\n".join(lines)}


def build_graph():
    builder = StateGraph(State)
    builder.add_node("extract", extract_node)
    builder.add_node("check", check_node)
    builder.add_node("rules", rules_node)
    builder.add_node("review", review_node)
    builder.add_node("human", human_node)
    builder.add_node("report", report_node)

    builder.add_edge(START, "extract")
    builder.add_edge("extract", "check")
    builder.add_edge("check", "rules")
    builder.add_edge("rules", "review")
    builder.add_conditional_edges("review", route_after_review, {"human": "human", "report": "report"})
    builder.add_edge("human", "report")
    builder.add_edge("report", END)

    conn = sqlite3.connect(str(DB), check_same_thread=False)
    return builder.compile(checkpointer=SqliteSaver(conn))


if __name__ == "__main__":
    mode = sys.argv[3] if len(sys.argv) > 3 else "run"

    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("law/测试合同-02.txt")
    thread_id = sys.argv[2] if len(sys.argv) > 2 else "demo-1"

    graph = build_graph()
    config = {"configurable": {"thread_id": thread_id}}

    if mode == "resume":
        state = graph.invoke(Command(resume="确认，继续出报告"), config)
    else:
        text = path.read_text(encoding="utf-8")
        state = graph.invoke({"text": text}, config)

    if "__interrupt__" in state:
        print("=== 已挂起，等待 resume ===")
        print(state["__interrupt__"])
    else:
        print(state["report"])
