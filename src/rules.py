"""规则引擎的第一条规则：试用期上限。

"""

from __future__ import annotations

from decimal import Decimal

from schema import ContractTerms, Violation

RULE_ID = "probation_over_limit"
ARTICLE = "第十九条"


def probation_limit(terms: ContractTerms) -> int | None:
    """算试用期上限（月）。返回 None 表示字段缺，判不了。

    第十九条第一款的三档：
        期限 < 3 个月              → 不得约定试用期，上限 0
        3 <= 期限 < 12 个月        → 1 个月
        12 <= 期限 < 36 个月       → 2 个月
        期限 >= 36 个月            → 6 个月
    无固定期限的，上限 6 个月。
    """
    if terms.contract_type == "无固定期限":
        return 6

    m = terms.duration_months
    if m is None:
        return None
    if m < 3:
        return 0
    if m < 12:
        return 1
    if m < 36:
        return 2
    return 6


def check_probation_limit(terms: ContractTerms) -> Violation:
    """判试用期有没有超上限。"""
    limit = probation_limit(terms)

    if limit is None:
        return Violation(
            rule_id=RULE_ID,
            status="unknown",
            article=ARTICLE,
            suggestion="合同期限缺失，无法判断试用期是否合规，请补充合同期限",
        )

    actual = terms.probation_months
    if actual is None:
        return Violation(
            rule_id=RULE_ID,
            status="unknown",
            article=ARTICLE,
            suggestion="未读取到试用期约定，请确认合同中是否有试用期条款",
        )

    if actual > limit:
        return Violation(
            rule_id=RULE_ID,
            status="hit",
            article=ARTICLE,
            severity="高" if limit == 0 else "中",
            expected=f"期限对应的试用期上限为 {limit} 个月",
            actual=f"合同约定试用期 {actual} 个月",
            suggestion=(
                "该期限下不得约定试用期，请删除试用期条款"
                if limit == 0
                else f"试用期改为不超过 {limit} 个月"
            ),
        )

    return Violation(rule_id=RULE_ID, status="pass", article=ARTICLE)


def check_probation_once(terms: ContractTerms) -> Violation:
    """第十九条第二款：同一用人单位与同一劳动者只能约定一次试用期。"""
    rid = "probation_more_than_once"
    if terms.probation_count is None:
        # 没读到约定次数就不判这条。报 unknown 会把报告塞满噪音。
        return None

    if terms.probation_count > 1:
        return Violation(
            rule_id=rid,
            status="hit",
            article="第十九条",
            severity="中",
            expected="同一用人单位与同一劳动者只能约定一次试用期",
            actual=f"合同中出现 {terms.probation_count} 次试用期约定",
            suggestion="删除重复的试用期约定，只保留一次",
        )
    return Violation(rule_id=rid, status="pass", article="第十九条")


def check_probation_salary(terms: ContractTerms) -> Violation:
    """第二十条：试用期工资不得低于约定工资的 80%。

    只判 80% 这一半。原文还有「不低于同岗位最低档工资」「不低于当地最低工资」
    两个条件，需要合同外的数据，这里判不了，结论里要写清楚。
    """
    rid = "probation_salary_too_low"
    ms, ps = terms.monthly_salary, terms.probation_salary

    if ms is None and ps is None:
        # 两个工资都没读到，说明本来就没约定工资条款，不判这条
        return None
    if ms is None or ps is None:
        return Violation(rule_id=rid, status="unknown", article="第二十条",
                         suggestion="只读到其中一个工资，无法校验试用期工资比例")

    if ms <= 0:
        return Violation(rule_id=rid, status="unknown", article="第二十条",
                         suggestion="约定工资异常（不大于 0），无法校验比例")

    # 用 Decimal 比较，避免 0.8 的浮点误差
    floor = Decimal(str(ms)) * Decimal("0.8")
    if Decimal(str(ps)) < floor:
        return Violation(
            rule_id=rid,
            status="hit",
            article="第二十条",
            severity="中",
            expected=f"试用期工资不低于 {floor:.2f} 元（约定工资的 80%）",
            actual=f"合同约定试用期工资 {ps} 元",
            suggestion=f"试用期工资调整为不低于 {floor:.2f} 元",
        )
    return Violation(rule_id=rid, status="pass", article="第二十条")


