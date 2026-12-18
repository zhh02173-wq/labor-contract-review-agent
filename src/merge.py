"""合并两路结果：规则引擎 + 模型审查。

为什么两路都留：它们错的地方不一样。

    规则引擎：只会算错规则，不会瞎判。但它只覆盖能写成代码的条款。
    审查员：  能发现规则覆盖不到的定性条款，但会瞎判（比如把「工资相同」判成「低于」）。

同一法条两边结论相反时，谁都不信，标「待复核」——那正是模型在算数字的地方。
"""

from checks import find_missing
from rules import RULES
from schema import ContractTerms, Violation

# rule_id → 合同条款里的关键词。用来找「原文片段」那一栏。
# 找不到就留 None，报告写「未定位到原文」，不要编。
RULE_KEYWORDS = {
    "probation_over_limit": ["试用期"],
    "probation_more_than_once": ["试用期"],
    "probation_salary_too_low": ["试用期工资"],
    "non_compete_over_2y": ["竞业限制", "竞业"],
    "non_compete_no_fee": ["竞业限制", "竞业"],
    "illegal_penalty": ["违约金"],
    "service_penalty_over_training": ["服务期", "培训"],
    "dispatch_term_under_2y": ["劳务派遣", "派遣"],
    "part_time_over_hours": ["小时"],
    "part_time_pay_cycle": ["结算"],
}


def find_evidence(rule_id: str, clauses: list[dict]) -> str | None:
    """按 rule_id 对应的关键词，在合同条款里找原文片段。"""
    keywords = RULE_KEYWORDS.get(rule_id, [])
    for clause in clauses:
        if any(k in clause["body"] for k in keywords):
            return clause["body"]
    return None


def run_all_rules(terms: ContractTerms) -> list[Violation]:
    """跑全部规则，保留 pass。合并时需要知道「规则判过且判合规」这件事。"""
    out = []
    for rule in RULES:
        v = rule(terms)
        if v is not None:
            out.append(v)
    return out


def merge(terms: ContractTerms, reviews: list[dict], clauses: list[dict] | None = None) -> dict:
    """reviews 每项形如 {"clause": 条标题, "body": 原文, "result": 模型 JSON}。

    clauses 传了就顺手给规则命中的每条填原文片段（evidence）。
    """
    rule_all = run_all_rules(terms)

    rule_by_article: dict[str, list[Violation]] = {}
    for v in rule_all:
        if v.article:
            rule_by_article.setdefault(v.article, []).append(v)

    review_by_article: dict[str, list[dict]] = {}
    for item in reviews:
        art = item["result"].get("article")
        if art:
            review_by_article.setdefault(art, []).append(item)

    conflicts = []
    for art in sorted(set(rule_by_article) & set(review_by_article)):
        rule_says_bad = any(v.status == "hit" for v in rule_by_article[art])
        review_says_bad = any(i["result"].get("has_issue") is True for i in review_by_article[art])
        if rule_says_bad != review_says_bad:
            conflicts.append({
                "article": art,
                "rule": [v.status for v in rule_by_article[art]],
                "review": [i["result"].get("reason") for i in review_by_article[art]],
            })

    rule_hits = [v for v in rule_all if v.status == "hit"]
    if clauses:
        for v in rule_hits:
            if not v.evidence:
                v.evidence = find_evidence(v.rule_id, clauses)

    covered = {v.article for v in rule_hits}
    conflicted = {c["article"] for c in conflicts}

    # 规则已经判过的法条、以及进入冲突列表的法条，都不要再单列。
    # _citation_valid 不为 True 的（条号取不到原文 / 不在候选里）直接丢，
    # 宁可少一条也不输出编造的依据。
    review_hits = [
        i for i in reviews
        if i["result"].get("has_issue") is True
        and i["result"].get("_citation_valid") is True
        and i["result"].get("article") not in covered
        and i["result"].get("article") not in conflicted
    ]

    return {
        "missing": find_missing(terms),
        "rule_hits": rule_hits,
        "review_hits": review_hits,
        "conflicts": conflicts,
    }