def check_non_compete_term(terms: ContractTerms) -> Violation:
    """第二十四条：竞业限制期限不得超过二年。

    没约定竞业限制是合规的（不约定不违法），所以字段为空算 pass，不算 unknown。
    这一点和试用期不同：试用期字段缺失是「判不了」，竞业缺失是「本来就没这项义务」。
    """
    rid = "non_compete_over_2y"
    months = terms.non_compete_months
    if months is None:
        return Violation(rule_id=rid, status="pass", article="第二十四条")

    if months > 24:
        return Violation(
            rule_id=rid,
            status="hit",
            article="第二十四条",
            severity="中",
            expected="竞业限制期限不超过 24 个月",
            actual=f"合同约定竞业限制 {months} 个月",
            suggestion="竞业限制期限调整为不超过 24 个月",
        )
    return Violation(rule_id=rid, status="pass", article="第二十四条")


def check_dispatch_term(terms: ContractTerms) -> Violation | None:
    """第五十八条：劳务派遣单位应与被派遣劳动者订立二年以上固定期限劳动合同。

    返回 None 表示「这条规则不适用于这份合同」，不是「合规」。
    """
    rid = "dispatch_term_under_2y"
    if terms.contract_type != "劳务派遣":
        return None

    if terms.duration_months is None:
        return Violation(rule_id=rid, status="unknown", article="第五十八条",
                         suggestion="未读到派遣合同期限，无法判断是否满二年")
    if terms.duration_months < 24:
        return Violation(
            rule_id=rid,
            status="hit",
            article="第五十八条",
            severity="中",
            expected="劳务派遣单位与被派遣劳动者订立二年以上固定期限劳动合同",
            actual=f"合同期限 {terms.duration_months} 个月",
            suggestion="合同期限调整为二年以上",
        )
    return Violation(rule_id=rid, status="pass", article="第五十八条")


def check_part_time_hours(terms: ContractTerms) -> Violation | None:
    """第六十八条：非全日制每日不超过四小时，每周累计不超过二十四小时。"""
    rid = "part_time_over_hours"
    if terms.contract_type != "非全日制":
        return None

    d, w = terms.daily_hours, terms.weekly_hours
    if d is None and w is None:
        return Violation(rule_id=rid, status="unknown", article="第六十八条",
                         suggestion="未读到工时约定，无法判断是否符合非全日制标准")

    over = []
    if d is not None and d > 4:
        over.append(f"每日 {d} 小时")
    if w is not None and w > 24:
        over.append(f"每周 {w} 小时")

    if over:
        return Violation(
            rule_id=rid,
            status="hit",
            article="第六十八条",
            severity="中",
            expected="每日不超过 4 小时，每周累计不超过 24 小时",
            actual="、".join(over),
            suggestion="调整为符合非全日制工时，或改为全日制用工",
        )
    return Violation(rule_id=rid, status="pass", article="第六十八条")


def check_pay_cycle(terms: ContractTerms) -> Violation | None:
    """第七十二条：非全日制用工报酬结算支付周期最长不超过十五日。"""
    rid = "part_time_pay_cycle"
    if terms.contract_type != "非全日制":
        return None

    days = terms.pay_cycle_days
    if days is None:
        return Violation(rule_id=rid, status="unknown", article="第七十二条",
                         suggestion="未读到工资结算周期，无法判断是否超过十五日")
    if days > 15:
        return Violation(
            rule_id=rid,
            status="hit",
            article="第七十二条",
            severity="中",
            expected="结算支付周期最长不超过 15 日",
            actual=f"合同约定结算周期 {days} 日",
            suggestion="结算周期调整为不超过 15 日",
        )
    return Violation(rule_id=rid, status="pass", article="第七十二条")


def check_non_compete_fee(terms: ContractTerms) -> Violation | None:
    """第二十三条：约定竞业限制的，应在限制期限内按月给予经济补偿。

    只有「约定了竞业」才谈得上「没给补偿」；压根没约定竞业，这条不适用。
    """
    rid = "non_compete_no_fee"
    months = terms.non_compete_months
    if months is None or months <= 0:
        return None

    fee = terms.non_compete_fee
    if fee is None or fee <= 0:
        return Violation(
            rule_id=rid,
            status="hit",
            article="第二十三条",
            severity="高",
            expected="竞业限制期限内按月给予劳动者经济补偿",
            actual="约定了竞业限制，但未约定经济补偿",
            suggestion="补充按月支付经济补偿的约定，或删除竞业限制条款",
        )
    return Violation(rule_id=rid, status="pass", article="第二十三条")


def check_illegal_penalty(terms: ContractTerms) -> Violation | None:
    """第二十五条：除服务期、竞业限制外，不得约定由劳动者承担违约金。"""
    rid = "illegal_penalty"
    amount, reason = terms.penalty_amount, terms.penalty_reason

    if amount is None and reason is None:
        return None   # 没约定违约金

    if reason is None:
        return Violation(rule_id=rid, status="unknown", article="第二十五条",
                         suggestion="读到违约金金额，但没读到它对应的情形，无法判断是否合法")

    if reason not in ("服务期", "竞业限制"):
        return Violation(
            rule_id=rid,
            status="hit",
            article="第二十五条",
            severity="高",
            expected="违约金只能因服务期或竞业限制约定",
            actual=f"约定因「{reason}」承担违约金 {amount} 元",
            suggestion="删除该违约金条款，法定情形外不得约定劳动者承担违约金",
        )
    return Violation(rule_id=rid, status="pass", article="第二十五条")


def check_service_penalty(terms: ContractTerms) -> Violation | None:
    """第二十二条：服务期违约金不得超过用人单位提供的培训费用。

    只判「不超过培训费」这一层。原文还要求「不超过服务期尚未履行部分
    所应分摊的培训费用」，那需要已履行时间，先不做。
    """
    rid = "service_penalty_over_training"
    if terms.penalty_reason != "服务期":
        return None

    amount, cost = terms.penalty_amount, terms.training_cost
    if amount is None or cost is None:
        return Violation(rule_id=rid, status="unknown", article="第二十二条",
                         suggestion="违约金或培训费用缺失，无法判断是否超过上限")

    if amount > cost:
        return Violation(
            rule_id=rid,
            status="hit",
            article="第二十二条",
            severity="中",
            expected=f"服务期违约金不超过培训费用 {cost:.2f} 元",
            actual=f"合同约定违约金 {amount} 元",
            suggestion="违约金调整为不超过培训费用金额",
        )
    return Violation(rule_id=rid, status="pass", article="第二十二条")


# 引擎要遍历的规则列表。加一条规则，往这里塞一个函数，引擎代码不动。
RULES = [
    check_probation_limit,
    check_probation_once,
    check_probation_salary,
    check_non_compete_term,
    check_non_compete_fee,
    check_illegal_penalty,
    check_service_penalty,
    check_dispatch_term,
    check_part_time_hours,
    check_pay_cycle,
]


def run_rules(terms: ContractTerms) -> list[Violation]:
    """把规则全跑一遍，只返回有问题的（hit / unknown）。

    pass 的不进报告 —— 你定的「合规项不用管」。
    返回 None 的规则表示不适用于这份合同，直接丢掉。
    """
    results = [rule(terms) for rule in RULES]
    return [v for v in results if v is not None and v.status != "pass"]
